# TuneSync testen und veröffentlichen — einfach erklärt

Diese Anleitung ist in einfacher Sprache und Schritt für Schritt. Du brauchst nur
ein Terminal (die schwarze Textbox auf deinem Computer) und einen Browser.

---

## Was schon fertig ist

- Der ganze TuneSync-Code liegt auf GitHub: `github.com/PeWieser/tunesync`
- Die Versionsgeschichte ist nachgebaut: jede Version von 1.0.0 bis 2.2.0 ist ein
  eigener Commit mit einem Tag (`v1.0.0`, `v1.1.0`, … `v2.2.0`).
- Alles für Flathub ist vorbereitet: Manifest, Store-Texte, Screenshots, Lizenz.
- Ein Knopf in GitHub baut dir ein fertiges Flatpak-Paket.

---

## Teil 1: Auf deinem Computer testen

### Schritt 1: Werkzeuge installieren

Öffne das Terminal und tippe (bei Ubuntu/Debian/Mint):

```bash
sudo apt install flatpak flatpak-builder
```

Bei Fedora: `sudo dnf install flatpak flatpak-builder`
Bei Arch: `sudo pacman -S flatpak flatpak-builder`

### Schritt 2: Flathub bekannt machen

Das ist der App-Laden, aus dem die nötigen Grundbausteine kommen:

```bash
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
```

### Schritt 3: Den Code holen

```bash
git clone https://github.com/PeWieser/tunesync.git
cd tunesync
git checkout arena/79d3e4c7-tunesync
```

### Schritt 4: Das Paket bauen

```bash
./packaging/build_flatpak.sh
```

Das dauert beim ersten Mal 10 bis 30 Minuten, weil etwa 1 GB heruntergeladen und
viel kompiliert wird. Am Ende steht da: `Fertig: .../TuneSync-2.2.0.flatpak`

### Schritt 5: Installieren und starten

```bash
flatpak install --user ./TuneSync-2.2.0.flatpak
flatpak run io.github.PeWieser.TuneSync
```

### Schritt 6: Diese vier Dinge ausprobieren

1. **Musik hinzufügen** — über „+“ einen Ordner wählen, z. B. `~/Musik`.
2. **Podcast abonnieren** — Reiter Podcasts, dann RSS-Adresse einfügen.
3. **Folge abspielen** — Play drücken, Ton muss kommen.
4. **iPhone anstecken** — das Gerät soll links in der Liste auftauchen.

Wenn etwas nicht klappt, steht im `TESTING.md` für jeden Punkt, wie man den Fehler
findet. Der häufigste Fall: Das iPhone wird nicht erkannt, weil auf dem Computer der
Dienst `usbmuxd` fehlt:

```bash
sudo apt install usbmuxd ifuse
sudo systemctl status usbmuxd
```

---

## Teil 2: Noch einfacher — bauen lassen von GitHub

Du musst nichts installieren. GitHub baut das Paket für dich.

1. Gehe auf `github.com/PeWieser/tunesync`
2. Klicke oben auf **Actions**
3. Links **„Flatpak-Paket bauen (manuell)“** anklicken
4. Rechts auf **Run workflow** klicken
5. Bei „Architektur“ `x86_64` stehen lassen, bei „Release veröffentlichen“ den Haken setzen
   (`beide` funktioniert derzeit nicht, weil der Bau für ARM-Rechner noch scheitert)
6. Nach etwa 20 Minuten: unten auf der Seite unter **Artifacts** die Datei
   `TuneSync-2.2.0-x86_64` herunterladen (das ist ein ZIP mit dem Flatpak darin)

Dann installieren:

```bash
flatpak install --user TuneSync-2.2.0-x86_64.flatpak
```

Wenn der Haken bei „Release veröffentlichen“ gesetzt war, liegt die Datei auch unter
`github.com/PeWieser/tunesync/releases` — dort können sie auch andere herunterladen.

**Wichtig:** Dieser Workflow startet nur, wenn du ihn selbst anklickst. Er läuft
niemals von allein, wenn du Code änderst.

### Dein eigenes Paket-Repository (einmal einschalten)

Bei jedem Push auf `main` und bei jedem Tag `v*` baut GitHub zusätzlich ein
eigenes Flatpak-Repository und legt es auf dem Branch `gh-pages` ab. Damit
andere es benutzen können, muss GitHub Pages einmal eingeschaltet werden:

1. Gehe auf `github.com/PeWieser/tunesync`
2. **Settings**, dann links **Pages**
3. Bei „Build and deployment“, Abschnitt „Source“, die Option **Deploy from a branch** wählen
4. Als Branch **gh-pages** und als Ordner **/ (root)** einstellen, dann **Save**

Danach ist die Seite nach ein bis zwei Minuten erreichbar unter
`https://pewieser.github.io/tunesync/`. Nutzer installieren dann so:

```bash
flatpak remote-add --if-not-exists tunesync \
  https://pewieser.github.io/tunesync/repo/tunesync.flatpakrepo
flatpak install --user tunesync io.github.PeWieser.TuneSync
```

Ohne eigenen Signaturschlüssel ist das Repository unsigniert; dann zusätzlich
`--no-gpg-verify` bei `remote-add` angeben. Wer einen Schlüssel hinterlegen will,
legt ihn als geheimen Wert `GPG_PRIVATE_KEY` an (base64-kodiert).

---

## Teil 3: Bei Flathub veröffentlichen

Flathub ist der große Linux-App-Laden. Die Aufnahme dauert meist einige Tage bis
Wochen, weil ein Mensch den Code prüft.

### Schritt 1: Prüfen, ob alles im main-Branch liegt

Der Code liegt bereits vollständig auf `main`. Kurz nachsehen:

1. `github.com/PeWieser/tunesync` öffnen
2. Oben auf **main** achten (nicht auf einen anderen Branch)
3. Links auf **Actions** klicken: Der oberste Lauf sollte überall grüne Haken haben

Erst wenn dort alles grün ist, kann Flathub die Dateien im `main`-Branch sehen.

### Schritt 2: Bei Flathub anmelden

Einmal auf `flathub.org` mit dem GitHub-Konto anmelden. Sonst funktionieren die
automatischen Prüfungen nicht.

### Schritt 3: Das Flathub-Projekt forken

Auf `github.com/flathub/flathub` oben rechts auf **Fork** klicken.
Dann im Terminal:

```bash
git clone https://github.com/PeWieser/flathub.git
cd flathub
git checkout new-pr
git checkout -b io.github.PeWieser.TuneSync
```

(`new-pr` ist der besondere Start-Branch von Flathub für neue Apps.)

### Schritt 4: Zwei Dateien hineinkopieren

1. `io.github.PeWieser.TuneSync.json` — aus deinem TuneSync-Ordner
2. `python3-dependencies.json` — aus dem Unterordner `flatpak/`

Dann eine Änderung in der JSON-Datei machen: Ganz unten steht ein Block mit
`"type": "dir"`. Den ersetzt du durch diesen Block (das ist der Punkt, an dem
Flathub den Code aus GitHub lädt statt von deiner Festplatte):

```json
"type": "git",
"url": "https://github.com/PeWieser/tunesync.git",
"tag": "v2.2.0",
"commit": "HIER-DIE-LANGE-NUMMER-EINTRAGEN"
```

Die lange Nummer holst du so:

```bash
cd ~/tunesync
git rev-parse v2.2.0
```

Das ist eine 40-stellige Zeichenkette. Sie stellt sicher, dass Flathub immer genau
diesen Stand baut.

### Schritt 5: Abschicken

```bash
git add io.github.PeWieser.TuneSync.json python3-dependencies.json
git commit -m "Add io.github.PeWieser.TuneSync"
git push origin io.github.PeWieser.TuneSync
```

Gehe dann auf `github.com/flathub/flathub`, klicke auf **Compare & pull request** und
wähle als Ziel **new-pr**. In das Textfeld kopierst du den Inhalt von
`flathub/pr-body.md` aus deinem TuneSync-Ordner.

### Schritt 6: Warten und antworten

Ein Roboter baut deine App automatisch und schreibt einen Kommentar mit einem Link
zum Ausprobieren. Installiere diesen Test-Build und probiere ihn aus — das wird
gefragt. Danach meldet sich ein Mensch mit Rückfragen.

Der wahrscheinlichste Punkt: Flathub mag Apps nicht, die zusätzliche Programme auf
dem Computer brauchen. Bei TuneSync ist das `usbmuxd` für iPhones. Die Antwort darauf
steht fertig in `flathub/pr-body.md` — einfach in den Pull Request kopieren.

---

## Was passiert danach

- Deine App steht unter `flathub.org/apps/io.github.PeWieser.TuneSync`
- Jeder Linux-Nutzer installiert sie mit einem Befehl:
  ```bash
  flatpak install flathub io.github.PeWieser.TuneSync
  ```
- Für eine neue Version: Tag setzen (`git tag v2.3.0 && git push origin v2.3.0`),
  Release-Text in `flatpak/io.github.PeWieser.TuneSync.metainfo.xml` ergänzen, und
  Flathub schlägt das Update automatisch vor.

---

## Wenn etwas schiefgeht

| Problem | Lösung |
| --- | --- |
| `flatpak: command not found` | Werkzeuge aus Teil 1, Schritt 1 installieren |
| Build bricht mit „Runtime nicht gefunden“ ab | `flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo` |
| App startet, aber kein iPhone sichtbar | `sudo apt install usbmuxd`, dann `idevice_id -l` testen |
| Kein Ton | Ton über PulseAudio/PipeWire prüfen: `pactl info` |
| GitHub-Action ist rot | Auf den roten Schritt klicken, Fehlermeldung lesen; oft hilft ein erneuter Lauf |
| „Eigenes Flatpak-Repository“ ist rot | Meist fehlt das GPG-Paket oder das Repository; das Protokoll steht jetzt als Fehlermeldung (Annotation) direkt am Schritt |
| Seite `pewieser.github.io/tunesync` zeigt 404 | GitHub Pages ist noch nicht eingeschaltet, siehe Abschnitt „Dein eigenes Paket-Repository“ |
| Flathub-PR wird abgelehnt | Rückfrage im PR beantworten, Textbausteine aus `flathub/pr-body.md` nutzen |

---

## Wo was steht

| Datei | Inhalt |
| --- | --- |
| `ANLEITUNG.md` | diese Datei — die einfache Version |
| `TESTING.md` | ausführliche Testanleitung mit Fehlersuche |
| `FLATHUB.md` | ausführliche Veröffentlichungs-Anleitung |
| `flathub/pr-body.md` | fertiger Text für den Flathub-Pull-Request |
| `assets/store/` | die Bilder für den App-Laden |
