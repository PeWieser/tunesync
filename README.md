# TuneSync 2.0.0 — Flatpak & Linux Desktop

Native Desktop-Anwendung (`PyQt6`) für Mediathek, Podcasts und Zwei-Wege-USB-Synchronisierung mit iPhones, iPads und klassischen iPods.

## Neu in Version 2.0.0
- **Selbsterklärendes Icon-First-Interface**: Steuerung über klare monochrome Vektor-Piktogramme (`QPainter`) statt Text-Buttons; keine Emojis, minimale Beschriftungen, grafische 5-Punkte-Wertung und reine Symbol-Statusspalten.
- **Flatpak-Architektur (`io.github.tunesync.TuneSync`)**: Distributionsübergreifend lauffähig auf Fedora, Arch, Ubuntu, Debian, Linux Mint, openSUSE, Pop!_OS und SteamOS sowie vorbereitet für **Flathub**.

## Flatpak bauen & installieren (alle Linux-Distributionen)

```bash
chmod +x packaging/build_flatpak.sh
./packaging/build_flatpak.sh
flatpak install --user ./TuneSync-2.0.0.flatpak
flatpak run io.github.tunesync.TuneSync
```

> Hinweis für USB-Geräte auf dem Host-System: Für die USB-Kommunikation mit iPhones/iPads muss auf dem Host der Systemdienst `usbmuxd` aktiv sein (`sudo apt install usbmuxd ifuse` / `sudo dnf install usbmuxd ifuse` / `sudo pacman -S usbmuxd ifuse`). `libimobiledevice` ist direkt im Flatpak enthalten; `ifuse` auf dem Host wird aus der Sandbox transparent angesteuert.

## Alternativ: Direktinstallation unter Ubuntu / Debian (.deb)

```bash
sudo apt update
sudo apt install ./tunesync_2.0.0_all.deb
tunesync
```
