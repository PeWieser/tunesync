# TuneSync 2.2.0 — Mediathek & Apple-Geräte-Sync für Linux

Native Desktop-Anwendung (`PyQt6`) mit iTunes-inspirierter Oberfläche für eine **lokale Mediathek** aus Musik, Filmen, Hörbüchern und Podcasts. Gerätefunktionen sind bewusst begrenzt und generationsabhängig: iOS-Medien werden in unterstützte App-Dokumente kopiert; klassische iPods benötigen je nach Modell optionale `libgpod`-Unterstützung. Das Projekt ist kein nachgewiesener Vollersatz für iTunes. Die Oberfläche ist zweisprachig (**Deutsch & English**); automatisierte UI-Tests prüfen ausgewählte Kontrast-, Zielgrößen- und Geometrieeigenschaften.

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

- **iTunes-inspirierte Geräteübersicht (`device_panel.py`)** mit Geräteleiste, Akku-Badge und dreiteiligem Summary-Screen: Geräte-Karte, Backup-Karte (*Jetzt sichern*, getrenntes *Backup wiederherstellen*, separater DCIM-Import) und Options-Karte. Das Layout ist eine Annäherung, keine pixelgenaue oder funktionale iTunes-Parität.
- **Mehrfarbiger iTunes-Kapazitätsbalken** (*Audio · Filme & TV · Podcasts · Bücher · Fotos · Andere · Frei*).
- **Sprach- & Mehrfach-Cover-Auswahl** bei allen Online-Metadaten-Suchen (`Strg+I`): TMDB, MusicBrainz + Cover Art Archive, TheAudioDB, OpenLibrary, Google Books und Apple Search, mit Sprach-Dropdown (`de-DE`, `en-US`, `fr-FR`, …) und Cover-Galerie.
- **Verlustfreies Schreiben** von Tags und Covern über Mutagen (`MP4`/`M4V` inkl. `tvsh`/`tvsn`/`tves`/`stik`) und FFmpeg (`MKV`/`MOV`/`AVI`/`MP4` `attached_pic`).
- **Harmonische Bedienelemente & Accessibility** (`styles.py`, `ui_auditor.py`): abgerundete Dropdowns, Spinboxen, Checkboxen; automatisierter Auditor prüft Überlappungen, Zielgrößen (WCAG 2.5.8) und Textkontraste (WCAG 2.1 AA).

## Gerätefunktionen und bekannte Grenzen

- **Kein Demo-Gerät im normalen App- oder CLI-Pfad.** Ohne erkannte Hardware bleibt die Geräteansicht leer. Synthetische Screenshot-Fixtures werden ausschließlich durch ein separates, isoliertes Screenshot-Harness erzeugt.
- **iOS-Mediensynchronisierung ist kein nativer iTunes-Mediathekssync:** TuneSync kopiert Dateien in unterstützte App-Dokumente; es beschreibt nicht Apples Musik-/TV-Bibliothek. Klassische iPods verwenden optional `libgpod`; Fallbacks für Ordner-Player sind keine native iTunesDB-Synchronisierung. Eine umfassende Hardware-Matrix ist nicht validiert.
- **Backup, Restore und Synchronisierung sind getrennte Abläufe.** Das lokale Backup liest/kopiert Gerätedaten, aber Upstream-`idevicebackup2` öffnet die geräteseitige Sync-Sperrdatei schreibfähig und sperrt sie exklusiv. Deshalb wird kein strikt schreibfreier Ablauf zugesichert. Eine Änderung von Nutzerdaten wurde nicht nachgewiesen; reale Hardware wurde hier nicht getestet. Restore ist separat und kann Gerätedaten/Einstellungen überschreiben.
- **Backup-Parität:** TuneSync bietet nur ein manuell gestartetes lokales iOS-Backup; den Zielordner wählt man bei jedem Start. Automatische Backups bei Geräteverbindung, eine Backup-Verwaltungsliste, Verschlüsselung und iCloud-Backup sind nicht implementiert. Synchronisierte Medien und weitere von Apple ausgeschlossene Inhalte müssen separat gesichert werden.
- **Apple-Podcasts:** Es gibt öffentliche Katalogsuche und RSS/OPML-Funktionen, aber keinen unterstützten Abruf persönlicher, Apple-Account-gebundener Abos. Es gibt daher keine Apple-ID-Anmeldung oder behauptete persönliche Abo-Synchronisierung.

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
