# TuneSync v1.1 für Linux (Ubuntu / Debian)

**TuneSync** ist eine native grafische Linux-Desktop-Anwendung (`PyQt6`) im vertrauten **iTunes-Layout**, mit der du deine Musik-, Hörbuch- und Videomediathek verwaltest, Podcasts mit allen gewohnten iTunes-Automatismen im Hintergrund abonnierst und Inhalte direkt per USB mit **modernen iPhones/iPads** sowie **klassischen iPods** synchronisierst.

---

## Highlights & neue Funktionen in Version 1.1

### 1. Live-Akkustand & Ladezustand für Apple-Geräte
- Liest über `ideviceinfo -q com.apple.mobile.battery` live den **Prozentwert (`BatteryCurrentCapacity`)** sowie den **Ladezustand (`BatteryIsCharging`, `FullyCharged`, `ExternalConnected`)** deines iPhones/iPads aus.
- Zeigt den Status sowohl kompakt in der **linken Seitenleiste** (z. B. `📱 iPhone [⚡88%]` oder `🔋64%`) als auch prominent mit farbigem Status-Badge (`⚡ Wird geladen`, `🔌 Vollständig geladen`, `🔋 Entlädt`) und eigenem Akku-Balken im Geräte-Header an.

### 2. Granulare Podcast-Synchronisierungs-Auswahl (wie in iTunes)
Im Geräte-Tab **Podcasts** kannst du beim Synchronisieren exakt festlegen, was auf dein Apple-Gerät übertragen werden soll:
- **Alle heruntergeladenen Folgen (Alles synchronisieren)**
- **Alle ungespielten Folgen**
- **Die 10 neuesten Folgen (über alle Podcasts hinweg)** oder **Die 20 neuesten Folgen**
- **Die 10 / 5 / 3 / 1 neuesten Folgen pro Podcast**
- **Die 10 / 5 neuesten ungespielten Folgen pro Podcast**
- Optional: *Nur ausgewählte Podcasts einbeziehen* & *Bereits gehörte Folgen beim nächsten Sync automatisch vom Apple-Gerät löschen*.

### 3. iTunes Cover-Grid-Ansicht (Alben & Podcasts)
- Umschaltbar per Button (`☰ Liste` / `⊞ Cover-Grid`) oder per Tastenkürzel **`Strg+1` / `Strg+2`**.
- Extrahiert eingebettete Cover (`ID3 APIC`, `MP4 covr`, `FLAC Picture` oder `cover.jpg`) automatisch beim Import und lädt Podcast-Artworks lokal herunter; fehlende Cover erhalten ein hochwertiges Apple-Music-Verlaufscover.
- Doppelklick auf ein Album oder Podcast-Cover öffnet direkt die zugehörigen Titel bzw. Episoden.

### 4. Schwebender iTunes-MiniPlayer (`Strg+Umschalt+M`)
- Kompakter, dunkler **Always-on-Top MiniPlayer** mit großem Cover, Titel/Show-Anzeige, Fortschritts-Scrubber, Play/Pause, Vor/Zurück, Lautstärkeregler und Schnellrückkehr zur Vollansicht (`⤢ Vollansicht`).

### 5. Echte Hintergrund-Downloads & Aktivitätsfenster (`Strg+J`)
- Eigene mehrspurige Hintergrund-Warteschlange (`BackgroundDownloadManager`) lädt neue Podcast-Folgen asynchron herunter, ohne die Oberfläche zu blockieren.
- Über den Button **`⬇ Downloads (N)`** oben rechts siehst du jederzeit den Live-Fortschritt in MB/% und kannst einzelne Downloads abbrechen.
- Unterstützt **System-Tray-Weiterlauf**: Wenn du das Hauptfenster schließt, während noch Episoden heruntergeladen werden, lädt TuneSync im System-Tray sauber weiter.

---

## Schnellinstallation auf Ubuntu / Debian / Linux Mint

Lade **`tunesync_1.1.0_all.deb`** aus deinem Google-Drive-Ordner `Linux_Apple_Media_Sync_Project` herunter und führe im Terminal aus:

```bash
sudo apt update
sudo apt install ./tunesync_1.1.0_all.deb
sudo apt install python3-pyqt6.qtmultimedia gstreamer1.0-plugins-good libgpod4 python3-gpod
```

Starte die Anwendung anschließend über dein Anwendungsmenü (**TuneSync**) oder im Terminal mit `tunesync`.
