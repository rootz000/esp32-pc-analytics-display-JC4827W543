import atexit
import ctypes
import os
import struct
import subprocess
import sys
import threading
import time
import winreg
from collections import deque
from ctypes import wintypes

import serial
from serial.tools import list_ports

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    pass

KEY = r"Software\FinalWire\AIDA64\SensorValues"

ID_CPU_TEMP = "TCPUPKG"
ID_CPU_LOAD = "SCPUUTI"
ID_GPU_TEMP = "TGPU1DIO"
ID_GPU_LOAD = "SGPU1UTI"
ID_CPU_POWER = "PCPUPKG"
ID_GPU_POWER = "PGPU1"
ID_GPU_HOTSPOT = "TGPU1HOT"
ID_BOARD_TEMP = "TMOBO"
ID_MOS_TEMP = "TMOS"
ID_SSD_TEMP = "THDD1"

PRESENTMON = r"C:\aida_bridge\PresentMon.exe"

SEND_INTERVAL = 0.25  # Sekunden zwischen zwei Messungen
WINDOW_SECONDS = 300  # Stabilitaet: letzte 5 Minuten Spielzeit

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32


class MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


class FILETIME(ctypes.Structure):
    _fields_ = [("lo", wintypes.DWORD), ("hi", wintypes.DWORD)]


user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
user32.MonitorFromWindow.restype = wintypes.HANDLE
user32.GetMonitorInfoW.argtypes = [wintypes.HANDLE, ctypes.POINTER(MONITORINFO)]

kernel32.OpenFileMappingW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
kernel32.OpenFileMappingW.restype = wintypes.HANDLE
kernel32.MapViewOfFile.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t
]
kernel32.MapViewOfFile.restype = ctypes.c_void_p
kernel32.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]

IGNORE_CLASSES = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}
GWL_STYLE = -16
WS_CAPTION = 0x00C00000
FILE_MAP_READ = 4


# ---------- Vollbild-Erkennung ----------
def foreground_pid():
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return 0
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value


def fullscreen_active():
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return 0
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    if buf.value in IGNORE_CLASSES:
        return 0
    style = user32.GetWindowLongW(hwnd, GWL_STYLE)
    if (style & WS_CAPTION) == WS_CAPTION:
        return 0
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    mon = user32.MonitorFromWindow(hwnd, 2)
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    user32.GetMonitorInfoW(mon, ctypes.byref(mi))
    m = mi.rcMonitor
    covers = (
        rect.left <= m.left
        and rect.top <= m.top
        and rect.right >= m.right
        and rect.bottom >= m.bottom
    )
    return 1 if covers else 0


# ---------- FPS und Frametime aus RTSS ----------
def rtss_stats():
    """Gibt (fps, frametime in 0,1 ms) zurueck, -1 wenn nicht verfuegbar."""
    handle = kernel32.OpenFileMappingW(FILE_MAP_READ, False, "RTSSSharedMemoryV2")
    if not handle:
        return -1, -1
    ptr = kernel32.MapViewOfFile(handle, FILE_MAP_READ, 0, 0, 0)
    if not ptr:
        kernel32.CloseHandle(handle)
        return -1, -1
    best = (-1, -1)
    try:
        head = ctypes.string_at(ptr, 20)
        if head[:4] not in (b"RTSS", b"SSTR"):
            return -1, -1
        _, _, entry_size, array_off, array_cnt = struct.unpack("<5I", head)
        if entry_size < 284 or array_cnt > 512:
            return -1, -1
        fg_pid = foreground_pid()
        for i in range(array_cnt):
            buf = ctypes.string_at(ptr + array_off + i * entry_size, 284)
            pid = struct.unpack_from("<I", buf, 0)[0]
            if pid == 0:
                continue
            t0, t1, frames = struct.unpack_from("<3I", buf, 268)
            if t1 <= t0 or frames == 0:
                continue
            fps = int(round(1000.0 * frames / (t1 - t0)))
            ft_us = struct.unpack_from("<I", buf, 280)[0]
            if 100 <= ft_us <= 1000000:
                ft10 = int(round(ft_us / 100.0))
            else:
                ft10 = int(round(10.0 * (t1 - t0) / frames))
            if pid == fg_pid:
                return fps, ft10
            if best[0] < 0:
                best = (fps, ft10)
        return best
    finally:
        kernel32.UnmapViewOfFile(ptr)
        kernel32.CloseHandle(handle)


# ---------- Stabilitaet: grobe Variante aus RTSS-Stichproben (Rueckfall) ----------
samples = deque(maxlen=int(WINDOW_SECONDS / SEND_INTERVAL))


def stability():
    n = len(samples)
    secs = int(n * SEND_INTERVAL)
    empty = {"AF": -1, "LO": -1, "L1": -1, "JT": -1, "AL": -1,
             "ST": -1, "RU": -1, "TS": secs, "SRC": 0}
    if n < 20:
        return empty
    fts = sorted(s[1] for s in samples)
    avg_ft = sum(fts) / n
    if avg_ft <= 0:
        return empty
    avg_fps = 10000.0 / avg_ft
    k = max(1, n // 100)
    low1 = 10000.0 * k / sum(fts[-k:])
    median = fts[n // 2]
    stutters = sum(1 for x in fts if x > 2 * median)
    stab = max(0, min(100, int(round(100.0 * low1 / avg_fps))))
    return {"AF": int(round(avg_fps)), "LO": int(round(low1)), "L1": -1,
            "JT": -1, "AL": -1, "ST": stab, "RU": stutters, "TS": secs, "SRC": 0}


# ---------- Stabilitaet: pro Frame aus PresentMon ----------
pm_frames = deque(maxlen=120000)
pm_lock = threading.Lock()
pm_state = {"pid": 0, "proc": None}
_pm_cache = {"t": 0.0, "v": None}


def _pm_cleanup():
    p = pm_state["proc"]
    if p is not None:
        try:
            p.terminate()
        except Exception:
            pass


atexit.register(_pm_cleanup)


def presentmon_worker():
    warned = False
    while True:
        if not os.path.exists(PRESENTMON):
            if not warned:
                print("PresentMon.exe fehlt:", PRESENTMON,
                      "- Stabilitaet nutzt dann grobe RTSS-Werte")
                warned = True
            time.sleep(10)
            continue
        try:
            p = subprocess.Popen(
                [PRESENTMON, "--output_stdout", "--no_console_stats",
                 "--exclude_dropped", "--stop_existing_session",
                 "--session_name", "aida_bridge"],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="ignore",
                bufsize=1,
                creationflags=0x08000000,
            )
            pm_state["proc"] = p
            idx = None
            for line in p.stdout:
                parts = line.rstrip("\r\n").split(",")
                if idx is None:
                    cols = [c.strip().lower() for c in parts]
                    if "processid" in cols:
                        idx = {
                            "pid": cols.index("processid"),
                            "disp": cols.index("msbetweendisplaychange")
                            if "msbetweendisplaychange" in cols else -1,
                            "pres": cols.index("msbetweenpresents")
                            if "msbetweenpresents" in cols else -1,
                        }
                    continue
                try:
                    pid = int(parts[idx["pid"]])
                except (ValueError, IndexError):
                    continue
                if pid != pm_state["pid"]:
                    continue
                val = None
                for key in ("disp", "pres"):
                    j = idx[key]
                    if 0 <= j < len(parts):
                        try:
                            val = float(parts[j])
                            break
                        except ValueError:
                            pass
                if val is None or val <= 0 or val > 1000:
                    continue
                with pm_lock:
                    pm_frames.append(val)
            print("PresentMon wurde beendet und startet in 10 s neu "
                  "(laeuft eine zweite Kopie des Skripts oder fehlen Rechte?)")
        except Exception as e:
            print("PresentMon-Fehler:", e)
        time.sleep(10)


def pm_stability():
    now = time.time()
    if now - _pm_cache["t"] < 2.0:
        return _pm_cache["v"]
    _pm_cache["t"] = now
    with pm_lock:
        data = list(pm_frames)
    result = None
    if len(data) >= 50:
        win = []
        acc = 0.0
        limit = WINDOW_SECONDS * 1000.0
        for x in reversed(data):
            win.append(x)
            acc += x
            if acc >= limit:
                break
        n = len(win)
        if n >= 50:
            avg = acc / n
            srt = sorted(win)
            k1 = max(1, n // 100)
            k01 = max(1, n // 1000)
            low1 = 1000.0 * k1 / sum(srt[-k1:])
            low01 = 1000.0 * k01 / sum(srt[-k01:])
            jitter = sum(abs(win[i] - win[i - 1]) for i in range(1, n)) / (n - 1)
            ev = win[0::2]
            od = win[1::2]
            alt = abs(sum(ev) / len(ev) - sum(od) / len(od)) / avg * 100.0
            median = srt[n // 2]
            stutters = sum(1 for x in win if x > 2 * median)
            avg_fps = 1000.0 / avg
            stab = max(0, min(100, int(round(100.0 * low1 / avg_fps))))
            result = {
                "AF": int(round(avg_fps)),
                "LO": int(round(low1)),
                "L1": int(round(low01)),
                "JT": int(round(jitter * 10)),
                "AL": int(round(alt)),
                "ST": stab,
                "RU": stutters,
                "TS": int(acc / 1000.0),
                "SRC": 1,
            }
    _pm_cache["v"] = result
    return result


# ---------- Last-Werte ohne AIDA64 ----------
def _ft(f):
    return (f.hi << 32) | f.lo


_last_cpu = None


def cpu_load_fallback():
    global _last_cpu
    idle, kern, usr = FILETIME(), FILETIME(), FILETIME()
    kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kern), ctypes.byref(usr))
    i = _ft(idle)
    t = _ft(kern) + _ft(usr)
    prev = _last_cpu
    _last_cpu = (i, t)
    if prev is None or t == prev[1]:
        return -1
    return int(round(100 * (1 - (i - prev[0]) / (t - prev[1]))))


# ---------- GPU: Last und thermische Drosselung per nvidia-smi ----------
gpu_load = -1
gpu_thermal = -1  # 1 = drosselt thermisch, 0 = nein, -1 = unbekannt


def _parse_active(s):
    s = s.strip().lower()
    if s == "active":
        return 1
    if s == "not active":
        return 0
    return -1


def gpu_worker():
    global gpu_load, gpu_thermal
    prefixes = ["clocks_throttle_reasons", "clocks_event_reasons"]
    while True:
        for prefix in prefixes:
            fields = (f"utilization.gpu,{prefix}.hw_thermal_slowdown,"
                      f"{prefix}.sw_thermal_slowdown")
            p = None
            try:
                p = subprocess.Popen(
                    ["nvidia-smi", f"--query-gpu={fields}",
                     "--format=csv,noheader,nounits", "-l", "1"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    text=True,
                    creationflags=0x08000000,
                )
                for line in p.stdout:
                    parts = [x.strip() for x in line.split(",")]
                    if len(parts) != 3:
                        break
                    try:
                        gpu_load = int(parts[0])
                    except ValueError:
                        gpu_load = -1
                    a = _parse_active(parts[1])
                    b = _parse_active(parts[2])
                    if a < 0 and b < 0:
                        gpu_thermal = -1
                    else:
                        gpu_thermal = 1 if (a == 1 or b == 1) else 0
            except Exception:
                gpu_load = -1
                gpu_thermal = -1
            finally:
                if p is not None:
                    try:
                        p.terminate()
                    except Exception:
                        pass
        time.sleep(5)


# ---------- Zaehler fuer thermische Drosselung ----------
class ThrottleCounter:
    def __init__(self):
        self.active = False
        self.count = 0
        self.secs = 0.0

    def update(self, state, dt):
        if state < 0:
            return
        on = state > 0
        if on:
            self.secs += dt
            if not self.active:
                self.count += 1
        self.active = on


cpu_thr = ThrottleCounter()
gpu_thr = ThrottleCounter()


# ---------- AIDA64 ----------
def read_all():
    data = {}
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, KEY) as k:
        i = 0
        while True:
            try:
                name, val, _ = winreg.EnumValue(k, i)
            except OSError:
                break
            i += 1
            kind, _, sid = name.partition(".")
            data.setdefault(sid, {})[kind] = val
    return data


def num(s):
    try:
        return int(round(float(str(s).replace(",", "."))))
    except ValueError:
        return -1


def find(data, sid, words):
    if sid in data and "Value" in data[sid]:
        return data[sid]["Value"]
    for d in data.values():
        label = d.get("Label", "").lower()
        if "Value" in d and any(w in label for w in words):
            return d["Value"]
    return None


def core_temp_max(data):
    vals = []
    for sid, d in data.items():
        if sid.startswith("TCC-") and "Value" in d:
            v = num(d["Value"])
            if v >= 0:
                vals.append(v)
    return max(vals) if vals else -1


def cpu_throttle_state(data):
    """1 = CPU drosselt, 0 = nein, -1 = kein Drosselungs-Sensor in AIDA64."""
    best = None
    for sid, d in data.items():
        label = d.get("Label", "").lower()
        if "throttl" in label and "gpu" not in label and "Value" in d:
            v = num(d["Value"])
            if v >= 0:
                best = v if best is None else max(best, v)
    if best is None:
        return -1
    return 1 if best > 0 else 0


def collect(data):
    ct = num(find(data, ID_CPU_TEMP, ()))
    gt = num(find(data, ID_GPU_TEMP, ()))
    cl = num(find(data, ID_CPU_LOAD, ("cpu utilization",)))
    if cl < 0:
        cl = cpu_load_fallback()
    gl = num(find(data, ID_GPU_LOAD, ("gpu utilization",)))
    if gl < 0:
        gl = gpu_load
    cp = num(find(data, ID_CPU_POWER, ()))
    gp = num(find(data, ID_GPU_POWER, ()))
    fps, ft = rtss_stats()
    return {
        "CT": ct, "CL": cl, "GT": gt, "GL": gl,
        "FPS": fps, "FT": ft, "CP": cp, "GP": gp,
        "CK": core_temp_max(data),
        "GH": num(find(data, ID_GPU_HOTSPOT, ())),
        "BM": num(find(data, ID_BOARD_TEMP, ())),
        "MO": num(find(data, ID_MOS_TEMP, ())),
        "SD": num(find(data, ID_SSD_TEMP, ())),
        "XC": cpu_throttle_state(data),
        "XG": gpu_thermal,
    }


# ---------- Serielle Verbindung ----------
def find_port():
    for p in list_ports.comports():
        if p.vid == 0x303A:
            return p.device
    return None


def open_port(port_arg):
    while True:
        port = port_arg or find_port()
        if port:
            try:
                ser = serial.Serial()
                ser.port = port
                ser.baudrate = 115200
                ser.write_timeout = 1
                ser.dtr = False
                ser.rts = False
                ser.open()
                print("Verbunden mit", port)
                return ser
            except (serial.SerialException, OSError):
                pass
        print("Warte auf ESP32 ...")
        time.sleep(2)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "ids":
        for sid, d in sorted(read_all().items()):
            print(f"{sid:16} {d.get('Label', ''):32} = {d.get('Value', '')}")
        return

    port_arg = sys.argv[1] if len(sys.argv) > 1 else None
    threading.Thread(target=gpu_worker, daemon=True).start()
    threading.Thread(target=presentmon_worker, daemon=True).start()
    ser = open_port(port_arg)

    wh_total = 0.0
    last_t = time.time()

    while True:
        try:
            now = time.time()
            dt = min(now - last_t, 2.0)
            last_t = now

            v = collect(read_all())
            if v["CP"] >= 0 and v["GP"] >= 0:
                wh_total += (v["CP"] + v["GP"]) * dt / 3600.0
            v["WH"] = int(wh_total * 10)

            cpu_thr.update(v["XC"], dt)
            gpu_thr.update(v["XG"], dt)
            v["XCN"] = cpu_thr.count
            v["XCS"] = int(cpu_thr.secs)
            v["XGN"] = gpu_thr.count
            v["XGS"] = int(gpu_thr.secs)

            fs = fullscreen_active()
            if fs == 1:
                pid = foreground_pid()
                if pid and pid != pm_state["pid"]:
                    pm_state["pid"] = pid
                    with pm_lock:
                        pm_frames.clear()
                    samples.clear()
                    _pm_cache["t"] = 0.0

            if v["FPS"] > 0 and v["FT"] > 0:
                samples.append((v["FPS"], v["FT"]))
            v.update(pm_stability() or stability())
            v["FS"] = fs

            line = ",".join(f"{k}:{x}" for k, x in v.items()) + "\n"
            ser.write(line.encode())
            print(line.strip())
        except FileNotFoundError:
            print("Keine AIDA64-Registry-Eintraege. Laeuft AIDA64, Registry-Option an?")
        except (serial.SerialException, OSError):
            print("Verbindung verloren, verbinde neu ...")
            try:
                ser.close()
            except Exception:
                pass
            ser = open_port(port_arg)
        except Exception as e:
            print("Fehler:", e)
        time.sleep(SEND_INTERVAL)


if __name__ == "__main__":
    main()
