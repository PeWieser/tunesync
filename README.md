# TuneSync für Linux (Ubuntu / Debian)

**TuneSync** ist eine native grafische Linux-Desktop-Anwendung (`PyQt6`) im vertrauten **iTunes-Layout**, mit der du deine Musik-, Hörbuch- und Videomediathek verwaltest, Podcasts mit allen gewohnten iTunes-Automatismen abonnierst und Inhalte direkt per USB mit **modernen iPhones/iPads** sowie **klassischen iPods** synchronisierst.

---

## Funktionsumfang im Überblick

### 1. Vertraute iTunes-Benutzeroberfläche
- **Obere Transport- & LCD-Leiste**: Play/Pause, Vor/Zurück, Lautstärke, zentrales iTunes-LCD mit Zeitanzeige & Fortschritts-Scrubber sowie globale Echtzeit-Suche.
- **Linke Quellen-Seitenleiste**: Mediathek (*Musik, Podcasts, Hörbücher, Filme & Videos*), alle abonnierten Podcasts (mit Ungespielt-Zähler), verbundene Apple-Geräte und Wiedergabelisten.
- **Mediathek-Details**: Titel-Häkchen für selektiven Geräte-Sync, 5-Sterne-Bewertung, Wiedergabezähler, Ordner-Scanner und `.m3u8`-Playlist-Export.

### 2. Vollständige iTunes-Podcast-Funktionen
- **Offizieller Apple Podcast Katalog**: Integrierte Live-Suche über die Apple/iTunes Search API – Podcasts direkt anklicken und abonnieren.
- **RSS/Atom & OPML**: Abonnieren beliebiger Feed-URLs sowie Import/Export von `.opml`-Abolisten.
- **Automatischer Feed-Check & Auto-Download**: Ein Hintergrund-Timer prüft regelmäßig alle abonnierten Feeds und lädt neue Episoden vollautomatisch auf deinen Linux-Rechner herunter.
- **Aufbewahrungs- & Aufräumregeln (pro Podcast einstellbar)**:
  - *Neue Folgen automatisch laden* (Ein/Aus)
  - *Behalten*: Alle ungespielten Folgen / Letzte 3, 5, 10 Folgen / Alle Folgen
  - *Gespielte Folgen automatisch löschen* (bereinigt gehörte Episoden automatisch auf PC & beim nächsten Sync auch auf dem iPhone/iPod).

### 3. Apple-Geräte-Synchronisierung (Beide Gerätewelten)
- **Moderne iPhones & iPads (iOS / iPadOS 17, 18+ ohne Jailbreak)**:
  - Erkennt angesteckte Geräte automatisch über `usbmuxd` / `libimobiledevice` (`idevice_id`, `ideviceinfo`, `idevicepair`).
  - Zeigt Modell, iOS-Version, Akkustand und freie/belegte Speicherkapazität an.
  - Synchronisiert Musik, `.m3u8`-Wiedergabelisten und heruntergeladene Podcast-Folgen automatisch beim Anstecken über Apples offizielles **AFC App Document Sharing** (`ifuse --documents <APP_ID>`) direkt in kostenlose iOS-Player wie **VLC for Mobile**, **foobar2000 mobile** oder **BookPlayer**.
  - Unterstützt vollständige lokale iPhone/iPad-Backups über `idevicebackup2`.
- **Klassische iPods (iPod Classic, Nano, Mini, Shuffle)**:
  - Erkennt gemountete `iPod_Control`-Laufwerke automatisch und schreibt Musik sowie Podcasts (mit Podcast-Flag & Merken der Wiedergabeposition) direkt über `libgpod` (`python3-gpod`) in die native `iTunesDB` (bzw. im Ordner-Modus für Rockbox-iPods).

---

## Schnellinstallation auf Ubuntu / Debian / Linux Mint

### Variante A: Direkt über das `.deb`-Paket (empfohlen, liegt in deinem Google Drive Ordner!)
Lade `tunesync_1.0.0_all.deb` aus deinem Google-Drive-Ordner `Linux_Apple_Media_Sync_Project` herunter und führe im Terminal aus:

```bash
sudo apt update
sudo apt install ./tunesync_1.0.0_all.deb
# Optional für Audio-Wiedergabe & klassische iPods:
sudo apt install python3-pyqt6.qtmultimedia gstreamer1.0-plugins-good libgpod4 python3-gpod
```

Danach findest du **TuneSync** direkt in deinem Ubuntu/Debian-Anwendungsmenü oder startest es mit:
```bash
tunesync
```

### Variante B: Über das mitgelieferte Installationsskript aus dem Quellordner
```bash
chmod +x packaging/install_ubuntu_debian.sh
./packaging/install_ubuntu_debian.sh
```

---

## Ersteinrichtung mit deinem iPhone / iPad
1. Installiere auf deinem iPhone/iPad einmalig kostenfrei **VLC for Mobile**, **foobar2000** oder **BookPlayer** aus dem App Store.
2. Schließe das entsperrte iPhone per USB-Datenkabel an deinen Ubuntu/Debian-PC an und tippe auf dem iPhone auf **„Diesem Computer vertrauen“** (oder klicke in TuneSync auf *Koppeln (Trust)*).
3. Wähle dein Gerät links unter **APPLE-GERÄTE** aus, stelle deine gewünschten Musik- und Podcast-Regeln ein (z. B. *„Alle ungespielten Folgen automatisch synchronisieren“*) und klicke auf **Jetzt synchronisieren**. Ab sofort erledigt TuneSync das beim Anstecken automatisch!
