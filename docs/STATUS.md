# Status: TuneSync 3.0 (Branch `feature/itunes-parity`)

Übergabedatei für die Arbeit am Plan in [PLAN.md](PLAN.md). Wird bei jedem Schritt aktualisiert.

## Aktueller Stand

**Phase 0 – Analyse & Geräteprobe: begonnen.**

| Schritt | Stand |
|---|---|
| Analyse von TuneSync 2.4.0 und rustunes 0.4.0 | erledigt (PLAN.md, Abschnitte 1–2) |
| Lesende Geräteprobe `tools/device_probe.py` mit Tests | erledigt |
| Probe im Flatpak als `tunesync-device-probe` | erledigt (Manifest) |
| rustunes 0.4.0 im Flatpak (Release-Binary, nur x86_64) | erledigt (Manifest), Build in CI zu prüfen |
| libgpod 0.8.3 im Flatpak (Patches für libplist 2.x / libimobiledevice 1.4) | offen |
| Probebericht iPod touch 1G (iOS 3.1.3) | **wartet auf Projektinhaber** |
| Probebericht iPhone 6s (iOS 15.8.8) | **wartet auf Projektinhaber** |

## Was der Projektinhaber tun soll

Die Probe liest nur und schreibt nichts auf die Geräte. Seriennummern, IMEI, Gerätenamen und
Netzwerkadressen werden entfernt.

**Variante A – direkt aus dem Quellbaum (am schnellsten):**

```bash
sudo apt install usbmuxd libimobiledevice-utils   # Fedora: libimobiledevice-utils, Arch: libimobiledevice
git clone -b feature/itunes-parity https://github.com/PeWieser/tunesync.git
cd tunesync
# Gerät anschließen, entsperren, "Vertrauen" antippen; einmal koppeln:
idevicepair pair
python3 tools/device_probe.py
```

Für das iPhone 6s zusätzlich mit rustunes (liest nur, `device check`):

```bash
# rustunes-Binary laut https://github.com/fbiba/rustunes#prebuilt-binary-linux-x86_64 installieren, dann:
python3 tools/device_probe.py --atc-probe
```

**Variante B – im Flatpak dieses Branches** (Bundle aus dem CI-Lauf des Entwurfs-PR):

```bash
flatpak install --user ./TuneSync-x86_64.flatpak
flatpak run --command=tunesync-device-probe io.github.PeWieser.TuneSync --atc-probe
```

Die Probe legt `~/tunesync-geraetebericht-<Zeit>.json` an. Bitte für **jedes Gerät einzeln**
ausführen und die JSON-Dateien zurückschicken (z. B. als Kommentar im Pull Request oder im Chat).

Zusatzfrage zum iPod touch 1G: Wurde er früher mit iTunes synchronisiert, und ist die Musik von
damals noch drauf? (Davon hängt hash72 ab, siehe PLAN.md 2.2.)

## Nächste Schritte

1. CI-Lauf des Entwurfs-PR prüfen (Tests, Manifest, Bundle mit rustunes).
2. libgpod-Modul mit Patches ins Manifest; `tunesync-gpod-helper` als Grundgerüst.
3. Parallel Spur A, Phase 1: Migrationsrahmen DB v3 und Aufteilung von `main_window.py`.
4. Nach Eingang der Probeberichte: Gerätematrix bestätigen, Phase 2 (iPod touch 1G) und
   Phase 3 (iPhone 6s) konkretisieren.

## Protokoll

- Phase 0 gestartet: Plan aktualisiert (E1–E7), Geräteprobe, rustunes im Manifest.
