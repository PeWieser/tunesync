# TuneSync 2.1.0 — Flatpak & Linux Desktop (Deutsch / English)

Native Desktop-Anwendung (`PyQt6`) im Stil von klassischem iTunes für **Musik, Filme & Videos, Hörbücher, Podcasts** und **Zwei-Wege-USB-Geräteverwaltung** (moderne iPhones/iPads sowie klassische iPods) — vollständig zweisprachig (**Deutsch & Englisch**).

## Highlights in Version 2.1.0
- **Klassische iTunes-Hierarchie & Zebrastreifen**:
  - Gleichberechtigte Medien- und Geräteverwaltung (`Musik`, `Filme & Videos`, `Hörbücher`, `Podcasts` unter `MEDIATHEK / LIBRARY`, gefolgt von `GERÄTE / DEVICES` und `LISTEN / PLAYLISTS`).
  - Dezente abwechselnde Zeilenfarben (`#ffffff` / `#f3f5f8`) wie im Original-iTunes.
- **Integrierter Online-Metadaten- & Cover-Editor (`Strg+I`)**:
  - **Filme & Serien (`TMDB`)**: Direkter Abruf von Titel, Regie/Studio, Jahr, Genre, Handlung, Staffel/Folge (`S01E04`-Dateinamen-Erkennung) und Poster; verlustfreies Zurückschreiben per Mutagen (`MP4`/`M4V` inkl. `tvsh`/`tvsn`/`tves`/`stik`) und **FFmpeg** (`MKV`/`MOV`/`AVI`/`MP4` `attached_pic`, ohne leere Felder zu überschreiben — nach dem Vorbild von `PeWieser/videometaeditor`).
  - **Musik**: **MusicBrainz + Cover Art Archive**, **TheAudioDB** und **Apple / iTunes Search**.
  - **Hörbücher**: **OpenLibrary**, **Google Books** und **Apple Books**.
- **Zweisprachig (Deutsch & Englisch)**: Sofortige Live-Umschaltung in den Einstellungen (`Strg+,` / Zahnrad-Symbol), dort werden auch die API-Schlüssel (`TMDB`, optional `TheAudioDB`, `AcoustID`, `Google Books`) hinterlegt.
- **Flatpak-Architektur (`io.github.tunesync.TuneSync`)**: Läuft distributionsübergreifend auf Fedora, Arch, Ubuntu, Debian, Linux Mint, openSUSE und SteamOS.

## Flatpak bauen & installieren (alle Linux-Distributionen)

```bash
chmod +x packaging/build_flatpak.sh
./packaging/build_flatpak.sh
flatpak install --user ./TuneSync-2.1.0.flatpak
flatpak run io.github.tunesync.TuneSync
```

## Direktinstallation unter Ubuntu / Debian (.deb)

```bash
sudo apt update
sudo apt install ./tunesync_2.1.0_all.deb
tunesync
```
