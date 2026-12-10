# TuneSync 1.3.0 für Linux (Ubuntu / Debian)

Native Desktop-Anwendung (`PyQt6`) zur Medienverwaltung, Podcast-Synchronisierung und direkten USB-Anbindung von modernen iPhones/iPads sowie klassischen iPods unter Linux.

## Neuerungen in Version 1.3.0 (Human Interface Design)
- **Reduziertes Interface nach Human Interface Guidelines**: Klare visuelle Hierarchie, flache Oberflächen, einheitliche System-Akzentfarbe (`#007aff`) nur für primäre Aktionen.
- **Monochrome Vektor-Piktogramme (`ui/icons.py`)**: Vollständiger Verzicht auf Emojis in Seitenleiste, Symbolleisten, Tabellen, Statusanzeigen und Dialogen.
- **Präzise, knappe Beschriftungen**: Kurze Steuerelement-Titel, zweistufige Source-List-Seitenleiste und übersichtliche Einstellungsformulare ohne erklärende Textblöcke.

## Kernfunktionen
- **Zwei-Wege-Status-Sync**: Abgleich von Wiedergabestatus, Positionen, Zählern und Wertungen mit iPhones/iPads (`ifuse --documents`, u. a. VLC `MediaLibrary.sqlite`) und klassischen iPods (`libgpod`). Auf dem Gerät gelöschte Podcast-Folgen werden automatisch als gespielt markiert.
- **Podcasts**: Apple-Katalog-Suche, RSS/OPML-Import, Hintergrund-Downloads, Aufbewahrungsregeln und granulare Sync-Modi (*Alle ungespielten*, *10/20 neueste*, *je Sendung*).
- **Mediathek**: Listen- und Alben-Ansicht, 3-Spalten-Browser (`Strg+B`), Intelligente Listen (`Strg+Alt+N`), Tag-/Cover-/Liedtext-Editor (`Strg+I`), 10-Band-Equalizer (`Strg+Alt+E`), Tempo (`0,75×–2,0×`), Sprungtasten (`-15s` / `+30s`), MiniPlayer (`Strg+Umschalt+M`), Audio-CD-Import und optionale MP3-Konvertierung beim Sync.
- **Geräte-Werkzeuge**: Live-Akku- und Speicheranzeige, lokales iOS-Backup & Wiederherstellung (`idevicebackup2`) sowie Foto-Import (`DCIM`).

## Installation (Ubuntu / Debian / Linux Mint / Pop!_OS)

```bash
sudo apt update
sudo apt install ./tunesync_1.3.0_all.deb
sudo apt install python3-pyqt6.qtmultimedia gstreamer1.0-plugins-good ffmpeg mpv cdparanoia libgpod4 python3-gpod
```

Start über das Anwendungsmenü (**TuneSync**) oder im Terminal mit `tunesync`.
