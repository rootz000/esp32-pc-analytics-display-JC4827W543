# ESP32 PC-Analytics-Display, Teil 2: PC-Bridge (Python)

> **Teil 2 von 2.** Dieser Teil läuft auf dem **Windows-PC**, sammelt die Messwerte und schickt sie an das Board. Die Anzeige übernimmt **Teil 1** (`esp32-pc-display-teil1-sketch`, ein Arduino-Sketch auf dem ESP32-S3-Board JC4827W543). Ohne Teil 1 gibt es nichts, was die Werte anzeigt.

## Das Gesamtprojekt in Kürze

Ein Touch-Display am PC, das live Temperaturen, Auslastung, FPS, Frametime, Stromverbrauch und thermische Drosselung anzeigt. Beim Start eines Vollbild-Spiels springt es automatisch auf die FPS-Seite.

```mermaid
flowchart LR
    A["AIDA64<br>Temperaturen, Leistung"] --> P
    B["RTSS<br>FPS, Frametime"] --> P
    C["PresentMon<br>Frame-Daten"] --> P
    D["nvidia-smi<br>GPU-Last, Drosselung"] --> P
    P["Teil 2: aida_bridge.py<br>Windows-PC"] -- "USB seriell" --> E["Teil 1: Sketch<br>ESP32-S3 JC4827W543"]
```

## Was macht Teil 2?

`aida_bridge.py` fragt vier Mal pro Sekunde (einstellbar) mehrere Quellen ab, wertet sie aus und sendet das Ergebnis als **eine Textzeile** an das Board. Die Verbindung zum Board wird automatisch gefunden (USB-Gerät von Espressif) und bei Verlust selbstständig neu aufgebaut.

| Datenquelle | Liefert |
|---|---|
| **AIDA64** (Registry-Ausgabe) | Temperaturen (CPU Package, Kerne, GPU, Hotspot, Mainboard, VRM, SSD), CPU-/GPU-Leistung, CPU-Last, CPU-Drosselung |
| **RTSS** (Shared Memory) | FPS und aktuelle Frametime des Programms im Vordergrund |
| **PresentMon** | Frame-Daten jedes einzelnen Frames für die Stabilitätsanalyse |
| **nvidia-smi** | GPU-Last und thermische GPU-Drosselung |
| **Windows** (WinAPI) | Erkennung eines Vollbildprogramms im Vordergrund |

### Was das Skript berechnet

- **Stabilität** über die letzten 5 Minuten Spielzeit (`WINDOW_SECONDS`), pro Frame aus PresentMon (Spalte `MsBetweenDisplayChange`, ersatzweise `MsBetweenPresents`):
  - **1% Low** und **0.1% Low**: Durchschnitt der langsamsten 1 % bzw. 0,1 % der Frames, in FPS umgerechnet
  - **Stabilität in %**: 1% Low geteilt durch Avg FPS mal 100, begrenzt auf 0 bis 100
  - **Jitter**: durchschnittliche Änderung der Frametime zwischen zwei aufeinanderfolgenden Frames
  - **Wechsel**: Unterschied der durchschnittlichen Frametime gerader und ungerader Frames in Prozent des Mittelwerts (Hinweis auf das Pacing bei Frame Generation)
  - **Ruckler**: Frames mit mehr als der doppelten Median-Frametime
  - Läuft PresentMon nicht, rechnet das Skript ersatzweise mit groben RTSS-Stichproben (`SRC:0`, nur Stabilität, 1% Low und Ruckler)
- **Verbrauch in Wh**: Summe aus CPU- und GPU-Leistung über die Zeit seit Skriptstart
- **Zähler der thermischen Drosselung** für CPU und GPU: Anzahl der Wechsel von "drosselt nicht" zu "drosselt" und die Gesamtdauer in Sekunden, seit Skriptstart
  - GPU: aus den Drosselungsgründen `hw_thermal_slowdown` und `sw_thermal_slowdown` von `nvidia-smi`
  - CPU: aus einem AIDA64-Sensor, dessen Name `throttl` enthält (Wert größer 0 heißt: drosselt)
- **Vollbild-Erkennung**: Ein Fenster gilt als Vollbild, wenn es keine Titelleiste hat und den ganzen Monitor abdeckt. Das Programm wird dann auch für PresentMon als Messziel gewählt.

Die Bedeutung aller gesendeten Werte steht unten im Abschnitt *Datenformat*.

## Voraussetzungen

- **Windows-PC** mit **NVIDIA-Grafikkarte** (für `nvidia-smi`)
- **Python 3** mit `pyserial`
- [**AIDA64**](https://www.aida64.com/) mit aktivierter Ausgabe an externe Programme (Registry)
- [**RTSS (RivaTuner Statistics Server)**](https://www.guru3d.com/) bzw. MSI Afterburner
- [**PresentMon**](https://github.com/GameTechDev/PresentMon) (Konsolenversion) als `PresentMon.exe`
- **Teil 1** auf dem Board, per USB-C angeschlossen

## Installation

1. Abhängigkeit installieren:
   ```
   pip install -r requirements.txt
   ```
2. **AIDA64**: unter *File → Preferences → Hardware Monitoring → External Applications* die **Registry**-Ausgabe einschalten. Für die CPU-Drosselung zusätzlich unter *Hardware Monitoring* die Option **Enable CPU throttling measurement** aktivieren. AIDA64 muss laufen.
3. **RTSS** installieren (kommt mit MSI Afterburner) und vor dem Spiel starten.
4. **PresentMon** von den [GitHub-Releases](https://github.com/GameTechDev/PresentMon/releases) herunterladen, in `PresentMon.exe` umbenennen und in **denselben Ordner wie `aida_bridge.py`** legen.
5. Board mit Teil 1 per USB anschließen.

## Starten

In einem **Administrator-Terminal** (PresentMon braucht erhöhte Rechte), im Ordner dieses Teils:

```
python aida_bridge.py
```

| Befehl | Wirkung |
|---|---|
| `python aida_bridge.py` | Startet die Bridge, der ESP32 wird automatisch gefunden |
| `python aida_bridge.py COM5` | Startet mit festem Port (COM-Nummer anpassen) |
| `python aida_bridge.py ids` | Listet alle AIDA64-Sensoren mit ID und Wert (zum Finden der Sensor-IDs) |

Strg+C beendet das Skript. In jeder Ausgabezeile sieht man die gesendeten Werte, zum Beispiel `SRC:1` (PresentMon liefert Daten) und `FS:1` (Vollbildprogramm erkannt).

## Autostart (optional)

Die Bridge startet bei jeder Windows-Anmeldung unsichtbar im Hintergrund, mit höchsten Rechten und ohne UAC-Abfrage. Im Administrator-Terminal im Ordner dieses Teils:

```
powershell -ExecutionPolicy Bypass -File .\install_autostart.ps1
```

Das Skript legt die Aufgabe `AidaBridge` in der Windows-Aufgabenplanung an und benutzt `pyw`, die fensterlose Variante des Python-Launchers.

| Befehl (Administrator-Terminal) | Wirkung |
|---|---|
| `Start-ScheduledTask -TaskName "AidaBridge"` | Startet die Bridge |
| `Stop-ScheduledTask -TaskName "AidaBridge"; Stop-Process -Name python, pythonw, PresentMon -ErrorAction SilentlyContinue` | Stoppt Bridge und PresentMon und gibt den COM-Port frei (**vor jedem Hochladen des Sketches aus Teil 1**) |
| `Get-Process python, pythonw, PresentMon -ErrorAction SilentlyContinue` | Zeigt, ob noch etwas läuft |
| `Get-ScheduledTask -TaskName "AidaBridge"` | Zeigt den Status der Aufgabe |
| `Unregister-ScheduledTask -TaskName "AidaBridge" -Confirm:$false` | Entfernt den Autostart |

**Wichtig:** Läuft die Aufgabe, das Skript nicht zusätzlich von Hand starten. Zwei Kopien blockieren sich gegenseitig (COM-Port und PresentMon-Sitzung).

## Einstellungen im Skript

Diese Zeilen stehen oben in `aida_bridge.py`:

| Einstellung | Wirkung |
|---|---|
| `ID_CPU_TEMP`, `ID_GPU_TEMP`, `ID_CPU_POWER` usw. | AIDA64-Sensor-IDs. Die IDs der eigenen Hardware zeigt `python aida_bridge.py ids` |
| `SEND_INTERVAL` | Sekunden zwischen zwei Messungen (Standard 0,25) |
| `WINDOW_SECONDS` | Zeitraum der Stabilitätsanalyse in Sekunden (Standard 300) |
| `PRESENTMON` | Pfad zu `PresentMon.exe` (Standard: derselbe Ordner wie das Skript) |

## Datenformat (Schnittstelle zu Teil 1)

Das Skript sendet pro Messung eine Zeile aus `Schlüssel:Wert`-Paaren, getrennt durch Kommas, zum Beispiel:

```
CT:36,CL:5,GT:56,GL:0,FPS:144,FT:69,CP:22,GP:63,...,FS:1
```

Fehlt ein Wert, steht `-1`, und das Board zeigt `--`.

| Schlüssel | Bedeutung |
|---|---|
| `CT`, `CL` | CPU-Temperatur (Package) in °C, CPU-Last in % |
| `GT`, `GL` | GPU-Temperatur (Core) in °C, GPU-Last in % |
| `FPS`, `FT` | FPS, Frametime in 0,1 ms (`69` = 6,9 ms) |
| `CP`, `GP`, `WH` | CPU- und GPU-Leistung in Watt, Verbrauch seit Skriptstart in 0,1 Wh |
| `AF`, `LO`, `L1` | Avg FPS, 1% Low, 0.1% Low |
| `JT`, `AL`, `ST`, `RU` | Jitter in 0,1 ms, Wechsel in %, Stabilität in %, Ruckler |
| `TS`, `SRC` | Sekunden Datenbasis, Quelle (`1` = PresentMon, `0` = grobe RTSS-Werte) |
| `CK`, `GH`, `BM`, `MO`, `SD` | Heißester CPU-Kern, GPU Hotspot, Mainboard, VRM (MOS), SSD in °C |
| `XC`, `XCN`, `XCS` | CPU-Drosselung: Status (1/0), Anzahl, Gesamtdauer in Sekunden |
| `XG`, `XGN`, `XGS` | GPU-Drosselung: Status (1/0), Anzahl, Gesamtdauer in Sekunden |
| `FS` | Vollbildprogramm im Vordergrund (`1`) oder nicht (`0`) |

## Grenzen

- Die **Strom-Werte** sind nur CPU plus GPU laut AIDA64, nicht der Verbrauch des gesamten PCs.
- Die **Stabilitätsanalyse** gilt für das Programm, das als Vollbild im Vordergrund erkannt wird. Ein Spiel im normalen Fenster wird nicht gemessen. Auch ein Browser im Vollbildmodus gilt als Vollbild.
- **Erzeugte Frames** (zum Beispiel bei FSR 3) werden nicht einzeln erkannt. Ausgewertet wird, wie gleichmäßig die Frames am Bildschirm ankommen.
- Die **Zähler der Drosselung** und der Verbrauch in Wh gelten seit dem Start des Skripts und beginnen nach einem Neustart wieder bei 0.
- Entwickelt und getestet auf einem einzelnen PC. Welche Werte erscheinen, hängt von den AIDA64-Sensoren, der Grafikkarte und dem Spiel ab.

## Fehlersuche (PC)

| Problem | Lösung |
|---|---|
| `Warte auf ESP32 ...` | Board nicht angeschlossen, oder eine zweite Kopie des Skripts hält den Port. Prüfen mit `Get-Process python, pythonw -ErrorAction SilentlyContinue`. Alternativ den Port angeben: `python aida_bridge.py COM5` |
| `Keine AIDA64-Registry-Eintraege` | AIDA64 läuft nicht oder die Registry-Ausgabe ist nicht eingeschaltet |
| Ein Wert erscheint auf dem Board als `--` | Sensor-ID passt nicht zur Hardware: mit `python aida_bridge.py ids` die richtige ID suchen und oben im Skript eintragen |
| `Quelle: RTSS (grob)` auf der Stabilitätsseite | `PresentMon.exe` fehlt neben dem Skript, das Skript läuft ohne Administratorrechte, oder das Spiel läuft nicht im Vollbild |
| Meldung `PresentMon wurde beendet ...` | Läuft eine zweite Kopie des Skripts (beide benutzen dieselbe PresentMon-Sitzung)? Sonst als Administrator starten |
| CPU-Drosselung zeigt `--` | In AIDA64 *Enable CPU throttling measurement* aktivieren. `python aida_bridge.py ids` muss danach einen Eintrag mit `throttl` zeigen |
| GPU-Drosselung zeigt `--` | `nvidia-smi` fehlt oder der Treiber kennt die Abfragefelder nicht. Das Skript probiert die Feldnamen `clocks_throttle_reasons` und `clocks_event_reasons` |
| FPS bleibt `--` | RTSS läuft nicht oder erfasst das Spiel nicht (kein Overlay im Spiel) |

## Verwendete Projekte

- [PresentMon](https://github.com/GameTechDev/PresentMon) (Intel) für die Frame-Daten
- AIDA64, RTSS, MSI Afterburner und NVIDIA `nvidia-smi` als Datenquellen
- [pyserial](https://github.com/pyserial/pyserial) für die serielle Verbindung

Dieses Projekt steht in keiner Verbindung zu den genannten Projekten und Herstellern. Alle Marken gehören ihren Inhabern.
