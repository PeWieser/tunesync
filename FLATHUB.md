# TuneSync bei Flathub veröffentlichen

Schritt-für-Schritt vom aktuellen Stand bis zur Veröffentlichung. App-ID:
`io.github.PeWieser.TuneSync` (passt zum Repo `github.com/PeWieser/tunesync`).

> **Wichtig zum Ablauf:** Solange der Pull Request aus diesem Branch nicht in `main`
> gemergt ist, laufen die Bundles und das Flatpak-Repository nur bei manuellem Start
> (`workflow_dispatch`). Alles, was mit Veröffentlichen zu tun hat, braucht `main`.

---

## Phase 1 — Lokal testen

Siehe [TESTING.md](TESTING.md). Kurzfassung:

```bash
sudo apt install flatpak flatpak-builder
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
./packaging/build_flatpak.sh
flatpak install --user ./TuneSync-2.2.0.flatpak
flatpak run io.github.PeWieser.TuneSync
```

Erst weitermachen, wenn die App startet, Musik abspielt und — wichtig fürs Review —
ein angestecktes iPhone in der Seitenleiste erkannt wird.

---

## Phase 2 — PR mergen und Vorprüfung scharf schalten

1. Pull Request `arena/79d3e4c7-tunesync` nach `main` mergen:
   <https://github.com/PeWieser/tunesync/pull/new/arena/79d3e4c7-tunesync>
2. Actions-Tab beobachten. Der Workflow `Flatpak` startet jetzt automatisch und führt aus:
   - **Tests und Vorprüfung**: `validate_flatpak.py`, `desktop-file-validate`, pytest
   - **Flathub-Linter**: `flatpak-builder-lint manifest` und `appstream`
   - **Bundle bauen** für `x86_64` und `aarch64` (dieselben Builder wie bei Flathub)
   - **Repository veröffentlichen** auf GitHub Pages
3. Falls ein Schritt rot ist: Log öffnen, Fehler beheben, erneut pushen.

Die Artifacts (`TuneSync-x86_64.flatpak`) liegen unter *Actions > Run > Artifacts*.

---

## Phase 3 — Eigenes Repository aktivieren (optional, aber praktisch)

Damit du und andere die App installieren können, ohne auf Flathub zu warten:

1. Repository-Settings > Pages > Source: Branch `gh-pages`, Ordner `/ (root)`
2. Warten, bis der `repo`-Job einmal gelaufen ist.
3. Installieren:

```bash
flatpak remote-add --if-not-exists --user tunesync \
  https://pewieser.github.io/tunesync/repo/tunesync.flatpakrepo
flatpak install --user tunesync io.github.PeWieser.TuneSync
```

**Signieren (empfohlen).** Ohne Schlüssel muss beim `remote-add` zusätzlich
`--no-gpg-verify` angegeben werden und Flatpak warnt. Mit Schlüssel:

```bash
gpg --quick-generate-key "TuneSync Repo <du@example.com>" rsa4096 sign 2y
gpg --list-secret-keys --with-colons | awk -F: '/^sec:/ {print $5; exit}'
gpg --armor --export-secret-keys <KEY_ID> | base64 -w0     # in GPG_PRIVATE_KEY
gpg --armor --export <KEY_ID> | base64 -w0                  # in GPG_PUBLIC_KEY
```

Beide Werte als Repository-Secrets anlegen (`Settings > Secrets and variables >
Actions`). Der Workflow signiert dann Repository und Bundles automatisch und legt den
öffentlichen Schlüssel unter `repo/tunesync.gpg` ab.

---

## Phase 4 — Release taggen

Flathub baut aus einem Git-Tag, nicht aus `main`:

```bash
git tag -a v2.2.0 -m "TuneSync 2.2.0"
git push origin v2.2.0
```

Der Tag-Trigger im Workflow baut zusätzlich ARM- und x86-Bundles.

---

## Phase 5 — Flathub-PR vorbereiten

### 5.1 Flathub-Repo forken

```bash
gh repo fork flathub/flathub --clone
cd flathub
git checkout new-pr
git checkout -b io.github.PeWieser.TuneSync
```

### 5.2 Manifest anpassen

Flathub baut nicht aus dem lokalen Verzeichnis, sondern aus Git. Ersetze im Manifest
den letzten Modul-Source (`"type": "dir"`) durch eine Git-Quelle:

```json
"sources": [
  {
    "type": "git",
    "url": "https://github.com/PeWieser/tunesync.git",
    "tag": "v2.2.0",
    "commit": "<VOLLSTAENDIGER_40_ZEICHEN_SHA>",
    "x-checker-data": {
      "type": "git",
      "tag-pattern": "^v([\\d.]+)$"
    }
  }
]
```

Commit-Hash ermitteln:

```bash
git rev-parse v2.2.0
```

### 5.3 Dateien kopieren

In den Flathub-Klon gehören genau zwei Dateien:

- `io.github.PeWieser.TuneSync.json` (angepasst wie oben)
- `python3-dependencies.json` (aus `flatpak/`)

Metainfo, Desktop-Datei und Icon werden beim Build direkt aus dem Tag gelesen.

### 5.4 PR öffnen

```bash
git add io.github.PeWieser.TuneSync.json python3-dependencies.json
git commit -m "Add io.github.PeWieser.TuneSync"
git push origin io.github.PeWieser.TuneSync
gh pr create --repo flathub/flathub --base new-pr \
  --title "Add io.github.PeWieser.TuneSync" \
  --body "$(cat ../tunesync/flathub/pr-body.md)"
```

Der Flathub-Bot startet automatisch einen Testbuild für `x86_64` und `aarch64` und
kommentiert den PR mit einem `flatpak install --user https://dl.flathub.org/build-repo/...`-Link.
Diesen Testbuild **selbst installieren und durchklicken** — Reviewer fragen danach.

---

## Phase 6 — Review durchlaufen

| Punkt | Status im Repo | Was zu tun ist |
| --- | --- | --- |
| App-ID passt zu GitHub-Namespace | erledigt | — |
| Alle Quellen mit SHA256, kein Netzwerk im Build | erledigt | bei Updates: `python3 flatpak/update-python-deps.py` |
| `x-checker-data` für Auto-Updates | erledigt | — |
| AppStream gültig, Screenshots über HTTPS | erledigt | Screenshots liegen unter `assets/` auf `main` |
| Lizenz | erledigt (`MIT`) | — |
| Keine Binaries im Git | erledigt (`.gitignore`) | — |
| **Host-Abhängigkeit `usbmuxd`** | offen | Textbaustein unten in den PR übernehmen |
| `--device=all` und `--filesystem=/media`,`/mnt` | offen | im PR begründen (USB-Geräte) |

### Textbaustein für den PR (Host-Abhängigkeit)

> TuneSync is a fully self-contained media library, podcast client and metadata
> editor. The complete `libimobiledevice` stack (`libusb`, `libplist`,
> `libimobiledevice-glue`, `libtatsu`, `libusbmuxd`, `libimobiledevice`, `ifuse`)
> and all Python dependencies are built inside the Flatpak. Apple device access goes
> through the socket exposed by the host's `usbmuxd` service, which is the only
> supported way for a sandboxed application to talk to iOS devices on Linux — the
> daemon owns the USB device and its udev rules. TuneSync does not shell out to host
> binaries for any core feature; `ffmpeg` (video remuxing) and `cdparanoia` (audio CD
> import) are optional fallbacks. Without a connected device, every library, podcast
> and metadata feature works inside the sandbox.

Falls Reviewer darauf bestehen: `usbmuxd` als eigene Flatpak-Extension bündeln
(`org.libimobiledevice.usbmuxd`), dann läuft der Daemon im App-Kontext.

### Erwartete Rückfragen

- **„App ist sehr neu"** — Flathub will eine erkennbare Entwicklungshistorie. Das Repo
  ist frisch; Verweise auf die Release-Historie (1.0.0 bis 2.2.0) und die
  Drive-Artefakte helfen, sind aber kein Ersatz für Git-Historie. Wenn möglich, die
  bisherigen Stände als Commits/Tags ins Repo nachziehen.
- **„Portable Python statt BaseApp?"** — BaseApp ist hier richtig, PyQt6 kommt
  vorkompiliert und reproduzierbar.
- **„Bitte `--socket=x11` entfernen"** — ist bereits `fallback-x11`.

---

## Phase 7 — Nach dem Merge

1. Flathub baut und veröffentlicht automatisch; die App erscheint unter
   <https://flathub.org/apps/io.github.PeWieser.TuneSync>.
2. Neue Version: Tag setzen **und** in `flatpak/io.github.PeWieser.TuneSync.metainfo.xml`
   einen `<release>`-Eintrag ergänzen. Der Flathub-Bot öffnet danach automatisch
   Update-PRs (über `x-checker-data`).
3. Das eigene Pages-Repository bleibt als Preview-Kanal nutzbar, z. B. für Testbuilds
   vor dem Flathub-Update.
