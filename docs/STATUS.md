# TuneSync 3.0 – `feature/itunes-parity`

[Entwurfs-PR #10](https://github.com/PeWieser/tunesync/pull/10) · [Phasenplan](PLAN.md) · [Neue Oberfläche starten und testen](WEB.md)

Jeden abgeschlossenen Schritt auf dem Branch sichern. Der nicht gepushte lokale Entwurf `68ab0c3` ist nicht erforderlich. Keine echten Backups, Geräteberichte oder Demo-Medien einchecken.

## Auf GitHub gesichert

| Stand | Inhalt |
|---|---|
| `bb8a7c9` | Lesende Probe, Flatpak-Kommando und rustunes 0.4.0 (x86_64). |
| `31d96f5` / `572d605` | SQLite-Migration, Favoriten, Hörposition, Gespielt-Status, Playlists, Alben, Episoden und Einstellungen. |
| `b4540ab` | Gerätevergleich mit lokalem Protokoll, Backup und Restore mit Zielprüfung und Bestätigung, ausschließlich mit gemockten Geräten getestet. |
| `a445cc3` / `abf82d0` / `a48053d` | Vite-Build, QWebChannel, Python-Player und optionale WebShell, native Dateidialoge und Hintergrundjobs. |
| `3d1f573` / `ed147a2` / `c606591` | Deutsche React-Arbeitsansicht mit Suche, Bewertungen, Playlists, Feed-Abos, Cover Flow, Geräteansicht und hellem/dunklem Modus. Keine Beispieldaten. |
| `packaging/build_web_flatpak.py` | Separater Bauweg für ein WebEngine-Testbundle; Standard-Build und alte Widget-Tests bleiben erhalten. |

**Verifiziert bis `c606591`:** TypeScript, Vite, gebaute HTML-/JS-/CSS-Dateien im Python-Wheel, 63 Python-Tests, Validator des Basismanifests ohne Warnungen. Kein Nachweis für gerendertes WebEngine-Fenster, Ton, USB oder ein funktionierendes WebEngine-Flatpak.

## Nächste Schritte und Entscheidungen

1. `custom-itunes-ui-prototype.zip` erneut bereitstellen. Die Arbeitsansicht ist kein originalgetreuer Import. Deutsche React-Gestaltung übernehmen, ohne simulierte Titel, Käufe, Konten, Radio, Cloud oder Geräte. Python, Qt WebEngine, SQLite und Flatpak bleiben; kein Electron oder Tauri.
2. Start unter Linux und Flatpak-Sandbox prüfen, Web-Build reproduzierbar in CI aufnehmen, verbleibende Funktionen (u. a. Metadaten, intelligente Listen bearbeiten, Mini-Player, Warteschlange, EQ, Podcast-Verwaltung) migrieren. Alte Oberfläche erst nach Abnahme ablösen.
3. Die pauschale hash72-Annahme für den iPod touch 1G (iOS 3.1.3) ist zurückgezogen. `INFO-ITUNES-KLON-FUER-KI.md` erneut anfordern, Gerätebefunde mit dem angekündigten `ipod-sync`-Quellcode und seinen Tests abgleichen. Bis dahin keine Schreibfreigabe.
4. iPhone 6s (iOS 15.8.8): rustunes 0.4.0 gibt diese Version nicht frei. ATC-Quellcode noch nicht erhalten oder geprüft. Keine native Unterstützung behaupten.
5. Vollabgleich und Backup-Restore bewusst abweichend von Add-only. Der alte Sync kann nicht protokollierte Dateien löschen: nicht automatisch aus der WebShell starten. Vor tatsächlichem Abgleich Live-Inventar, eindeutige Eigentumsprüfung, Vorschau, Backup-Angebot und explizite Bestätigung umsetzen. Restore auf einem Testgerät prüfen.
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

`~/tunesync-geraetebericht-<Zeit>.json` vor dem Teilen auf persönliche Daten prüfen.
