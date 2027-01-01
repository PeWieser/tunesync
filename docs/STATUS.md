# TuneSync 3.0 – `feature/itunes-parity`

[Entwurfs-PR #10](https://github.com/PeWieser/tunesync/pull/10) · [Phasenplan](PLAN.md). Jeden abgeschlossenen Schritt auf diesem Branch sichern. Ein frischer Klon reicht für den hier dokumentierten Stand; der frühere lokale Entwurf `68ab0c3` ist nicht Teil der Historie.

## Bereits auf GitHub

- `bb8a7c9`: lesende Probe, Flatpak-Kommando, rustunes 0.4.0 (nur x86_64).
- `31d96f5`: `MediaDatabase` erweitert vorhandene SQLite-Datenbanken verlustfrei um Favoriten, Hörposition, Gespielt-Status und Playlist-Metadaten. Drei Tests bestanden.
- `572d605`: Qt-freie Brücke für Medien, Alben, Episoden, Playlists, Bewertungen und Einstellungen. Drei Tests bestanden.
- `b4540ab`: Erkennung, Vergleich der lokalen Auswahl mit dem letzten Übertragungsprotokoll, Backup und geprüfte Zielauswahl vor Restore. Vier Tests mit gemockten Geräten bestanden. Kein Hardwaretest.
- `web/`: Vite-Konfiguration, Typen, QWebChannel-Client und Python-Paketdaten. Noch kein fertiger Ersatz für die bisherige Oberfläche.

## Entscheidungen und offene Arbeit

1. React über Qt WebEngine, kein Electron/Tauri. Python, SQLite und Flatpak bleiben. Deutsche Oberfläche aus `custom-itunes-ui-prototype.zip` übernehmen, sobald das Original wieder vorliegt. Keine Demo-Medien, Konten, Käufe, Radio-, Cloud- oder Geräte-Simulationen. Bisherige GUI und Tests erst nach Abnahme ablösen.
2. Nächste Schritte: WebShell, Import, Wiedergabe, Podcasts, Ansichten inkl. Cover Flow, Geräteansicht, Web-Build und Offline-Flatpak. Start, CI und Bundle prüfen.
3. iPod touch 1G (iOS 3.1.3): Die frühere pauschale hash72-Annahme ist zurückgezogen. Original `INFO-ITUNES-KLON-FUER-KI.md` erneut anfordern, Gerätebefunde mit dem angekündigten `ipod-sync`-Quellcode und seinen Tests abgleichen. Bis dahin keine Schreibfreigabe.
4. iPhone 6s (iOS 15.8.8): rustunes 0.4.0 gibt diese Version nicht frei. ATC-Quellcode noch nicht erhalten oder geprüft. Keine native Unterstützung behaupten.
5. Vollabgleich und Backup-Restore bewusst abweichend von Add-only. Ziel und Änderungen anzeigen, Backup anbieten und Löschung bzw. Restore separat bestätigen lassen. Der alte Sync kann auch nicht protokollierte Dateien löschen: nicht automatisch aus der WebShell starten. Die Vorschau ist kein Live-Inventar.
6. Weitere Phasen und Release siehe PLAN.md. Apple-ID-Podcast-Abgleich zuletzt.

## Lesende Geräteprobe

Je Gerät einzeln, entsperrt und gekoppelt, mit `usbmuxd` und `libimobiledevice-utils`:

```bash
python3 tools/device_probe.py
# iPhone 6s mit rustunes: optionaler Verbindungscheck
python3 tools/device_probe.py --atc-probe
# alternativ im gebauten Flatpak
flatpak run --command=tunesync-device-probe io.github.PeWieser.TuneSync --atc-probe
```

`~/tunesync-geraetebericht-<Zeit>.json` vor dem Teilen auf persönliche Daten prüfen. Keine echten Backups einchecken.
