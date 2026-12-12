# TuneSync lokal bauen und testen

Zwei Wege: **Flatpak** (so wird es auf Flathub aussehen — damit testest du auch die
Sandbox, also USB-Zugriff, Dateisystem-Rechte und fehlende Host-Bibliotheken) und
**direkt aus dem Quellbaum** (schnellste Schleife beim Weiterentwickeln).

---

## A. Flatpak lokal bauen (das ist der wichtige Test)

### 1. Werkzeuge installieren

```bash
# Ubuntu / Debian / Mint
sudo apt install flatpak flatpak-builder

# Fedora
sudo dnf install flatpak flatpak-builder

# Arch / Manjaro
sudo pacman -S flatpak flatpak-builder

# openSUSE
sudo zypper install flatpak flatpak-builder
```

Flathub als Quelle hinzufügen (einmalig, als Benutzer):

```bash
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
```

Danach einmal ab- und wieder anmelden, damit
`~/.local/share/flatpak/exports/bin` im `PATH` liegt. Prüfen:

```bash
flatpak --version
```

### 2. Bauen

```bash
cd ~/tunesync      # bzw. dein Klon des Repos
./packaging/build_flatpak.sh
```

Das Skript holt Runtime, SDK und PyQt-BaseApp (zusammen rund 1 GB), kompiliert den
kompletten `libimobiledevice`-Stack und erzeugt `TuneSync-2.2.0.flatpak` im
Projektverzeichnis. Erster Durchlauf: je nach Leitung 10–30 Minuten. Folgebuilds
sind dank Cache deutlich schneller.

### 3. Installieren und starten

```bash
flatpak install --user ./TuneSync-2.2.0.flatpak
flatpak run io.github.PeWieser.TuneSync
```

### 4. Was du in der Sandbox gezielt testen solltest

| Test | Erwartung | Wenn es hakt |
| --- | --- | --- |
| App startet, Mediathek anlegen | Fenster im iTunes-Stil, keine Emojis in der Buttonleiste | `flatpak run --command=python3 io.github.PeWieser.TuneSync -c "import tunesync; print(tunesync.__version__)"` |
| Musikordner hinzufügen | Zugriff auf `~/Musik`, `~/Videos`, `~/Bilder`, `~/Downloads` | genau diese Ordner sind freigegeben, andere nur über den Dateidialog |
| Podcast abonnieren und Folge laden | Netzwerk-Download funktioniert | `--share=network` ist gesetzt |
| Wiedergabe | Ton läuft über PulseAudio | auf PipeWire-Systemen über die PulseAudio-Kompatibilität |
| Metadaten holen (`Strg+I`) | TMDB-/MusicBrainz-Abfrage klappt | API-Schlüssel in den Einstellungen hinterlegen |
| **iPhone anstecken** | Gerät erscheint in der Seitenleiste | siehe Punkt 5 |
| Video-Metadaten schreiben | funktioniert ohne Host-ffmpeg | Host-`ffmpeg` ist nur optionaler Fallback |

### 5. iPhone / iPad in der Sandbox

Auf dem **Host** muss `usbmuxd` laufen — dieser Daemon hält die USB-Verbindung; eine
Sandbox-App kann das nicht selbst übernehmen:

```bash
sudo apt install usbmuxd ifuse          # Debian/Ubuntu
sudo systemctl status usbmuxd           # sollte aktiv sein
```

Die App spricht den Daemon über `/run/usbmuxd` an (im Manifest freigegeben). Wenn kein
Gerät erscheint:

```bash
# sind die Bibliotheken im Flatpak vorhanden?
flatpak run --command=sh io.github.PeWieser.TuneSync -c "ls /app/lib/libimobiledevice* /app/bin/idevice*"

# sieht usbmuxd auf dem Host das Gerät?
idevice_id -l
```

`idevice_id -l` liefert nichts, obwohl das Gerät steckt: Host-Problem (Kabel,
Vertrauen-Dialog am iPhone, `usbmuxd` nicht aktiv).

### 6. Logs ansehen

```bash
flatpak run io.github.PeWieser.TuneSync         # Ausgaben direkt im Terminal
journalctl --user -f | grep -i tunesync         # Systemmeldungen
```

### 7. Sauber deinstallieren

```bash
flatpak uninstall --user io.github.PeWieser.TuneSync
rm -rf ~/.var/app/io.github.PeWieser.TuneSync   # auch die App-Daten
```

---

## B. Ohne Flatpak, direkt aus dem Quellbaum

Schneller Weg zum Entwickeln; die Sandbox wird dabei **nicht** getestet.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install PyQt6 pytest requests mutagen feedparser

# starten (Geräteansicht zeigt nur tatsächlich erkannte Hardware)
python3 -m tunesync.main

# Tests (Geräte-/USB-Aufrufe werden in Unit-Tests gemockt; keine Demo-Geräte im App-Pfad)
QT_QPA_PLATFORM=offscreen pytest tests -q
```

Unter Ubuntu/Debian zusätzlich die Systempakete aus
`packaging/install_ubuntu_debian.sh` (PyQt6, usbmuxd, libimobiledevice, ffmpeg).

---

## C. Vorprüfung ohne Flatpak-Werkzeuge

Läuft überall, auch in einer CI:

```bash
python3 packaging/validate_flatpak.py
```

Prüft Manifest, SHA256-Einträge, AppStream (ID, Lizenz, Screenshots, Releases),
Desktop-Datei und Icon — genau die Punkte, an denen Flathub-Rejections entstehen.
