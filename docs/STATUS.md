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
| `e312049` | Prüfwerte der ZIPs und bereinigte Gerätebefunde gesichert. Keine Roharchive. |
| `f2e0499` | Probe v3: `iPod1,1` mit iOS 3.1.3, **iTunesCDB mit Hash58** laut Anleitung. Referenz und tatsächliche AFC-Daten strikt getrennt. Keine Schreibfreigabe. |
| `ce4be8b` / `5312ee7` | Layout der React-Vorlage: lokale Inter-Schrift mit Lizenz, Menüleiste, Medienwahl links, Navigation vor/zurück, sortierbare Spalten, Player unten mit Warteschlange und Songtext. Keine Beispielmedien. |
| `1c935f7` | Separate Leseansicht für lokale `ipodtool export`-Dateien. Kein Zugriff auf ein Live-Gerät oder das Sync-Protokoll durch den Exportleser. |

**Lokal verifiziert bis `1c935f7`:** TypeScript, Vite, Python-Wheel mit vier bytegleich geprüften Web-Ressourcen inkl. Inter und Lizenz, 67 Python-Tests, 3 Node-Tests, Validator des Basismanifests und Vorbereitung des Web-Flatpaks. Bestehende Warnungen zu `locale.getdefaultlocale` und zum Lizenzfeld in `pyproject.toml`. Keine Abnahme von Hardware, WebEngine-Fenster, Audio oder Flatpak-Laufzeit. Der reguläre CI-Build verwendet noch die Widget-Oberfläche.

## WebShell bedienen

- „Ablage“ → Dateien oder Ordner hinzufügen, Playlist erstellen oder Podcast abonnieren. Die App liest die Mediathek aus SQLite. Eine leere Mediathek zeigt keine Beispieltitel.
- Medienart links wählen, mit den Pfeilen zwischen Ansichten wechseln. „Bearbeiten“ → alle Titel auswählen bezieht sich auf die sichtbare Liste, **nicht** auf die Geräteauswahl.
- Spaltenkopf anklicken: aufsteigend, absteigend, ursprüngliche Reihenfolge. Die Wiedergabe startet in der angezeigten Reihenfolge. In der Warteschlange unten rechts lässt sich ein anderer Titel anspielen. Das Mikrofon zeigt vorhandenen Songtext an.
- „Geräte“ → „iPod-Export öffnen …“: bereits vorhandene JSON-Datei aus `ipodtool export` (max. 32 MiB) auswählen, nicht den Diagnosebericht oder ein Backup. Titel nach Playlist filtern und nach Titel, Interpret oder Album suchen. „Export schließen“ verwirft die Ansicht. Kein Import in SQLite. Die Datei kann persönliche Kennungen und Pfade enthalten und bleibt privat.
- Der Leser prüft Bestandsgrößen, eindeutige 64-Bit-Kennungen als Dezimaltext und alle Playlist-Verweise. Die im Export erfasste Dateiverfügbarkeit ist **kein** Beleg für den heutigen Bestand. Tests mit künstlichen Grenzfällen: `(cd web && node --experimental-strip-types --test tests/ipodExport.test.mjs)`.

## Nächste Schritte

1. Lokalen Export mit einer echten, privat aufbewahrten Referenz vergleichen. Separaten lesenden Live-Zugriff über AFC/libgpod im Flatpak vorbereiten. Die von `tests/helpers.ts` erwarteten Backups fehlen im ZIP. Kein Upload persönlicher Backups.
2. iPhone 6s iOS 15.8.8: ATC nur vorbereitet. Für das SE 3 ist ein zusätzlicher Metadatensatz dokumentiert, aber keine erfolgreiche Audioübertragung. [Gerätematrix](reference/INFO-ITUNES-KLON-FUER-KI.md).
3. Vollabgleich mit Live-Inventar, Eigentumsprüfung, Vorschau, Backup-Angebot und Bestätigung. Der bisherige Sync kann nicht protokollierte Dateien löschen: nicht automatisch aus der WebShell starten. Restore auf einem Testgerät prüfen.
4. WebEngine-Flatpak unter Linux, reproduzierbaren CI-Build und übrige Funktionen einschließlich Mini-Player, Metadaten, EQ und Podcast-Verwaltung abschließen. Weitere Phasen siehe PLAN.md. Apple-ID-Podcast-Abgleich zuletzt.

## Lesende Geräteprobe

Je Gerät einzeln, entsperrt und gekoppelt, mit `usbmuxd` und `libimobiledevice-utils`:

```bash
python3 tools/device_probe.py
python3 tools/device_probe.py --atc-probe
flatpak run --command=tunesync-device-probe io.github.PeWieser.TuneSync --atc-probe
```

`~/tunesync-geraetebericht-<Zeit>.json` vor dem Teilen auf persönliche Daten prüfen. Keine ungeprüften Berichte an öffentliche PR-Kommentare anhängen.
