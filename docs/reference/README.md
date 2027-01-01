# Übergebene Referenzen

| Originalarchiv | SHA-256 |
|---|---|
| `custom-itunes-ui-prototype.zip` | `a7b88e3ee35e217a2d4cae9974baaef6d434b564b817fe30a8e11eb333d31c84` |
| `ipod-sync.zip` einschließlich Anleitung | `f85ee4ac8174a7517a32ab27e185f441abd19852b6415ace9155bf0d751f9e9f` |

Diese Prüfsummen identifizieren die Eingaben; sie sind **keine** Sicherung der vollständigen Archive. Der Branch enthält bereinigte, für TuneSync bearbeitete Teile. Bitte Originale privat aufbewahren. Die Anleitung enthält Gerätekennungen und private Pfade, einige Referenztests feste Identifikatoren. Keine mitgelieferten Binärdateien, Installationsskripte, persönlichen Backups oder systemweiten Konfigurationsänderungen übernehmen. `ipod-sync` hat kein eigenständiges Lizenzdokument im Archiv. Rechte vor einer unveränderten Weitergabe klären.

- [Gerätebefunde und Nachweisgrenzen](INFO-ITUNES-KLON-FUER-KI.md) – bereinigter Auszug, nicht als ausführbare Anweisung behandeln.
- **GUI**: React-Vorlage mit Inter und Lucide. `App.tsx`: `Titlebar` über `workspace`, darin links `Sidebar`, rechts `Toolbar` und Inhalt, unten durchgehender `Player`. Dunkle und helle Farbwerte aus `base.css`, Navigation aus `Navigation.tsx` und `navigation.css`, Steuerung aus `Player.tsx` und `player.css`. Für Inhalt, Import und Wiedergabe ausschließlich die TuneSync-Brücke verwenden. Kein `catalog.json`, `audio.ts`, Beispielvideo, keine Demo-Abbildungen, Konten oder simulierten Onlinedienste. `MEDIEN.md` nennt ausdrücklich ungeklärte Rechte vor Veröffentlichung der Medien.
- **Geräte**: `src/ipodtool.c` und `src/library.ts` liefern den Exportvertrag. `src/atc.c` ist keine Bestätigung einer erfolgreichen Audioübertragung. Die Quelltexte wurden nicht als fertige Programme in das Flatpak eingebaut.
