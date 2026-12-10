# TuneSync v1.2.0 für Linux (Ubuntu / Debian)

**TuneSync** ist eine native grafische Linux-Desktop-Anwendung (`PyQt6`) im vertrauten **iTunes-Layout**, mit der du deine Musik-, Hörbuch- und Videomediathek verwaltest, Podcasts mit allen gewohnten iTunes-Automatismen im Hintergrund abonnierst und Inhalte **bidirektional (Zwei-Wege-Status-Sync)** per USB mit **modernen iPhones/iPads** sowie **klassischen iPods** synchronisierst.

---

## Neu in Version 1.2.0 (Vollständiges iTunes-Feature-Upgrade + Zwei-Wege-Status)

### 1. 🔄 Bidirektionaler Zwei-Wege-Status-Sync (Gerät ↔ TuneSync)
- **Moderne iPhones & iPads (`ifuse --documents`)**:
  - Liest vor dem Übertragen neuer Dateien die Wiedergabe-Datenbank im App-Container aus (z. B. **VLC `MediaLibrary.sqlite`** `ZPLAYCOUNT` / `ZLASTPOSITION` sowie `.tunesync_state.json`) und übernimmt gehörte Episoden, Wiedergabepositionen, Zähler und Wertungen zurück in TuneSync.
  - **„Auf dem iPhone gelöscht = Gehört“**: Wenn du unterwegs in VLC, foobar2000 oder BookPlayer eine fertig gehörte Podcast-Folge löschst, erkennt TuneSync das anhand seines Geräte-Manifests (`device_synced_items`) und markiert die Folge auf dem PC automatisch als **Gespielt** (inklusive Greifen deiner Behalten-Regeln).
- **Klassische iPods (`libgpod` & Rockbox)**:
  - Liest `playcount`, `recent_playcount`, `rating` (`0–100` → `0–5 Sterne`) und `bookmark_time` direkt aus der iPod-Datenbank zurück in deine Linux-Mediathek.

### 2. ⚙️ Intelligente Wiedergabelisten (Smart Playlists, `Strg+Alt+N`)
- Dynamischer Regel-Baukasten wie in iTunes: Filtere nach `Genre`, `Künstler`, `Album`, `Titel`, `Wertung (Sterne)`, `Wiedergaben`, `Jahr`, `Bitrate` oder `Medienart`.
- Unterstützt `UND` (`all`) / `ODER` (`any`), Maximal-Limit (z. B. *„25 am häufigsten gespielte Titel“* oder *„Top-Bewertet 4+ Sterne“*) und synchronisiert sich nahtlos als `.m3u8` auf deine Apple-Geräte.

### 3. ℹ️ `Strg+I` Metadaten-, Liedtext- & Cover-Editor
- Klassischer iTunes-„Informationen“-Dialog mit den Reitern **Details**, **Cover**, **Liedtext** und **Datei**.
- Schreibt geänderte Tags, Sterne-Wertungen, Liedtexte (`USLT` / `©lyr` / `LYRICS`) und eingebettete Cover-Bilder (`APIC` / `covr` / `FLAC Picture`) über `mutagen` direkt in deine MP3-, M4A/MP4- und FLAC-Dateien sowie in die SQLite-Datenbank zurück.

### 4. ▥ Klassischer 3-Spalten-Browser (`Strg+B`)
- Einblendbare Filterspalten **Genres | Künstler | Alben** direkt über der Titelliste zum blitzschnellen Navigieren großer Musiksammlungen.

### 5. ↺15s / 30s↻ Skip-Buttons & Podcast-Wiedergabetempo (`0,75×` – `2,0×`)
- Direkte Sprungtasten (`-15s` zurück, `+30s` vor) und mehrstufiger Temporegler (`0.75×`, `1.0×`, `1.25×`, `1.5×`, `1.75×`, `2.0×`) in der oberen Transportleiste.

### 6. 🎚 10-Band-Equalizer & Crossfade (`Strg+Alt+E`)
- 10 Frequenzbänder (`32 Hz` bis `16 kHz`, `-12 dB` bis `+12 dB`) mit 12 klassischen iTunes-Presets (*Flat, Acoustic, Bass Booster, Classical, Electronic, Hip-Hop, Jazz, Loudness, Pop, Rock, Spoken Word / Podcast, Vocal Booster*) sowie einstellbarem **Titel-Überblenden (`0–12 s`)**.

### 7. 💿 Audio-CD-Import & On-the-fly FFmpeg-Konvertierung
- **Audio-CD-Ripping** über `cdparanoia` + `ffmpeg` direkt in die Mediathek.
- **On-the-fly Transcoding beim Geräte-Sync**: Wandelt `FLAC`, `OGG`, `OPUS` und `WAV` beim Synchronisieren auf Wunsch automatisch mit wählbarer Bitrate (`128–320 kbps`) in kompatibles MP3 um (ideal für klassische iPods!).

### 8. 📷 Ein-Klick DCIM-Foto-/Video-Import & ♻️ Backup-Wiederherstellung
- Im Geräte-Tab **Backups, Fotos & Verlauf** lassen sich jetzt neben Vollbackups (`idevicebackup2 backup`) auch bestehende Backups **wiederherstellen (`idevicebackup2 restore`)** sowie Kamera-Fotos und -Videos (`HEIC`, `JPG`, `MOV`, `MP4`) aus dem `DCIM`-Ordner importieren.

---

## Ebenfalls enthalten (aus v1.0 & v1.1)
- **Live-Akkustand & Ladezustand** (`⚡ Wird geladen`, `🔌 Vollständig geladen`, `🔋 Entlädt`) in Seitenleiste & Geräte-Header.
- **Granulare Podcast-Sync-Modi** (*Alle ungespielten*, *10/20 neueste global*, *10/5/3/1 neueste pro Podcast*, *Alles synchronisieren*).
- **Cover-Grid-Ansicht (`Strg+2`)**, **Schwebender MiniPlayer (`Strg+Umschalt+M`)**, **Hintergrund-Download-Warteschlange (`Strg+J`)** & **System-Tray**.

---

## Schnellinstallation auf Ubuntu / Debian / Linux Mint / Pop!_OS

Lade **`tunesync_1.2.0_all.deb`** aus deinem Google-Drive-Ordner `Linux_Apple_Media_Sync_Project` herunter und führe im Terminal aus:

```bash
sudo apt update
sudo apt install ./tunesync_1.2.0_all.deb
sudo apt install python3-pyqt6.qtmultimedia gstreamer1.0-plugins-good ffmpeg mpv cdparanoia libgpod4 python3-gpod
```

Starte die Anwendung anschließend über dein Anwendungsmenü (**TuneSync**) oder im Terminal mit `tunesync`.
