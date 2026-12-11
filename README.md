# TuneSync 2.2.0 — Mediathek & Apple-Geräte-Sync für Linux

Native Desktop-Anwendung (`PyQt6`) im Stil des klassischen iTunes für **Musik, Filme & Videos, Hörbücher, Podcasts** und **Zwei-Wege-USB-Geräteverwaltung** (moderne iPhones/iPads sowie klassische iPods) — vollständig zweisprachig (**Deutsch & English**) und nach **WCAG 2.1 AA** auf Kontrast, Zielgrößen und überlappungsfreie Geometrie geprüft.

<p align="center">
  <img src="assets/store/01-geraeteuebersicht.png" alt="TuneSync Geräteübersicht" width="820">
</p>

**App-ID:** `io.github.PeWieser.TuneSync` · **Lizenz:** MIT · **Plattformen:** alle Linux-Distributionen (Flatpak), Ubuntu/Debian (.deb)

## Installation

### Flatpak (empfohlen, alle Distributionen)

Sobald das Flathub-Review durch ist:

```bash
flatpak install flathub io.github.PeWieser.TuneSync
flatpak run io.github.PeWieser.TuneSync
```

Eigenes Repository (sofort verfügbar, ohne Flathub-Freigabe):

```bash
flatpak remote-add --if-not-exists --user tunesync \
  https://pewieser.github.io/tunesync/repo/tunesync.flatpakrepo
flatpak install --user tunesync io.github.PeWieser.TuneSync
```

Lokales Bundle aus den GitHub-Releases:

```bash
flatpak install --user TuneSync-x86_64.flatpak
```

### Selbst bauen

```bash
# Runtime/Basis einmalig (macht das Skript auch selbst)
flatpak install --user flathub org.kde.Platform//6.11 org.kde.Sdk//6.11 \
  com.riverbankcomputing.PyQt.BaseApp//6.11

./packaging/build_flatpak.sh
flatpak install --user ./TuneSync-2.2.0.flatpak
```

### Ubuntu / Debian (.deb)

```bash
sudo apt install ./tunesync_2.2.0_all.deb   # aus den Releases
```

Nach einer Installation über Flatpak oder das `.deb` erscheint **TuneSync im Anwendungsmenü** unter Audio/Video. Das Paket installiert dafür den Desktop-Eintrag und das App-Symbol; ein direkter Start aus dem Quellordner registriert keinen Menüeintrag.

### USB-Voraussetzung auf dem Host (für iPhone / iPad)

Damit die Sandbox per USB mit iPhones und iPads spricht, muss auf dem Host `usbmuxd` laufen (für App-Container-Mounts zusätzlich `ifuse`):

| Distribution | Befehl |
| --- | --- |
| Ubuntu / Debian / Mint / Pop!_OS | `sudo apt install usbmuxd ifuse` |
| Fedora | `sudo dnf install usbmuxd ifuse` |
| Arch / Manjaro / EndeavourOS | `sudo pacman -S usbmuxd ifuse` |
| openSUSE | `sudo zypper install usbmuxd ifuse` |

Der komplette `libimobiledevice`-Stack (`libusb`, `libplist`, `libimobiledevice-glue`, `libtatsu`, `libusbmuxd`, `libimobiledevice`) ist bereits im Flatpak enthalten.

## Highlights in Version 2.2.0

- **Originale iTunes-Geräteansicht (`device_panel.py`)** mit Geräteleiste, Akku-Badge und klassischem 3-teiligem Summary-Screen: Geräte-Karte, Backup-Karte (inkl. *Jetzt sichern*, *Backup wiederherstellen*, DCIM-Foto-Import) und Options-Karte.
- **Mehrfarbiger iTunes-Kapazitätsbalken** (*Audio · Filme & TV · Podcasts · Bücher · Fotos · Andere · Frei*).
- **Sprach- & Mehrfach-Cover-Auswahl** bei allen Online-Metadaten-Suchen (`Strg+I`): TMDB, MusicBrainz + Cover Art Archive, TheAudioDB, OpenLibrary, Google Books und Apple Search, mit Sprach-Dropdown (`de-DE`, `en-US`, `fr-FR`, …) und Cover-Galerie.
- **Verlustfreies Schreiben** von Tags und Covern über Mutagen (`MP4`/`M4V` inkl. `tvsh`/`tvsn`/`tves`/`stik`) und FFmpeg (`MKV`/`MOV`/`AVI`/`MP4` `attached_pic`).
- **Harmonische Bedienelemente & Accessibility** (`styles.py`, `ui_auditor.py`): abgerundete Dropdowns, Spinboxen, Checkboxen; automatisierter Auditor prüft Überlappungen, Zielgrößen (WCAG 2.5.8) und Textkontraste (WCAG 2.1 AA).

## Flatpak-Veröffentlichung

Alle Dateien für eine Flathub-Einreichung liegen im Repo:

| Datei | Zweck |
| --- | --- |
| `io.github.PeWieser.TuneSync.json` | Manifest (`org.kde.Platform//6.11` + `com.riverbankcomputing.PyQt.BaseApp//6.11`), alle Quellen mit SHA256 und `x-checker-data` |
| `flatpak/python3-dependencies.json` | gepinnte PyPI-Wheels (kein Netzzugriff beim Build) |
| `flatpak/*.metainfo.xml` | AppStream-Metadaten, OARS, Screenshots, Release-Historie |
| `flatpak/*.desktop`, `flatpak/*.svg` | Desktop-Eintrag und Icon |
| `.github/workflows/flatpak.yml` | CI: Lint, Bundles für `x86_64`/`aarch64`, eigenes Repository über GitHub Pages |
| `FLATHUB.md` | Schritt-für-Schritt-Anleitung zur Einreichung |
| `ANLEITUNG.md` | **einfache Schritt-für-Schritt-Anleitung** zum Testen und Veröffentlichen |
| `TESTING.md` | ausführliche Testanleitung mit Fehlersuche |
| `assets/store/` | Screenshots fuer den Flathub-Store |
| `.github/workflows/build-flatpak.yml` | manueller Build, der fertige Bundles als Release ablegt |
| `tools/import_history.py` | baut die Git-Historie aus den Release-Archiven nach |
| `flathub/pr-body.md` | fertiger Text für den Flathub-Pull-Request |

Abhängigkeiten aktualisieren:

```bash
python3 flatpak/update-python-deps.py
```

## Veröffentlichen und testen

1. Einfach erklärt: [ANLEITUNG.md](ANLEITUNG.md)
2. Ausführlich: [TESTING.md](TESTING.md) und [FLATHUB.md](FLATHUB.md)

## Entwicklung

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install PyQt6 pytest requests mutagen feedparser
QT_QPA_PLATFORM=offscreen pytest tests -q
```

## Projektstruktur

```
tunesync/
  core/    apple_sync, database, library, metadata_fetcher, podcasts, player, i18n
  ui/      main_window, device_panel, track_info_dialog, styles, ui_auditor, …
flatpak/   Metainfo, Desktop-Datei, Icon, Python-Abhängigkeiten
packaging/ build_flatpak.sh, build_deb.sh, install_ubuntu_debian.sh
tests/     Kern- und Headless-UI-Tests
```

## Lizenz

MIT — siehe [LICENSE](LICENSE).
