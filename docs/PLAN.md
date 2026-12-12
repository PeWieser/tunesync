# TuneSync 3.0 – Plan: so nah wie möglich an iTunes, als Flatpak für Linux

Stand: freigegeben vom Projektinhaber, Entscheidungen E1–E7 eingearbeitet.
Fortschritt und nächste Schritte stehen in [STATUS.md](STATUS.md).

## 1. Ausgangslage (Analyse von TuneSync 2.4.0)

**Technik:** Python 3 + PyQt6, SQLite, mutagen, feedparser; rund 19.000 Zeilen, 37 Tests.
Flatpak auf `org.kde.Platform//6.11` mit PyQt-BaseApp und eingebautem libimobiledevice-Stack.
CI baut Bundles (x86_64/aarch64) und ein eigenes Flatpak-Repository auf GitHub Pages.

**Vorhanden:** Mediathek (Musik, Filme, Hörbücher, Podcasts), Spaltenbrowser, Albenraster,
einfache intelligente Wiedergabelisten, „Als Nächstes“, Mini-Player, Equalizer-Dialog,
Metadatensuche (TMDB, MusicBrainz, Apple-Suche u. a.), Tag-Schreiben, CD-Import,
Podcasts (Abos, Downloads, Stationen, OPML), Geräteansicht mit Tabs, Backup/Restore über
`idevicebackup2`, Foto-Import.

**Befunde:**

| Bereich | Befund |
|---|---|
| UI | Generisch-modern statt iTunes: blaue Akzente, große Zeilen, Symbolknöpfe ohne Text. `main_window.py` ist ein Block von 3.000 Zeilen; Listen nutzen `QTableWidget` (langsam bei großen Mediatheken). |
| iPhone/iPad | Sync kopiert nur in App-Dokumentordner (VLC u. a.), nicht in die Musik-App. |
| Klassische iPods | Im Flatpak fehlt libgpod. Der Ersatzweg kopiert nach `/Music`, das die Apple-Firmware nicht anzeigt. Modellerkennung, Löschen, Playlists und Cover fehlen. |
| iPod touch 1G | Wird als `ios_legacy` erkannt und für Sync und Backup gesperrt. |
| Attrappen | „Nach Update suchen“ meldet immer „aktuell“. Backup-Verschlüsselung deaktiviert. |
| Wiedergabe | EQ/Tempo nur per Neustart von mpv/ffplay, Überblenden nur Lautstärkekurve; kein Gapless, kein Sound Check, kein Videofenster, kein MPRIS. Im Flatpak fehlt die `ffmpeg`-Kommandozeile (Konvertieren läuft dort ins Leere). |
| Datenbank | Neue Verbindung pro Aufruf; viele iTunes-Felder fehlen (Komponist, Gruppierung, CD-Nr., Sortierfelder, Compilation, BPM, Skip-Zähler, Start/Stopp, Lautstärke, EQ pro Titel). Keine Playlist-Ordner, keine verschachtelten Regeln. |
| Sonstiges | Versionsangaben uneinheitlich (README 2.2.0, pyproject 2.4.0). |

## 2. Gerätematrix

| Gerätefamilie | iTunes-Mechanismus | Weg in TuneSync | Priorität |
|---|---|---|---|
| **iPod touch 1G, iPhone 2G/3G/3GS, iPod touch 2G/3G mit iPhone OS 1–3** | iTunesCDB + SQLite-Datenbanken über AFC, Prüfsumme hash58 (OS 2) bzw. hash72 (OS 3) | libgpod über AFC | **hoch** (Testgerät: iPod touch 1G, iOS 3.1.3) |
| iPod 1G–5.5G, mini, photo, nano 1G/2G, shuffle 1G/2G | iTunesDB/iTunesSD ohne Prüfsumme | libgpod | mittel |
| iPod classic 6G/7G, nano 3G/4G | iTunesDB + hash58 | libgpod | mittel |
| iPod nano 5G | hash72 (braucht einmal von iTunes signierte DB) | libgpod | mittel |
| iPod shuffle 3G/4G | iTunesSD (neu) + VoiceOver | libgpod + freie Sprachausgabe | mittel |
| iPod nano 6G/7G, Geräte mit iOS 4 | hashAB | libgpod, nur mit vom Nutzer bereitgestellter Hash-Bibliothek (E2) | niedrig |
| **iPhone/iPad/iPod touch ab iOS 26** | Apple-Syncprotokoll (ATC) mit Grappa-Signatur | **rustunes** (nativer Musik-Sync) | hoch |
| **iPhone/iPad/iPod touch mit iOS 5–25** | wie oben | rustunes **mit Erweiterung** für ältere Datenbankversionen; bis dahin App-Dateifreigabe | hoch (Testgerät: iPhone 6s, iOS 15.8.8) |
| Apple TV 1G, Motorola-iTunes-Handys | eigene Protokolle | ausgeschlossen | – |

### 2.1 rustunes (Entscheidung E1)

[`fbiba/rustunes`](https://github.com/fbiba/rustunes) (MIT, Rust) ist eine unabhängige
Nachimplementierung von Apples Syncprotokoll einschließlich der Grappa-Signatur. Es schreibt
Titel mit Tags, Sortiernamen, Gapless-Daten und Cover in die native Musik-App, über USB oder WLAN,
prüft jede Änderung durch Rücklesen und ist unterbrechungssicher (Journal).

Grenzen, die den Plan bestimmen:

- **Getestet und zugelassen erst ab iOS 26.** rustunes verweigert Musikdatenbanken mit einer
  Schemaversion unter 2350000. Das iPhone 6s endet bei iOS 15. Für iOS 15 ist eine Erweiterung
  nötig (Leser für das ältere Datenbankschema, Prüfung, ob Handshake und Operationen gleich sind).
  Die rustunes-Dokumentation enthält bereits Analysen von iOS 15.8.8; die Erweiterung wird
  mit dem iPhone 6s des Projektinhabers entwickelt und möglichst upstream eingebracht.
- **Nur Musik:** keine Playlists, Videos, Podcasts oder Hörbücher. Diese laufen weiter über die
  App-Dateifreigabe, bis rustunes (oder eine Erweiterung) sie kann.
- Das Telefon muss einmal synchronisiert oder mit `rustunes init` vorbereitet sein.
- Apples eigene Software kann von rustunes gesendete Titel beim nächsten Sync entfernen.
- **Rechtliches/Flathub:** Die Grappa-Signatur ist per Reverse Engineering entstanden. Ob Flathub
  das akzeptiert, ist offen. Fallback: das eigene Flatpak-Repository.

Einbindung: als separates Programm mit `--message-format json` (Fortschritt und Ergebnisse als
JSON-Zeilen). TuneSync stellt die Sync-Auswahl als Staging-Ordner bereit und ruft `rustunes sync`
mit eigenem `--state-dir` auf. Im Flatpak zunächst als geprüftes Release-Binary (x86_64), vor
einer Flathub-Einreichung als Build aus dem Quellcode (Rust-SDK-Erweiterung, vendorte Crates).

### 2.2 iPod touch 1G mit iOS 3.1.3 (Entscheidung E7, hohe Priorität)

- libgpod schreibt iTunesCDB und die SQLite-Datenbanken (`iTunes Library.itlp`) über AFC.
- iPhone OS 3 verlangt hash72. Dafür muss auf dem Gerät eine **einmal von iTunes geschriebene**
  Datenbank liegen; libgpod liest daraus die gerätespezifischen Werte (HashInfo). Die Geräteprobe
  prüft genau das.
- Moderne libimobiledevice/OpenSSL-Kombinationen haben Probleme mit dem alten TLS von iOS 3.
  Die Probe zeigt, ob Kopplung und Lockdown funktionieren; sonst wird libimobiledevice im
  Flatpak mit passender TLS-Konfiguration gebaut.
- Backups laufen bei iOS < 4 über `idevicebackup` (altes mobilebackup-Protokoll).
- Fallback, falls keine iTunes-signierte Datenbank existiert: einmaliger Sync mit einer alten
  iTunes-Version (z. B. in einer Windows-VM); wird nur bei Bedarf weiterverfolgt.

## 3. Bewusst ausgeschlossen (an Apple gebunden)

iTunes Store, Apple Music, „Für dich“, „Entdecken“, Apple-Radio, iCloud-Musikmediathek,
iTunes Match, Genius, Privatfreigabe, Computer autorisieren, DRM-geschützte Käufe abspielen,
iPod-Firmware wiederherstellen (stattdessen „Formatieren und neu einrichten“), Apple-Markenzeichen
und Original-Icons (die Optik wird nachempfunden, nicht kopiert).

**Apple-ID-Podcast-Sync:** gewünscht, niedrige Priorität. Erster Schritt ohne Apple-ID:
Abos und Gespielt-Status aus einem lokalen iPhone-Backup übernehmen (Datenbank der Podcasts-App,
zu verifizieren). Echter Apple-ID-Abgleich ist ein Rechercheauftrag ganz am Ende.

## 4. Zielbild UI/UX: iTunes 12 (Entscheidung E3)

- Menüleiste: Ablage, Bearbeiten, Titel, Darstellung, Steuerung, Gerät, Hilfe.
- Kompaktes Display oben: Wiedergabetasten und Lautstärke links; Cover, Titel/Interpret/Album,
  Fortschritt, Zufall/Wiederholen in der Mitte; „Als Nächstes“, AirPlay und Suche rechts.
- Medienauswahl (Musik, Filme, TV-Sendungen, Podcasts, Hörbücher, Töne, Internetradio),
  Tabs „Mediathek“ und „Geräte“.
- Anpassbare Seitenleiste (Mediathek, Geräte mit Auswerfen und Fortschritt, Playlists mit Ordnern).
- Ansichten: Titelliste (Spalten frei wählbar, „Darstellungsoptionen“ Strg+J), aufklappbares
  Albenraster mit Coverfarben, Interpreten/Genres/Komponisten, Spaltenbrowser, **Cover Flow**.
- Infofenster (Details, Cover, Liedtext, Optionen, Sortierung, Datei; auch für mehrere Titel).
- Einstellungen mit iTunes-Reitern (Allgemein, Wiedergabe, Freigabe, Einschränkungen, Geräte, Erweitert).
- Mini-Player, Vollbild-Player, Visualizer, iTunes-Tastenkürzel und Kontextmenüs, Deutsch/Englisch.
- **Heller und dunkler Modus.**
- Abnahme: Bildvergleich Seite an Seite mit Referenz-Screenshots von iTunes 12; Design-Werte
  (Abstände, Schriftgrößen, Zeilenhöhen, Farben) zentral als Tokens.

## 5. Technische Entscheidungen

1. PyQt6 bleibt; modularer Neuaufbau mit Model/View (QAbstractTableModel + Proxy).
2. Wiedergabe über **libmpv** (E4): Gapless, Sound Check/ReplayGain, Live-EQ über lavfi-Kommandos,
   Video im Fenster mit Kapiteln/Untertiteln/Tonspuren, Überblenden über zwei Instanzen.
3. Datenbank v3 mit Migrationsrahmen, einer Verbindung pro Thread, FTS5-Suche, allen iTunes-Feldern,
   Playlist-Ordnern und verschachtelten Smart-Playlist-Regeln.
4. Geräteschicht mit Backends:
   - `LegacyIOSBackend` und `IPodBackend`: libgpod über ein eigenes C-Hilfsprogramm
     (`tunesync-gpod-helper`, JSON über stdin/stdout, eigener Prozess als Absturzschutz).
   - `NativeIOSBackend`: rustunes.
   - `AppSharingBackend`: Dateifreigabe in Apps (house_arrest/AFC).
   - `IOSServices`: Backup (inkl. Verschlüsselung, iOS 3 über `idevicebackup`), Wiederherstellen,
     Update/Restore über `idevicerestore`, Fotos, Info.
5. Linux: UDisks2 für Einbinden/Auswerfen von iPods, Hotplug-Ereignisse statt Abfragen, MPRIS,
   Benachrichtigungen.
6. Flatpak: neue Module rustunes, libgpod (+ Patches für aktuelle libplist/libimobiledevice),
   libmpv, ffmpeg-Kommandozeile, `idevicerestore`/libirecovery, freie Sprachausgabe;
   Berechtigung `org.freedesktop.UDisks2`; Host-Voraussetzungen (usbmuxd, udev-Regeln) dokumentiert.

## 6. Phasen

Zwei Spuren laufen parallel, weil Gerätearbeit auf Hardwaretests des Projektinhabers wartet:
**Spur G (Geräte)** und **Spur A (App)**.

| Phase | Spur | Inhalt | Abgenommen, wenn … |
|---|---|---|---|
| 0 – Analyse & Geräteprobe | G | Lesende Geräteprobe (`tunesync-device-probe`), rustunes im Flatpak, libgpod-Build im Flatpak, Probeberichte beider Testgeräte | Probeberichte von iPod touch 1G und iPhone 6s liegen vor; Gerätematrix bestätigt |
| 1 – Fundament | A | Code aufteilen, DB v3 mit Migration, Model/View, Geräte-Backend-Schnittstelle, Design-Tokens | Bestandsdaten verlustfrei migriert, alle Tests grün |
| 2 – iPod touch 1G & alte iOS-Geräte | G | libgpod-Hilfsprogramm, Sync von Musik/Playlists/Cover/Podcasts/Videos, Rückübernahme von Wiedergaben/Wertungen, Backup über `idevicebackup` | Titel erscheinen in der iPod-App des iPod touch 1G |
| 3 – Nativer iPhone-Sync | G | rustunes-Anbindung (iOS 26+), Erweiterung für iOS 15 mit dem iPhone 6s, Fallback App-Dateifreigabe | Musik erscheint in der Musik-App des iPhone 6s |
| 4 – iTunes-12-Oberfläche | A | Fenster, Display, Seitenleiste, alle Ansichten inkl. Cover Flow, Menüs, Kürzel, Infofenster, Einstellungen, hell/dunkel | Bildvergleich mit iTunes 12 in allen Hauptansichten |
| 5 – Wiedergabe | A | libmpv, Video, EQ-Voreinstellungen + EQ pro Titel, Sound Check, Gapless, Überblenden, Visualizer, Mini-/Vollbild-Player, MPRIS | Live-EQ ohne Aussetzer, Alben ohne Lücken |
| 6 – Mediathek | A | Mediathek-Ordner, automatisch sortieren, zusammenführen, überwachter Ordner, Konvertieren, CD-Import (MusicBrainz), CD brennen, Duplikate, iTunes-Mediathek importieren/exportieren, Internetradio | Echte iTunes-Mediathek vollständig importiert |
| 7 – Klassische iPods | G | Alle iPod-Modelle aus der Matrix, manuelle Verwaltung, Notizen/Kontakte/Kalender, Festplattenmodus, Formatieren, VoiceOver (shuffle) | Testgeräte zeigen Inhalte in der Apple-Firmware |
| 8 – iOS-Gerätedienste | G | Backups vollständig (Verschlüsselung, Verwaltung, automatisch), Update/Restore, Recovery/DFU, Dateifreigabe, „Auf meinem Gerät“, Kapazitätsvorschau, Info-Tab (falls machbar) | Backup/Restore/Update auf echter Hardware geprüft |
| 9 – Podcasts & Hörbücher | A | iTunes-Stil, Abo-Import aus iPhone-Backup, Kindersicherung, Barrierefreiheit | Abnahme durch den Projektinhaber |
| 10 – Netzwerk (niedrigste Priorität, E5) | A | AirPlay-Ausgabe, Freigabe der Mediathek (DAAP), Durchsuchen freigegebener Mediatheken, Remote-App | Wiedergabe auf AirPlay-Lautsprecher, Freigabe sichtbar |
| 11 – Release | A+G | Apple-ID-Podcast-Recherche, Doku, Store-Screenshots, Version 3.0.0, Flathub-Einreichung | CI, Flathub-Prüfung, Abnahme |

## 7. Teststrategie

- Automatische Tests für Datenbank, Migration, Sync-Planung und die Geräteprobe (ohne Hardware).
- iTunesDB/iTunesCDB gegen Referenzdateien; rustunes-Aufrufe gegen aufgezeichnete JSON-Ausgaben.
- UI-Tests ohne Display gegen Referenz-Screenshots.
- Hardware-Handtests durch den Projektinhaber nach fester Matrix (iPod touch 1G, iPhone 6s).

## 8. Arbeitsweise

- Alle Änderungen im Branch `feature/itunes-parity`, ein Commit je abgeschlossenem Schritt;
  ein Entwurfs-Pull-Request löst CI-Tests und Bundle-Builds aus.
- [STATUS.md](STATUS.md) ist die Übergabedatei: aktueller Stand, offene Punkte, nächster Schritt.

## 9. Risiken

- Keine Hardware in der Entwicklungsumgebung; Gerätefunktionen gelten erst nach Tests des
  Projektinhabers als geprüft.
- rustunes für iOS 15 ist Reverse-Engineering-Arbeit mit offenem Ausgang.
- hash72 beim iPod touch 1G hängt an einer vorhandenen iTunes-signierten Datenbank.
- libgpod wird seit 2013 nicht gepflegt (Patches, eigener Prozess, Referenzdateien).
- Flathub kann rustunes oder `--device=all` ablehnen; eigenes Repository bleibt.
- Der Gesamtumfang umfasst viele Wochen Arbeit.

## 10. Entscheidungen (beantwortet)

| Nr. | Entscheidung |
|---|---|
| E1 | Nativer iOS-Sync über rustunes einbauen (ab iOS 26 direkt, iOS 15 per Erweiterung). |
| E2 | hashAB-Geräte: optional mit vom Nutzer bereitgestellter Bibliothek, sonst nur lesen. |
| E3 | Vorbild iTunes 12 mit hellem und dunklem Modus; Cover Flow zusätzlich. |
| E4 | Wiedergabe über libmpv. |
| E5 | Netzwerkfunktionen ja, mit niedrigster Priorität. |
| E6 | Testgeräte: iPod touch 1G (iOS 3.1.3), iPhone 6s (iOS 15.8.8). |
| E7 | Alte iOS-Geräte mit hoher Priorität, besonders der iPod touch 1G. |
| – | Apple-ID-Podcast-Sync gewünscht, niedrige Priorität. |
