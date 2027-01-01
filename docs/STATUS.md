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
| `2146fbb` | Separater Bauweg für ein WebEngine-Testbundle; Standard-Build und alte Widget-Tests bleiben erhalten. |
| `a7f32e7` | Geräteprobe v2: iPod touch 1G ohne pauschale Prüfsummenannahme, iOS 15 ohne Zusage für nativen Musik-Sync. |

**Verifiziert bis `a7f32e7`:** TypeScript, Vite, gebaute HTML-/JS-/CSS-Dateien im Python-Wheel, 65 Python-Tests (3 bestehende `locale.getdefaultlocale`-Warnungen), Validator des Basismanifests ohne Warnungen, `packaging/build_web_flatpak.py --check` und Shell-Syntax der Build-Befehle. Kein Nachweis für gerendertes WebEngine-Fenster, Ton, USB oder ein funktionierendes WebEngine-Flatpak. `flatpak` und `flatpak-builder` waren lokal nicht installiert. Der reguläre CI-Build verwendet noch die bisherige Oberfläche.

## Nächste Schritte und Entscheidungen

1. `custom-itunes-ui-prototype.zip` erneut bereitstellen. Die Arbeitsansicht ist kein originalgetreuer Import. Deutsche React-Gestaltung übernehmen, ohne simulierte Titel, Käufe, Konten, Radio, Cloud oder Geräte. Python, Qt WebEngine, SQLite und Flatpak bleiben; kein Electron oder Tauri.
2. Start unter Linux und Flatpak-Sandbox prüfen, Web-Build reproduzierbar in CI aufnehmen, verbleibende Funktionen (u. a. Metadaten, intelligente Listen bearbeiten, Mini-Player, Warteschlange, EQ, Podcast-Verwaltung) migrieren. Alte Oberfläche erst nach Abnahme ablösen.
3. `INFO-ITUNES-KLON-FUER-KI.md` erneut anfordern, Gerätebefunde für den iPod touch 1G mit dem angekündigten `ipod-sync`-Quellcode und seinen Tests abgleichen. Bis dahin keine Schreibfreigabe.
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
