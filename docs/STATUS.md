# Status: TuneSync 3.0 (Branch `feature/itunes-parity`)

Übergabe für [PR #10](https://github.com/PeWieser/tunesync/pull/10) und [PLAN.md](PLAN.md).
Maßgeblich sind die Dateien auf diesem Branch, nicht ein temporärer Klon. Jeden abgeschlossenen Schritt hier sichern.

## Aktueller Stand

- **Phase 0 (`bb8a7c9`):** lesende Geräteprobe samt Tests, Probe-Kommando und rustunes 0.4.0 (nur x86_64) im Manifest. Bundle und Hardware noch nicht abgenommen.
- **App:** Der frühere lokale Entwurf `68ab0c3` wurde nicht gepusht und ist nach dem Reset nicht verfügbar. Kein Patch oder ZIP ist im Repository vorausgesetzt. Die bisherige Oberfläche und ihre Tests bleiben erhalten, bis die neue Variante einsatzfähig ist.
- **Benötigte Originale:** `custom-itunes-ui-prototype.zip`, `INFO-ITUNES-KLON-FUER-KI.md` und der angekündigte `ipod-sync`-Quellcode samt Tests. Keine Demo-Medien, personenbezogenen Geräteberichte oder echten Backups einchecken.

## Entscheidungen und offene Arbeit

1. Deutsche React-Oberfläche aus dem Prototyp in Qt WebEngine mit QWebChannel; Python, SQLite und Linux-Flatpak bleiben. Kein Electron/Tauri. Zuerst die Schnittstelle mit echten Daten testen, anschließend die Ansichten anschließen. Keine simulierten Titel, Konten, Käufe, Cloud-, Radio- oder Gerätefunktionen. Leere Mediathek ohne Beispieldaten.
2. Migration ohne Datenverlust, Mediathek, Playlists, Favoriten, Bewertungen, Hörposition, Import, Wiedergabe, Podcasts, Cover Flow und Gerätestatus. Web-Build ins Python-Paket und in den Offline-Flatpak-Build integrieren, App-Start und CI prüfen.
3. iPod touch 1G (iOS 3.1.3): Die frühere pauschale hash72-Annahme ist zurückgezogen. Den tatsächlichen Gerätebefund anhand der Originalanleitung und der Tests prüfen, bevor ein Schreibpfad aktiviert wird.
4. iPhone 6s (iOS 15.8.8): rustunes 0.4.0 gibt diese Version nicht frei. Der angekündigte ATC-Pfad ist noch nicht geprüft oder eingebunden. Bis dahin keine native Unterstützung behaupten.
5. Vollabgleich und Backup-Restore sind bewusst abweichend von den Add-only-Regeln vorgesehen. Vor Löschungen Änderungen und Zielgerät anzeigen, Backup anbieten und explizit bestätigen lassen. Restore separat bestätigen. Kein automatischer destruktiver Sync beim Anschließen.
6. Weitere Phasen, Tests und Veröffentlichung siehe PLAN.md. Apple-ID-Podcast-Abgleich zuletzt.

## Lesende Geräteprobe

```bash
sudo apt install usbmuxd libimobiledevice-utils
git clone -b feature/itunes-parity https://github.com/PeWieser/tunesync.git
cd tunesync
# Entsperren und ggf. einmal separat koppeln: idevicepair pair
python3 tools/device_probe.py
# iPhone 6s mit installiertem rustunes: optionaler Verbindungscheck
python3 tools/device_probe.py --atc-probe
```

Alternativ im gebauten Flatpak:

```bash
flatpak install --user ./TuneSync-x86_64.flatpak
flatpak run --command=tunesync-device-probe io.github.PeWieser.TuneSync --atc-probe
```

Je Gerät einzeln ausführen. `~/tunesync-geraetebericht-<Zeit>.json` vor dem Teilen auf persönliche Daten prüfen.
