# TuneSync 2.2.0 — Flatpak & Linux Desktop (Deutsch / English)

Native Desktop-Anwendung (`PyQt6`) im Stil von klassischem iTunes für **Musik, Filme & Videos, Hörbücher, Podcasts** und **Zwei-Wege-USB-Geräteverwaltung** (moderne iPhones/iPads sowie klassische iPods) — vollständig zweisprachig (**Deutsch & Englisch**) und nach **WCAG 2.1 AA** auf Kontrast, Zielgrößen und überlappungsfreie Geometrie geprüft.

## Highlights in Version 2.2.0
- **Originale iTunes-Geräteansicht (`device_panel.py`)**:
  - Obere iTunes-Geräteleiste mit Geräte-Icon, Akku-Badge und **Fertig / Done**-Button.
  - Klassischer 3-teiliger **Summary-Screen**:
    1. **Geräte-Karte** mit realistischer iPhone-/iPod-Vektorillustration, Kapazität, Seriennummer, iOS-Status, *Nach Update suchen* und *Koppeln*.
    2. **Backups-Karte** mit *Automatisch sichern → Dieser Computer*, *Lokales Backup verschlüsseln*, *Jetzt sichern*, *Backup wiederherstellen…* und *Kamera-Fotos (DCIM) importieren*.
    3. **Optionen-Karte** mit automatischem USB-Sync, Zwei-Wege-Wiedergabestatus, Audio-Transkodierung und iOS-Ziel-App-Wahl.
  - **Mehrfarbiger iTunes-Kapazitätsbalken unten** (*Audio · Filme & TV · Podcasts · Bücher · Fotos · Andere · Frei*) samt *Anwenden* und *Synchronisieren*.
- **Sprach- & Mehrfach-Cover-Auswahl bei allen Online-Metadaten-Suchen (`Strg+I`)**:
  - Sprach-Dropdown (**Systemsprache**, `de-DE`, `en-US`, `fr-FR`, `es-ES`, `it-IT`, `ja-JP`, `pt-BR`, `nl-NL`, `pl-PL`) für TMDB, MusicBrainz, TheAudioDB, OpenLibrary, Google Books und Apple Search.
  - Visuelle **Multi-Cover-Galerie** (z. B. deutsche Poster, englische Poster, textlose Poster & Episoden-Stills von TMDB `/images` oder Front-/Back-/Booklet-Cover aus dem Cover Art Archive) zum direkten Anklicken und verlustfreien Einbetten.
- **Harmonische Bedienelemente & Accessibility (`styles.py`, `ui_auditor.py`)**:
  - Weich abgerundete Dropdowns (`QComboBox`), Zahlenfelder (`QSpinBox` mit feinen Auf-/Ab-Chevrons), Checkboxen und Radiobuttons.
  - Automatisierter UI- & Accessibility-Auditor (`tunesync/ui/ui_auditor.py`): 0 Überlappungen, 0 Text-Abschnitte, Zielgrößen $\ge 24\times 24\text{ px}$ (WCAG 2.5.8) und Textkontraste $\ge 5.4:1$ bis $16.8:1$ (WCAG 2.1 AA).

## Flatpak bauen & installieren (alle Linux-Distributionen)

```bash
chmod +x packaging/build_flatpak.sh
./packaging/build_flatpak.sh
flatpak install --user ./TuneSync-2.2.0.flatpak
flatpak run io.github.tunesync.TuneSync
```

## Direktinstallation unter Ubuntu / Debian (.deb)

```bash
sudo apt update
sudo apt install ./tunesync_2.2.0_all.deb
tunesync
```
