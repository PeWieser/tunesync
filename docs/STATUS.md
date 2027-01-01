# TuneSync 3.0 – `feature/itunes-parity`

[Entwurfs-PR #10](https://github.com/PeWieser/tunesync/pull/10) · [Phasenplan](PLAN.md) · [Neue Oberfläche starten und testen](WEB.md) · [Eingaben](reference/README.md)

Jeden abgeschlossenen Schritt auf dem Branch sichern. Keine echten Backups, Geräteberichte oder Demo-Medien einchecken.

## Auf GitHub gesichert

| Stand | Inhalt |
|---|---|
| `bb8a7c9` | Lesende Probe, Flatpak-Kommando und rustunes 0.4.0 (x86_64). |
| `31d96f5` / `572d605` | SQLite-Migration, Favoriten, Hörposition, Gespielt-Status, Playlists, Alben, Episoden und Einstellungen. |
| `b4540ab` | Gerätevergleich mit lokalem Protokoll, Backup und Restore mit Zielprüfung und Bestätigung, ausschließlich mit gemockten Geräten getestet. |
| `a445cc3` / `abf82d0` / `a48053d` | Vite-Build, QWebChannel, Python-Player und optionale WebShell, native Dateidialoge und Hintergrundjobs. |
| `3d1f573` / `ed147a2` / `c606591` | Deutsche React-Arbeitsansicht mit Suche, Bewertungen, Playlists, Feed-Abos, Cover Flow, Geräteansicht und hellem/dunklem Modus. |
| `2146fbb` | Separater Bauweg für ein WebEngine-Testbundle; Standard-Build und alte Widget-Tests bleiben erhalten. |
| `a7f32e7` | Geräteprobe v2: iPod touch 1G ohne pauschale Prüfsummenannahme, iOS 15 ohne Zusage für nativen Musik-Sync. |
| `docs/reference` | Beide ZIPs erhalten, Prüfwerte und bereinigte Gerätebefunde gesichert. Keine Roharchive. |

**Verifiziert bis `a7f32e7`:** TypeScript, Vite, Python-Wheel, 65 Python-Tests, Validator des Basismanifests, Vorbereitung des Web-Flatpaks. Keine Hardwareabnahme. Der reguläre CI-Build verwendet noch die Widget-Oberfläche.

## Nächste Schritte

1. Deutsche React-Gestaltung aus dem Original übernehmen, ohne simulierte Inhalte. Python, Qt WebEngine, SQLite und Flatpak bleiben; kein Electron oder Tauri. Alte Oberfläche erst nach Abnahme ablösen.
2. Lesenden Export aus `ipod-sync` anbinden. Referenz: iPod touch 1G iOS 3.1.3 nutzt laut Anleitung iTunesCDB mit Hash58. Die von `tests/helpers.ts` erwarteten Backups fehlen im ZIP. Keine Schreibfreigabe daraus ableiten.
3. iPhone 6s iOS 15.8.8: ATC nur vorbereitet. Für das SE 3 ist ein zusätzlicher Metadatensatz dokumentiert, aber keine erfolgreiche Audioübertragung. [Gerätematrix](reference/INFO-ITUNES-KLON-FUER-KI.md).
4. Vollabgleich mit Live-Inventar, Eigentumsprüfung, Vorschau, Backup-Angebot und Bestätigung. Der bisherige Sync kann nicht protokollierte Dateien löschen: nicht automatisch aus der WebShell starten. Restore auf einem Testgerät prüfen.
5. WebEngine-Flatpak unter Linux, reproduzierbaren CI-Build und übrige Funktionen einschließlich Mini-Player, Metadaten, EQ und Podcast-Verwaltung abschließen. Weitere Phasen siehe PLAN.md. Apple-ID-Podcast-Abgleich zuletzt.

## Lesende Geräteprobe

Je Gerät einzeln, entsperrt und gekoppelt, mit `usbmuxd` und `libimobiledevice-utils`:

```bash
python3 tools/device_probe.py
python3 tools/device_probe.py --atc-probe
flatpak run --command=tunesync-device-probe io.github.PeWieser.TuneSync --atc-probe
```

`~/tunesync-geraetebericht-<Zeit>.json` vor dem Teilen auf persönliche Daten prüfen.
