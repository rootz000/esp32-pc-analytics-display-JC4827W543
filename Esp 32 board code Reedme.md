# ESP32 PC-Analytics-Display, Teil 1: ESP32-Sketch

> **Teil 1 von 2.** Dieser Teil läuft auf dem **Board** und zeichnet die Anzeige. Die Messwerte liefert **Teil 2** (`esp32-pc-display-teil2-pc-bridge`, ein Python-Skript auf dem Windows-PC). Ohne Teil 2 zeigt das Board nur `--` und einen roten Punkt oben rechts.

## Das Gesamtprojekt in Kürze

Ein Touch-Display am PC, das live Temperaturen, Auslastung, FPS, Frametime, Stromverbrauch und thermische Drosselung anzeigt. Beim Start eines Vollbild-Spiels springt es automatisch auf die FPS-Seite.

```mermaid
flowchart LR
    A["AIDA64, RTSS,<br>PresentMon, nvidia-smi"] --> P
    P["Teil 2: aida_bridge.py<br>Windows-PC"] -- "USB seriell" --> E["Teil 1: Sketch<br>ESP32-S3 JC4827W543"]
    E --> F["Touch-Display<br>7 Seiten"]
```

## Was macht Teil 1?

Der Sketch läuft auf dem **ESP32-S3-Board JC4827W543** (4,3-Zoll-Touchdisplay, 480 x 272 Pixel, Display-Chip NV3041A über QSPI, Touch-Chip GT911 über I2C). Er

- empfängt über die USB-Verbindung (virtueller COM-Port) vom PC eine Textzeile mit Messwerten, vier Mal pro Sekunde,
- zeichnet die Werte auf **7 Seiten**, die per Touch umgeschaltet werden,
- wechselt **automatisch auf die FPS-Seite**, wenn der PC meldet, dass ein Vollbildprogramm im Vordergrund läuft, und danach zurück zur vorherigen Seite,
- zeichnet den **Frametime-Graphen** mit mitlaufender Linie ohne Flackern,
- zeigt mit einem **Punkt oben rechts** an, ob Daten ankommen (grün) oder nicht (rot, nach 3 Sekunden ohne Daten),
- sendet **Drehung und Farbmodus alle 3 Sekunden neu** an den Display-Chip. Damit fängt er Aussetzer ab, bei denen der Chip nach einem Spannungseinbruch seine Einstellungen verliert (Bild steht auf dem Kopf, Farben invertiert).

Die Berechnung der Werte (Stabilität, Drosselungs-Zähler, Wh und so weiter) passiert **nicht** im Sketch, sondern in Teil 2. Der Sketch stellt nur dar.

## Die Seiten

| Seite | Inhalt |
|---|---|
| Übersicht | CPU- und GPU-Temperatur und -Last, FPS |
| CPU | Große Anzeige von CPU-Temperatur und -Last mit Balken |
| GPU | Große Anzeige von GPU-Temperatur und -Last mit Balken |
| FPS | FPS und Frametime in ms, darunter der Frametime-Graph (grün bis 16,7 ms, gelb bis 33 ms, darüber rot) |
| Stabilität | Stabilität in %, Avg FPS, 1% Low, 0.1% Low, Jitter, Wechsel, Ruckler und die Datenbasis in Sekunden |
| Strom | CPU- und GPU-Leistung in Watt mit Balken, Summe, Verbrauch in Wh |
| Temperaturen | CPU Package, heißester CPU-Kern, GPU Core, GPU Hotspot, Mainboard, VRM, SSD sowie Status, Zähler und Dauer der thermischen Drosselung |

**Bedienung:** Unten links `<` und rechts `>` antippen blättert durch die Seiten. Die Punkte in der Mitte zeigen die aktuelle Seite.

## Voraussetzungen

- ESP32-S3-Board **JC4827W543** mit USB-C-Datenkabel
- **Arduino IDE** mit dem Board-Paket *esp32 by Espressif Systems*
- Bibliotheken **GFX Library for Arduino** (moononournation) und **TAMC_GT911**

## Installation

1. Boardverwalter öffnen und **esp32 by Espressif Systems** installieren.
2. Bibliotheksverwalter öffnen und **GFX Library for Arduino** sowie **TAMC_GT911** installieren.
3. Unter *Werkzeuge* einstellen:
   - Board: **ESP32S3 Dev Module**
   - USB CDC On Boot: **Enabled** (wichtig, die Messwerte kommen über diese Verbindung)
   - Flash Size: **4MB**
   - PSRAM: **OPI PSRAM**
   - Partition Scheme: **Huge APP** (oder Default 4MB)
4. `esp32_pc_display/esp32_pc_display.ino` öffnen, das Board anschließen, den Port wählen und auf *Hochladen* klicken.
5. Danach Teil 2 auf dem PC einrichten und starten.

Läuft der Upload nicht an (`Connecting...`): BOOT-Taste am Board gedrückt halten, einmal RESET drücken, BOOT loslassen.

Meldet der Upload `Zugriff verweigert` für den COM-Port, hält die Bridge aus Teil 2 den Port besetzt. Die Bridge vorher stoppen (siehe README von Teil 2).

## Einstellungen im Sketch

Diese Zeilen stehen ganz oben in `esp32_pc_display.ino`:

| Einstellung | Wirkung |
|---|---|
| `DISPLAY_ROTATION` | Bild steht auf dem Kopf: `2` oder `0` |
| `DISPLAY_INVERT` | Farben invertiert: `true` oder `false` |
| `GRAPH_MAX_MS` | Höhe des Frametime-Graphen in ms (33 = Skala bis 30 FPS) |
| `CPU_MAX_W`, `GPU_MAX_W` | Skala der Strom-Balken in Watt (Maximalwerte der eigenen Hardware) |

Die Farbschwellen der Temperaturen stehen in der Funktion `drawValues()` im Aufruf von `tColor(wert, warn, krit)`.

## Anschlüsse des Boards im Sketch

| Funktion | Pins |
|---|---|
| Display (QSPI, NV3041A) | CS 45, SCK 47, D0 21, D1 48, D2 40, D3 39 |
| Hintergrundbeleuchtung | GPIO 1 |
| Touch (I2C, GT911) | SDA 8, SCL 4, INT 3, RST 38 |

## Datenformat (Schnittstelle zu Teil 2)

Der Sketch erwartet pro Zeile `Schlüssel:Wert`-Paare, getrennt durch Kommas, am Ende ein Zeilenumbruch. Beispiel:

```
CT:36,CL:5,GT:56,GL:0,FPS:144,FT:69,CP:22,GP:63,...,FS:1
```

Eine Zeile gilt nur, wenn sie den Schlüssel `FS` enthält. Unbekannte Schlüssel werden ignoriert, fehlende Werte bleiben `-1` und erscheinen als `--`. Die serielle Verbindung läuft mit 115200 Baud (bei USB-CDC ohne Bedeutung).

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
| `FS` | Vollbildprogramm im Vordergrund (`1`) oder nicht (`0`), löst die FPS-Seite aus |

## Fehlersuche (Board)

| Problem | Lösung |
|---|---|
| Display zeigt überall `--`, Punkt oben rechts rot | Teil 2 läuft nicht oder erreicht das Board nicht. `USB CDC On Boot` muss auf *Enabled* stehen |
| Bild steht auf dem Kopf | `DISPLAY_ROTATION` von `2` auf `0` ändern (oder umgekehrt) |
| Farben invertiert (Schwarz erscheint hell) | `DISPLAY_INVERT` von `true` auf `false` ändern (oder umgekehrt) |
| Tasten `<` und `>` reagieren an der falschen Stelle | Bild steht auf dem Kopf, Touch und Anzeige passen nicht zusammen: erst `DISPLAY_ROTATION` korrigieren |
| Display verliert zeitweise Farben, Drehung oder Touch | Board an einen USB-Anschluss hinten am Mainboard stecken, kein Hub, kurzes Kabel. Der Sketch korrigiert Drehung und Farbmodus alle 3 Sekunden selbst |
| Upload meldet `Zugriff verweigert` | Bridge (Teil 2) stoppen, dann neu hochladen |

## Verwendete Projekte

- [GFX Library for Arduino](https://github.com/moononournation/Arduino_GFX) (moononournation) für das Display
- [TAMC_GT911](https://github.com/TAMCTec/gt911-arduino) für den Touch

Dieses Projekt steht in keiner Verbindung zu den genannten Projekten und Herstellern. Alle Marken gehören ihren Inhabern.
