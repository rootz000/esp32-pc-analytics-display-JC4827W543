# ESP32 PC-Analytics-Display

Ein Touch-Display am PC, das live Temperaturen, Auslastung, FPS, Frametime, Stromverbrauch und thermische Drosselung anzeigt. Das Display ist ein **ESP32-S3-Board JC4827W543** (4,3 Zoll, 480 x 272 Pixel), das per USB-C am Windows-PC hängt. Beim Start eines Vollbild-Spiels springt es automatisch auf die FPS-Seite.

## Funktionen

- **7 Seiten**, per Touch umschaltbar: Übersicht, CPU, GPU, FPS, Stabilität, Strom, Temperaturen
- **Automatische FPS-Seite**, sobald ein Vollbildprogramm im Vordergrund läuft (danach zurück zur vorherigen Seite)
- **Frametime-Graph** mit mitlaufender Linie (grün bis 16,7 ms, gelb bis 33 ms, darüber rot)
- **Stabilitätsanalyse** der letzten 5 Minuten Spielzeit: 1% Low, 0.1% Low, Jitter, Ruckler und der Wechsel zwischen geraden und ungeraden Frames (ein Hinweis auf das Pacing bei Frame Generation)
- **Strom-Seite**: Leistung von CPU und GPU, Summe und Verbrauch in Wh seit Start
- **Temperatur-Seite**: CPU Package, heißester CPU-Kern, GPU Core, GPU Hotspot, Mainboard, VRM, SSD sowie Status, Zähler und Dauer der thermischen Drosselung von CPU und GPU
- **Selbstkorrektur des Displays**: Der Sketch sendet Drehung und Farbmodus alle 3 Sekunden neu an den Display-Chip, falls dieser nach einem Spannungseinbruch seine Einstellungen verliert

## Aufbau

```mermaid
flowchart LR
    A["AIDA64<br>Temperaturen, Leistung"] --> P
    B["RTSS<br>FPS, Frametime"] --> P
    C["PresentMon<br>Frame-Daten"] --> P
    D["nvidia-smi<br>GPU-Last, Drosselung"] --> P
    P["aida_bridge.py<br>Windows-PC"] -- "USB seriell" --> E["ESP32-S3<br>JC4827W543"]
    E --> F["Touch-Display<br>7 Seiten"]
```

Zwei Programme arbeiten zusammen:

| Programm | Sprache | Läuft auf | Aufgabe |
|---|---|---|---|
| Teil 1: [`esp32-pc-display-teil1-sketch/esp32_pc_display/esp32_pc_display.ino`](esp32-pc-display-teil1-sketch/) | C++ (Arduino) | ESP32-Board | Empfängt Messwerte, zeichnet die Seiten, liest den Touch |
| Teil 2: [`esp32-pc-display-teil2-pc-bridge/aida_bridge.py`](esp32-pc-display-teil2-pc-bridge/) | Python | Windows-PC | Sammelt Messwerte und sendet sie 4-mal pro Sekunde als Textzeile |

Jeder Teil hat zusätzlich eine **eigene README** mit allen Details: [Teil 1](esp32-pc-display-teil1-sketch/README.md) und [Teil 2](esp32-pc-display-teil2-pc-bridge/README.md).

```
esp32-pc-analytics-display/
├── README.md
├── esp32-pc-display-teil1-sketch/
│   ├── README.md
│   └── esp32_pc_display/esp32_pc_display.ino
└── esp32-pc-display-teil2-pc-bridge/
    ├── README.md
    ├── aida_bridge.py
    ├── requirements.txt
    └── install_autostart.ps1
```

## Die Seiten

| Seite | Inhalt |
|---|---|
| Übersicht | CPU- und GPU-Temperatur und -Last, FPS |
| CPU | Große Anzeige von CPU-Temperatur und -Last mit Balken |
| GPU | Große Anzeige von GPU-Temperatur und -Last mit Balken |
| FPS | FPS und Frametime in ms, darunter der Frametime-Graph |
| Stabilität | Stabilität in % (1% Low geteilt durch Avg FPS), Avg FPS, 1% Low, 0.1% Low, Jitter, Wechsel, Ruckler |
| Strom | CPU- und GPU-Leistung in Watt mit Balken, Summe, Verbrauch in Wh |
| Temperaturen | Alle Temperaturen plus thermische Drosselung (Status, Zähler, Dauer) |

**Bedienung:** Unten links `<` und rechts `>` antippen blättert durch die Seiten. Der Punkt oben rechts ist grün, wenn Daten vom PC ankommen, und rot, wenn nicht.

## Voraussetzungen

**Hardware**

- ESP32-S3-Board **JC4827W543** mit USB-C-Kabel (Daten, nicht nur Laden)
- Windows-PC mit **NVIDIA-Grafikkarte** (für `nvidia-smi`)

**Software auf dem PC**

- Python 3 mit `pyserial`
- [AIDA64](https://www.aida64.com/) mit aktivierter Ausgabe an externe Programme (Registry)
- [RTSS (RivaTuner Statistics Server)](https://www.guru3d.com/) bzw. MSI Afterburner
- [PresentMon](https://github.com/GameTechDev/PresentMon) (Konsolenversion)

**Software für das Board**

- Arduino IDE mit dem Board-Paket **esp32 by Espressif Systems**
- Bibliotheken **GFX Library for Arduino** (moononournation) und **TAMC_GT911**

## Installation

### 1. Board programmieren (Arduino IDE)

1. Boardverwalter öffnen und **esp32 by Espressif Systems** installieren.
2. Bibliotheksverwalter öffnen und **GFX Library for Arduino** sowie **TAMC_GT911** installieren.
3. Unter *Werkzeuge* einstellen:
   - Board: **ESP32S3 Dev Module**
   - USB CDC On Boot: **Enabled**
   - Flash Size: **4MB**
   - PSRAM: **OPI PSRAM**
   - Partition Scheme: **Huge APP** (oder Default 4MB)
4. `esp32-pc-display-teil1-sketch/esp32_pc_display/esp32_pc_display.ino` öffnen, den Port wählen und auf *Hochladen* klicken.

Läuft der Upload nicht an (`Connecting...`): BOOT-Taste am Board gedrückt halten, einmal RESET drücken, BOOT loslassen.

### 2. PC einrichten

1. Abhängigkeit installieren:
   ```
   pip install -r esp32-pc-display-teil2-pc-bridge/requirements.txt
   ```
2. **AIDA64**: unter *File → Preferences → Hardware Monitoring → External Applications* die **Registry**-Ausgabe einschalten. Für die CPU-Drosselung zusätzlich unter *Hardware Monitoring* die Option **Enable CPU throttling measurement** aktivieren. AIDA64 muss laufen.
3. **RTSS** installieren (kommt mit MSI Afterburner) und vor dem Spiel starten.
4. **PresentMon** von den [GitHub-Releases](https://github.com/GameTechDev/PresentMon/releases) herunterladen, in `PresentMon.exe` umbenennen und in den Ordner `esp32-pc-display-teil2-pc-bridge/` neben `aida_bridge.py` legen.
5. Board per USB anschließen.

### 3. Starten

In einem **Administrator-Terminal** (PresentMon braucht erhöhte Rechte):

```
cd esp32-pc-display-teil2-pc-bridge
python aida_bridge.py
```

| Befehl | Wirkung |
|---|---|
| `python aida_bridge.py` | Startet die Bridge, der ESP32 wird automatisch gefunden |
| `python aida_bridge.py COM5` | Startet mit festem Port (COM-Nummer anpassen) |
| `python aida_bridge.py ids` | Listet alle AIDA64-Sensoren mit ID und Wert |

Strg+C beendet das Skript.

### 4. Autostart (optional)

Die Bridge startet bei jeder Windows-Anmeldung unsichtbar im Hintergrund, mit höchsten Rechten und ohne UAC-Abfrage. Im Administrator-Terminal im Ordner `esp32-pc-display-teil2-pc-bridge/`:

```
powershell -ExecutionPolicy Bypass -File .\install_autostart.ps1
```

Nützliche Befehle (Administrator-Terminal):

| Befehl | Wirkung |
|---|---|
| `Start-ScheduledTask -TaskName "AidaBridge"` | Startet die Bridge |
| `Stop-ScheduledTask -TaskName "AidaBridge"; Stop-Process -Name python, pythonw, PresentMon -ErrorAction SilentlyContinue` | Stoppt Bridge und PresentMon und gibt den COM-Port frei (**vor jedem Hochladen eines Sketches**) |
| `Get-Process python, pythonw, PresentMon -ErrorAction SilentlyContinue` | Zeigt, ob noch etwas läuft |
| `Unregister-ScheduledTask -TaskName "AidaBridge" -Confirm:$false` | Entfernt den Autostart |

## Konfiguration

**Sketch** (oben in `esp32_pc_display.ino`)

| Einstellung | Wirkung |
|---|---|
| `DISPLAY_ROTATION` | Bild steht auf dem Kopf: `2` oder `0` |
| `DISPLAY_INVERT` | Farben invertiert: `true` oder `false` |
| `GRAPH_MAX_MS` | Höhe des Frametime-Graphen in ms |
| `CPU_MAX_W`, `GPU_MAX_W` | Skala der Strom-Balken in Watt |

**Skript** (oben in `aida_bridge.py`)

| Einstellung | Wirkung |
|---|---|
| `ID_CPU_TEMP` usw. | AIDA64-Sensor-IDs. Die IDs der eigenen Hardware zeigt `python aida_bridge.py ids` |
| `SEND_INTERVAL` | Sekunden zwischen zwei Messungen (Standard 0,25) |
| `WINDOW_SECONDS` | Zeitraum der Stabilitätsanalyse in Sekunden (Standard 300) |

## Anschlüsse des Boards im Sketch

| Funktion | Pins |
|---|---|
| Display (QSPI, NV3041A) | CS 45, SCK 47, D0 21, D1 48, D2 40, D3 39 |
| Hintergrundbeleuchtung | GPIO 1 |
| Touch (I2C, GT911) | SDA 8, SCL 4, INT 3, RST 38 |

## Datenformat

Das Skript sendet pro Messung eine Zeile aus `Schlüssel:Wert`-Paaren, getrennt durch Kommas, zum Beispiel:

```
CT:36,CL:5,GT:56,GL:0,FPS:144,FT:69,CP:22,GP:63,...,FS:1
```

Fehlt ein Wert, steht `-1`, und das Display zeigt `--`.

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

- Die **Strom-Seite** zeigt nur CPU plus GPU laut AIDA64, nicht den Verbrauch des gesamten PCs.
- Die **Stabilitätsanalyse** gilt für das Programm, das als Vollbild im Vordergrund erkannt wird. Ein Spiel im normalen Fenster wird nicht gemessen.
- **Erzeugte Frames** (zum Beispiel bei FSR 3) werden nicht einzeln erkannt. Die Seite bewertet stattdessen, wie gleichmäßig die Frames am Bildschirm ankommen.
- Die **Zähler der Drosselung** und der Verbrauch in Wh gelten seit dem Start des Skripts und beginnen nach einem PC-Neustart wieder bei 0.
- Als Vollbild gilt ein Fenster ohne Titelleiste, das den ganzen Monitor abdeckt. Auch ein Browser im Vollbildmodus löst die FPS-Seite aus.
- Entwickelt und getestet auf einem einzelnen PC. Welche Werte erscheinen, hängt von den AIDA64-Sensoren, der Grafikkarte und dem Spiel ab.

## Fehlersuche

| Problem | Lösung |
|---|---|
| Upload meldet `Zugriff verweigert` bei COM3 | Bridge stoppen (Stop-Befehl oben), dann neu hochladen |
| Skript meldet `Warte auf ESP32` | Läuft noch eine zweite Kopie des Skripts? Prüfbefehl `Get-Process ...` ausführen, Kabel prüfen |
| Display zeigt `--` bei einem Wert | Sensor-ID passt nicht zur Hardware: mit `python aida_bridge.py ids` die richtige ID suchen und oben im Skript eintragen |
| Stabilitätsseite zeigt `Quelle: RTSS (grob)` | `PresentMon.exe` fehlt im Ordner `esp32-pc-display-teil2-pc-bridge/`, das Skript läuft ohne Administratorrechte oder das Spiel läuft nicht im Vollbild |
| Meldung `PresentMon wurde beendet ...` | Läuft eine zweite Kopie des Skripts (beide benutzen dieselbe PresentMon-Sitzung)? Sonst als Administrator starten |
| CPU-Drosselung zeigt `--` | In AIDA64 die Option *Enable CPU throttling measurement* aktivieren und prüfen: `python aida_bridge.py ids` muss einen Eintrag mit `throttl` zeigen |
| GPU-Drosselung zeigt `--` | `nvidia-smi` fehlt oder der Treiber kennt die Abfragefelder nicht |
| Bild steht auf dem Kopf oder Farben sind invertiert | `DISPLAY_ROTATION` bzw. `DISPLAY_INVERT` im Sketch ändern |
| Display verliert zeitweise Farben, Drehung oder Touch | Board an einen USB-Anschluss hinten am Mainboard stecken, kein Hub, kurzes Kabel. Der Sketch korrigiert Drehung und Farbmodus alle 3 Sekunden selbst |

## Verwendete Projekte

- [GFX Library for Arduino](https://github.com/moononournation/Arduino_GFX) (moononournation) für das Display
- [TAMC_GT911](https://github.com/TAMCTec/gt911-arduino) für den Touch
- [PresentMon](https://github.com/GameTechDev/PresentMon) (Intel) für die Frame-Daten
- AIDA64, RTSS, MSI Afterburner und NVIDIA `nvidia-smi` als Datenquellen

Dieses Projekt steht in keiner Verbindung zu den genannten Projekten und Herstellern. Alle Marken gehören ihren Inhabern.
