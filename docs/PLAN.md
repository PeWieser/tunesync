# TuneSync 3.0 – Plan: so nah wie möglich an iTunes, als Flatpak für Linux

Stand: Entscheidungen E1–E9 eingearbeitet. Die Phasen beschreiben Ziele, nicht bereits verfügbare Funktionen.
Fortschritt und nächste Schritte stehen in [STATUS.md](STATUS.md), die Web-Testversion in [WEB.md](WEB.md).

## 1. Ausgangslage (Analyse von TuneSync 2.4.0)

**Technik:** Python 3 + PyQt6, SQLite, mutagen, feedparser; rund 19.000 Zeilen, 37 Tests.
Flatpak auf `org.kde.Platform//6.11` mit PyQt-BaseApp und eingebautem libimobiledevice-Stack.
CI baut Bundles (x86_64; aarch64 zurückgestellt) und ein eigenes Flatpak-Repository auf GitHub Pages.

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
| Geräteabgleich | Der bestehende App-Dateiabgleich entfernt auch Dateien, die nicht im Übertragungsprotokoll stehen. Aus der neuen Oberfläche nicht ungeprüft aufrufen. |

## 2. Gerätematrix

| Gerätefamilie | iTunes-Mechanismus | Weg in TuneSync | Priorität |
|---|---|---|---|
| **iPod touch 1G (iPod1,1, iOS 3.1.3)** | **iTunesCDB mit Hash58**, zusätzlich `iTunes Library.itlp` laut [Originalbefund](reference/INFO-ITUNES-KLON-FUER-KI.md) | Nur lesen, keine Schreibfreigabe | **hoch** |
| iPhone 2G/3G/3GS, iPod touch 2G/3G mit iPhone OS 1–3 | Datenbankformat je Generation prüfen | libgpod über AFC prüfen | hoch |
| iPod 1G–5.5G, mini, photo, nano 1G/2G, shuffle 1G/2G | iTunesDB/iTunesSD ohne Prüfsumme | libgpod | mittel |
| iPod classic 6G/7G, nano 3G/4G | iTunesDB + hash58 | libgpod | mittel |
| iPod nano 5G | hash72 (braucht einmal von iTunes signierte DB) | libgpod | mittel |
| iPod shuffle 3G/4G | iTunesSD (neu) + VoiceOver | libgpod + freie Sprachausgabe | mittel |
| iPod nano 6G/7G, Geräte mit iOS 4 | hashAB | libgpod, nur mit vom Nutzer bereitgestellter Hash-Bibliothek (E2) | niedrig |
| **iPhone/iPad/iPod touch ab iOS 26** | Apple-Syncprotokoll (ATC) mit Grappa-Signatur | **rustunes** als Kandidat für Musik; Hardwareabnahme offen | hoch |
| **iPhone/iPad/iPod touch mit iOS 5–25** | Unterstützung versionsabhängig | App-Dateifreigabe; nativen Weg für iOS 15 separat prüfen | hoch (Testgerät: iPhone 6s, iOS 15.8.8) |
| Apple TV 1G, Motorola-iTunes-Handys | eigene Protokolle | ausgeschlossen | – |

### 2.1 rustunes (Entscheidung E1)

[`fbiba/rustunes`](https://github.com/fbiba/rustunes) (MIT, Rust) ist eine unabhängige
Nachimplementierung von Apples Syncprotokoll einschließlich der Grappa-Signatur. Das Projekt
beschreibt Titel mit Tags, Sortiernamen, Gapless-Daten und Cover, USB oder WLAN,
Rücklesen und ein Journal. Das ist kein Nachweis für die Testgeräte von TuneSync.

Grenzen, die den Plan bestimmen:

- **Version 0.4.0 ist erst ab iOS 26 freigegeben.** Sie verweigert Musikdatenbanken mit einer
  Schemaversion unter 2350000. Das iPhone 6s mit iOS 15.8.8 (Schema 1950040 laut Anleitung)
  fällt nicht darunter. Der separate ATC-Pfad in `ipod-sync` ist für dieses Gerät nur vorbereitet.
  Beim SE 3 dokumentiert Abschnitt 22 einen Metadateneintrag, aber keine Audioübertragung.
  Abnahme erst nach Rücklesen und Wiedergabe in der Musik-App.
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

- Anleitung §2 und README nennen `iTunes_Control/iTunes/iTunesCDB` mit **Hash58** auf `iPod1,1`.
  Der Eintrag hash72 für den nano 5G gilt nicht für dieses Referenzgerät.
- `src/ipodtool.c` liest mit `itdb_parse`; die Integrationstests prüfen den Export und die
  Playlist-Zuordnung, nicht das Prüfsummenverfahren. Die benötigten Backups fehlen im Archiv.
  Die Probe v3 gibt `referenz_datenbank` und `referenz_pruefsumme` nur für dieses Modell mit
  dieser Version aus. Tatsächliche Messwerte stehen separat in `afc.datenbank_kopf`.
- Kopplung, Lockdown und normales AFC auf dem Testgerät prüfen. Kein AFC2 voraussetzen.
  Geräteinventar getrennt von der lokalen Mediathek halten. Keine Schreibfreigabe aus der Referenz.
- Für Backups vor iOS 4 kommt das alte mobilebackup-Protokoll infrage. `idevicebackup2` bleibt gesperrt.

### 2.3 Vollständiger Abgleich und Wiederherstellung (E9)

Der gewünschte Vollabgleich weicht ausdrücklich vom Add-only-Modus der Anleitung ab.
Die lokale Vorauswahl ist keine Löschfreigabe. Vor dem Schreiben Zielgerät und Ziel-App prüfen,
aktuellen Bestand mit der Auswahl und dem letzten erfolgreichen Abgleich vergleichen und sämtliche
Änderungen zeigen. Unbekannte oder zwischenzeitlich geänderte Dateien, fehlende lokale Quellen und
unvollständige Scans dürfen keine automatischen Löschungen auslösen. Sicherheitskopie anbieten,
Entfernen separat bestätigen lassen und bei einer geänderten Auswahl erneut prüfen. Erst nach
vollständiger Übertragung und Prüfung das Protokoll fortschreiben. Kein automatischer destruktiver
Abgleich beim Anschließen. Backup-Restore nur mit geprüfter Quelle und eigener expliziter Bestätigung;
kein Firmware-Flash.

## 3. Bewusst ausgeschlossen (an Apple gebunden)

iTunes Store, Apple Music, „Für dich“, „Entdecken“, Radio, iCloud-Musikmediathek,
iTunes Match, Genius, Privatfreigabe, Computer autorisieren, DRM-geschützte Käufe abspielen,
iPod-Firmware wiederherstellen (stattdessen „Formatieren und neu einrichten“), Apple-Markenzeichen
und Original-Icons (die Optik wird nachempfunden, nicht kopiert).

**Apple-ID-Podcast-Sync:** gewünscht, niedrige Priorität. Erster Schritt ohne Apple-ID:
Abos und Gespielt-Status aus einem lokalen iPhone-Backup übernehmen (Datenbank der Podcasts-App,
zu verifizieren). Echter Apple-ID-Abgleich ist ein Rechercheauftrag ganz am Ende.

## 4. Zielbild UI/UX: iTunes 12 (Entscheidungen E3 und E8)

Die deutsche React-Vorlage des Projektinhabers bestimmt das Layout. Keine simulierten Medien,
Käufe, Konten, Geräte oder Fortschrittsmeldungen; eine leere Datenbank ergibt eine leere Ansicht.

- Menüleiste: Ablage, Bearbeiten, Titel, Darstellung, Steuerung, Gerät, Hilfe.
- Durchgehender Player unten wie im [Prototyp](reference/README.md): Cover, Titel und Interpret
  links, Transport und Fortschritt in der Mitte, Lautstärke und „Als Nächstes“ rechts.
- Medienauswahl (Musik, Filme, TV-Sendungen, Podcasts, Hörbücher) links, Suche über dem Inhalt.
- Anpassbare Seitenleiste (Mediathek, Geräte mit Auswerfen und Fortschritt, Playlists mit Ordnern).
- Ansichten: Titelliste (Spalten frei wählbar, „Darstellungsoptionen“ Strg+J), aufklappbares
  Albenraster mit Coverfarben, Interpreten/Genres/Komponisten, Spaltenbrowser, **Cover Flow**.
- Infofenster (Details, Cover, Liedtext, Optionen, Sortierung, Datei; auch für mehrere Titel).
- Einstellungen mit iTunes-Reitern (Allgemein, Wiedergabe, Freigabe, Einschränkungen, Geräte, Erweitert).
- Mini-Player, Vollbild-Player, Visualizer, iTunes-Tastenkürzel und Kontextmenüs, Deutsch/Englisch.
- **Heller und dunkler Modus.**
- Abnahme: Bildvergleich Seite an Seite mit der Vorlage und Referenz-Screenshots von iTunes 12;
  Design-Werte (Abstände, Schriftgrößen, Zeilenhöhen, Farben) zentral als Tokens.

## 5. Technische Entscheidungen

1. PyQt6 bleibt als nativer Host. React und TypeScript laufen lokal in Qt WebEngine. QWebChannel
   verbindet die Oberfläche mit Python; nur explizit registrierte Methoden freigeben. Kein Electron,
   kein Tauri, kein separater Server. Die Widget-Version erst nach Funktionsabnahme ablösen.
2. Wiedergabe über **libmpv** (E4): Gapless, Sound Check/ReplayGain, Live-EQ über lavfi-Kommandos,
   Video im Fenster mit Kapiteln/Untertiteln/Tonspuren, Überblenden über zwei Instanzen.
3. Datenbank v3 mit Migrationsrahmen, einer Verbindung pro Thread, FTS5-Suche, allen iTunes-Feldern,
   Playlist-Ordnern und verschachtelten Smart-Playlist-Regeln.
4. Geräteschicht mit Backends:
   - `LegacyIOSBackend` und `IPodBackend`: Hardwarebefunde prüfen, geeignete Hilfsprogramme
     im eigenen Prozess als Absturzschutz ausführen.
   - `NativeIOSBackend`: rustunes für freigegebene Versionen.
   - `AppSharingBackend`: Dateifreigabe in Apps (house_arrest/AFC).
   - `IOSServices`: Backup (inkl. Verschlüsselung, iOS 3 über `idevicebackup` prüfen), Wiederherstellen,
     Fotos, Info. Firmwarefunktionen nicht Teil der Backup-Wiederherstellung.
5. Linux: UDisks2 für Einbinden/Auswerfen von iPods, Hotplug-Ereignisse statt Abfragen, MPRIS,
   Benachrichtigungen.
6. Flatpak: Qt WebEngine, lokaler Web-Build, rustunes, libgpod (+ Patches für aktuelle libplist/libimobiledevice),
   libmpv, ffmpeg-Kommandozeile, freie Sprachausgabe; Berechtigung `org.freedesktop.UDisks2`;
   Host-Voraussetzungen (usbmuxd, udev-Regeln) dokumentiert.

## 6. Phasen

Zwei Spuren laufen parallel, weil Gerätearbeit auf Hardwaretests des Projektinhabers wartet:
**Spur G (Geräte)** und **Spur A (App)**.

| Phase | Spur | Inhalt | Abgenommen, wenn … |
|---|---|---|---|
| 0 – Analyse & Geräteprobe | G | Lesende Geräteprobe (`tunesync-device-probe`), rustunes im Flatpak, libgpod-Build im Flatpak, Probeberichte beider Testgeräte | Probeberichte von iPod touch 1G und iPhone 6s liegen vor; Gerätematrix bestätigt |
| 1 – Fundament | A | Code aufteilen, DB v3 mit Migration, WebShell, Geräte-Backend-Schnittstelle, Design-Tokens | Bestandsdaten verlustfrei migriert, alle Tests grün |
| 2 – iPod touch 1G & alte iOS-Geräte | G | Gerätespezifischer Sync von Musik/Playlists/Cover/Podcasts/Videos, Rückübernahme von Wiedergaben/Wertungen, Backup prüfen | Titel erscheinen in der iPod-App des iPod touch 1G |
| 3 – Nativer iPhone-Sync | G | rustunes-Anbindung (iOS 26+), iOS 15 mit dem iPhone 6s gesondert prüfen, Fallback App-Dateifreigabe | Musik ist in der Musik-App des iPhone 6s abspielbar |
| 4 – iTunes-12-Oberfläche | A | Fenster, Display, Seitenleiste, alle Ansichten inkl. Cover Flow, Menüs, Kürzel, Infofenster, Einstellungen, hell/dunkel | Bildvergleich mit Vorlage in allen Hauptansichten |
| 5 – Wiedergabe | A | libmpv, Video, EQ-Voreinstellungen + EQ pro Titel, Sound Check, Gapless, Überblenden, Visualizer, Mini-/Vollbild-Player, MPRIS | Live-EQ ohne Aussetzer, Alben ohne Lücken |
| 6 – Mediathek | A | Mediathek-Ordner, automatisch sortieren, zusammenführen, überwachter Ordner, Konvertieren, CD-Import (MusicBrainz), CD brennen, Duplikate, iTunes-Mediathek importieren/exportieren | Echte iTunes-Mediathek vollständig importiert |
| 7 – Klassische iPods | G | Alle iPod-Modelle aus der Matrix, manuelle Verwaltung, Notizen/Kontakte/Kalender, Festplattenmodus, Formatieren, VoiceOver (shuffle) | Testgeräte zeigen Inhalte in der Apple-Firmware |
| 8 – iOS-Gerätedienste | G | Backups vollständig (Verschlüsselung, Verwaltung, automatisch), Restore, Dateifreigabe, „Auf meinem Gerät“, Kapazitätsvorschau, Info-Tab (falls machbar) | Backup/Restore auf echter Testhardware geprüft |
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
- Nativer Sync für iOS 15 und Schreibzugriff auf den iPod touch 1G sind gesondert zu prüfen.
- libgpod wird seit 2013 nicht gepflegt (Patches, eigener Prozess, Referenzdateien).
- Flathub kann rustunes oder `--device=all` ablehnen; eigenes Repository bleibt.
- Der Gesamtumfang umfasst viele Wochen Arbeit.

## 10. Entscheidungen (beantwortet)

| Nr. | Entscheidung |
|---|---|
| E1 | Nativer iOS-Sync über rustunes ab iOS 26; iOS 15 gesondert prüfen. |
| E2 | hashAB-Geräte: optional mit vom Nutzer bereitgestellter Bibliothek, sonst nur lesen. |
| E3 | Vorbild iTunes 12 mit hellem und dunklem Modus; Cover Flow zusätzlich. |
| E4 | Wiedergabe über libmpv. |
| E5 | Netzwerkfunktionen ja, mit niedrigster Priorität. |
| E6 | Testgeräte: iPod touch 1G (iOS 3.1.3), iPhone 6s (iOS 15.8.8). |
| E7 | Alte iOS-Geräte mit hoher Priorität, besonders der iPod touch 1G. |
| E8 | Deutsche React-Vorlage lokal über Qt WebEngine und QWebChannel, ohne Demodaten. |
| E9 | Vollständiger Abgleich mit Vorschau, Backup-Angebot und Bestätigung; Restore separat bestätigen. |
| – | Apple-ID-Podcast-Sync gewünscht, niedrige Priorität. |
