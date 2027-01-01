# TuneSync mit React und Qt WebEngine testen

Die neue Oberfläche ist eine **separate Arbeitsversion**, noch kein Ersatz für alle Funktionen der 2.4-Oberfläche. `python3 -m tunesync.main` und der normale Flatpak-Build bleiben unverändert. Die WebShell stellt keine Internetseite bereit und benötigt keinen Entwicklungsserver.

## Quellbaum

Voraussetzungen: Linux, Python ab 3.10, die Qt-Systembibliotheken aus [TESTING.md](../TESTING.md), Node 22.12+ und pnpm 10. Vom Wurzelverzeichnis des Branches aus:

```bash
python3 -m venv .venv
. .venv/bin/activate
(cd web && pnpm install --no-frozen-lockfile && pnpm exec tsc --noEmit && pnpm build)
pip install -e '.[web]' pytest
python3 -m tunesync.ui.web_shell --db "$HOME/TuneSync-Test.db"
```

Zum ersten Test eine eigene leere Testdatenbank verwenden. Ohne `--db` öffnet TuneSync die vorhandene Mediathek und ergänzt Spalten. Vor dem Wechsel die App schließen und die Datenbank sichern. Für eine neue Version der Oberfläche den Web-Build vor der Paketinstallation wiederholen. Backend und Player laufen in Python. In einem normalen Browser gibt es weder ein Desktop-Backend noch Demo-Inhalte.

- `Strg+O` fügt Dateien hinzu, `Strg+F` sucht in der Ansicht, `Strg+N` erstellt eine Playlist. Über die Medienauswahl zu Podcasts wechseln und eine Feed-Adresse abonnieren.
- Leertaste pausiert bzw. setzt fort, `Strg+Links/Rechts` wechselt Titel. Im Cover Flow per Pfeiltasten, Schieberegler oder Klick durch die Alben blättern.
- Das Häkchen in der Tabelle wählt Titel für Playlists aus. Es ändert nicht die Geräteauswahl. Bestehende intelligente Listen werden anhand der Python-Regeln ausgewertet, hier aber nicht bearbeitet.
- Unter „Geräte“ vergleicht „Auswahl vergleichen“ nur die lokale Auswahl mit dem letzten Übertragungsprotokoll. Keine Datei wird dabei auf dem Gerät verändert. **Kein automatischer Sync in der WebShell.** Das alte Fenster hat eigene Sync-Einstellungen.
- Backup und Wiederherstellung verwenden `idevicebackup2`. Zum Wiederherstellen den Ordner **über** dem Geräte-Unterordner wählen. Nur abgeschlossene unverschlüsselte Backups mit passender Gerätekennung und `Manifest.db` werden akzeptiert. Sicherheitskopie empfohlen. Eine Wiederherstellung überschreibt Daten und Einstellungen. Nicht an einem produktiven Gerät erproben: Hardwareabnahme noch offen.

## Experimentelles Flatpak

Nach dem Web-Build zunächst prüfen:

```bash
python3 packaging/build_web_flatpak.py --check
python3 packaging/validate_flatpak.py
QT_QPA_PLATFORM=offscreen pytest tests -q
```

Mit `flatpak`, `flatpak-builder` und Flathub (siehe TESTING.md):

```bash
python3 packaging/build_web_flatpak.py --output TuneSync-Web.flatpak
```

Die Vorbereitung übernimmt die gebauten lokalen Assets, behält WebEngine in der PyQt-BaseApp und verwendet das vorhandene Buildskript mit einem abgeleiteten Manifest. Der eigentliche Flatpak-Build installiert keine Node-Pakete. Abhängigkeiten und Web-Build liegen davor. Der normale CI-Bundle-Job baut weiterhin die Widget-Version. **Beide Varianten nutzen dieselbe App-ID und dasselbe Datenverzeichnis.** Für Installationstests ein getrenntes Benutzerkonto verwenden. Die Runtime und das Verhalten in der Sandbox müssen noch praktisch verifiziert werden.
