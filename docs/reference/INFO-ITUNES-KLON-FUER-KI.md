# Gerätebefunde aus ipod-sync – bereinigter Auszug für TuneSync

Quelle: vom Projektinhaber übergebenes `ipod-sync.zip`, darin `ipod-sync/INFO-ITUNES-KLON-FUER-KI.md`, README, `src` und `tests`. Dieser Auszug enthält keine Gerätekennungen, persönlichen Pfade, App- oder Medienlisten. Er ersetzt nicht das Original. Die genannten Hardwareergebnisse stammen aus der Anleitung, nicht aus einem TuneSync-Test.

## 1. iPod touch 1G (Abschnitte 2, 6, 7, 16)

| Merkmal | Referenzgerät |
|---|---|
| ProductType | `iPod1,1` |
| ProductVersion | `3.1.3` |
| USB-ID | `05ac:1291` |
| Verbindung | usbmuxd, normales AFC, ifuse, kein AFC2 |
| Datenbank | `iTunes_Control/iTunes/iTunesCDB`, **Hash58**, zusätzlich `iTunes Library.itlp` (SQLite) |
| Versionen im Bericht | libgpod 0.8.3, libimobiledevice 1.3.0, libplist 2.6.0 |

Abschnitt 2 und die README nennen Hash58. Die generische frühere Annahme, iOS 3 erfordere hier hash72, ist falsch. `src/ipodtool.c` verwendet `itdb_parse` aus libgpod. Ein Aufruf dieser Funktion oder das Erkennen des Modells allein beweist nicht, dass eine konkrete angeschlossene Datenbank schreibbar ist.

`src/library.ts` und `src/ipodtool.c` verwenden beim Export eine dezimale **Zeichenkette** für die 64-Bit-Kennung `dbid`. Die laufende Titelnummer ist kein stabiler Schlüssel. Gerätedaten nicht auf Basis eines identischen Titels oder Dateinamens zusammenführen. Die Bibliothek des angeschlossenen Geräts getrennt von der lokalen Mediathek darstellen.

Die Anleitung nennt 116 Titel und vier Listen, `tests/integration.test.ts` erwartet für seine ältere Kopie 115 und vier Listen. Das sind zwei verschiedene Bestände, keine Vorgabe für den Programmcode. `tests/helpers.ts` benötigt `backups/2026-12-20_initial` sowie optional ein MobileBackup. **Die Verzeichnisse sind nicht im ZIP enthalten.** Die Tests erzeugen keinen vollständigen Fake-iPod ohne diese Eingaben. Die 49 Tests aus dem Bericht sind kein lokales Testergebnis. Keine echten persönlichen Backups veröffentlichen.

## 2. Moderne Geräte (Abschnitt 22)

| Gerät | Version | Schema laut Anleitung | Nachweis |
|---|---|---|---|
| iPhone 6s (`iPhone8,1`) | 15.8.8 | 1950040 | Vorbereitet, kein belegter vollständiger ATC-Schreiblauf |
| iPhone SE 3 (`iPhone14,6`) | 27.2 | 2410000 | Ein zusätzlicher Metadatensatz, **keine erfolgreiche Audioübertragung** |

Die Anleitung beschreibt beim SE 3 eine aktive iCloud-Musikmediathek und eine ausbleibende Anforderung der neuen Audiodatei. Daraus folgt keine Zusage für ein Gerät ohne iCloud. Für den 6s ist rustunes 0.4.0 nicht freigegeben. App-Dateifreigabe, Metadateneintrag und ein in der Musik-App nachweislich abspielbarer Titel sind verschiedene Ergebnisse. Nur das letzte erfüllt den nativen Musikabgleich.

## 3. Schutz des Bestands

- Die Referenz ist add-only. Für TuneSync wurde Vollabgleich als Produktziel gewählt, **nicht** die pauschale Freigabe aller Schreibbefehle.
- Zuerst lesende Bestandsaufnahme, bei unbekannter Identität keine Schreiboperation. Dateikollisionen vorab ablehnen, fremde Objekte nie anhand von Namen oder fehlenden lokalen Quellen löschen. Vorher/Nachher-Abgleich einschließlich Listen und bereits vorhandener Dateien.
- Vollabgleich nur nach Abgleich mit dem letzten erfolgreichen eigenen Protokoll, Vorschau, Backup-Angebot und Bestätigung. Kein automatischer Löschlauf beim Anschließen. Restore auf unterstützten Geräten mit eigenständiger Bestätigung. Keine App-Deinstallation oder Firmware-Operation als Teil des Mediensyncs.
- Freien Speicher nur als bekannt behandeln, wenn er explizit gemeldet wurde. Eine gemeldete Null ist ein gültiger Wert.
- Ein erfolgreicher Backup-Prozess allein genügt nicht als Beleg für ein vollständiges, passendes und wiederherstellbares Backup. Fehlende Verschlüsselungsunterstützung klar melden.
