#!/usr/bin/env python3
"""TuneSync-Geräteprobe (nur lesend).

Sammelt die Angaben, die für die Planung des Gerätesyncs gebraucht werden:

* iPhone, iPad, iPod touch: Modell, iOS-Version, Kopplung, ``DBVersion``,
  vorhandene Mediendatenbanken (iTunesDB/iTunesCDB, ``iTunes Library.itlp``),
  Prüfsummenverfahren im Datenbankkopf und, falls installiert, die Einschätzung
  von ``rustunes device check``.
* Klassische iPods als USB-Massenspeicher: SysInfo, SysInfoExtended und
  iTunesDB-Kopf.

Das Skript schreibt nie auf ein Gerät. Bekannte persönliche Felder werden
entfernt, die UDID wird gekürzt. Vor dem Teilen auch Werkzeugausgaben prüfen.
Es braucht nur die Python-Standardbibliothek und die
libimobiledevice-Werkzeuge (im TuneSync-Flatpak enthalten).

Aufruf:
    flatpak run --command=tunesync-device-probe io.github.PeWieser.TuneSync
    # oder direkt aus dem Quellbaum:
    python3 tools/device_probe.py
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import os
import platform
import plistlib
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any, Optional

PROBE_VERSION = "3"
REDACTED = "<entfernt>"

# Exakte Schlüssel, die persönliche oder eindeutige Gerätedaten enthalten.
SENSITIVE_KEYS = {
    "DeviceName",
    "UserAssignedDeviceName",
    "PhoneNumber",
    "SIMStatus",
    "ProximitySensorCalibration",
    "PasswordProtected",
    "ActivationPublicKey",
    "DevicePublicKey",
    "HostAttached",
}
# Teilzeichenfolgen (klein geschrieben), die ebenfalls entfernt werden.
SENSITIVE_FRAGMENTS = (
    "serial",
    "imei",
    "imsi",
    "iccid",
    "meid",
    "mobileequipment",
    "subscriberidentity",
    "circuitcard",
    "phonenumber",
    "address",
    "guid",
    "uniquechipid",
    "dieid",
    "uniquedeviceid",
    "udid",
    "ecid",
    "certificate",
    "publickey",
)

# libgpod-Logik (itdb_device.c): DBVersion des Geräts -> Prüfsummenverfahren.
CHECKSUM_BY_DBVERSION = {0: "keine", 1: "keine", 2: "keine", 3: "hash58", 4: "hash72", 5: "hashAB"}

AFC_LIST_PATHS = (
    "/iTunes_Control",
    "/iTunes_Control/iTunes",
    "/iTunes_Control/iTunes/iTunes Library.itlp",
    "/iTunes_Control/Device",
)
AFC_INFO_PATHS = (
    "/iTunes_Control/iTunes/iTunesCDB",
    "/iTunes_Control/iTunes/iTunesDB",
    "/iTunes_Control/iTunes/iTunesPrefs",
    "/iTunes_Control/iTunes/iTunesPrefs.plist",
    "/iTunes_Control/Device/HashInfo",
    "/iTunes_Control/iTunes/MediaLibrary.sqlitedb",
)
AFC_DB_CANDIDATES = ("/iTunes_Control/iTunes/iTunesCDB", "/iTunes_Control/iTunes/iTunesDB")


# ---------------------------------------------------------------- Hilfsfunktionen
def run(cmd: list[str], timeout: int = 20, binary: bool = False) -> dict[str, Any]:
    """Führt ein Werkzeug aus und liefert Rückgabecode, Ausgabe und gekürzten Fehlertext."""
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=timeout, check=False)
    except FileNotFoundError:
        return {"rc": 127, "stdout": b"" if binary else "", "stderr": f"nicht gefunden: {cmd[0]}"}
    except subprocess.TimeoutExpired:
        return {"rc": 124, "stdout": b"" if binary else "", "stderr": "Zeitüberschreitung"}
    stdout: Any = proc.stdout if binary else proc.stdout.decode("utf-8", "replace")
    return {"rc": proc.returncode, "stdout": stdout, "stderr": proc.stderr.decode("utf-8", "replace").strip()[-2000:]}


def short_udid(udid: str) -> str:
    udid = (udid or "").strip()
    return f"{udid[:8]}…" if len(udid) > 8 else REDACTED


def _is_sensitive(key: str) -> bool:
    if key in SENSITIVE_KEYS:
        return True
    low = key.lower()
    return any(fragment in low for fragment in SENSITIVE_FRAGMENTS)


def redact(value: Any) -> Any:
    """Entfernt sensible Schlüssel rekursiv; Binärdaten werden nur als Länge vermerkt."""
    if isinstance(value, dict):
        return {k: (REDACTED if _is_sensitive(str(k)) else redact(v)) for k, v in value.items()}
    if isinstance(value, list):
        return [redact(v) for v in value]
    if isinstance(value, (bytes, bytearray)):
        return f"<{len(value)} Bytes>"
    if isinstance(value, (_dt.datetime, _dt.date)):
        return value.isoformat()
    return value


def parse_major_version(version: str) -> Optional[int]:
    head = (version or "").strip().split(".", 1)[0]
    return int(head) if head.isdigit() else None


def parse_mhbd_header(data: bytes) -> dict[str, Any]:
    """Wertet den Kopf einer iTunesDB/iTunesCDB aus (nicht komprimiert, auch bei iTunesCDB).

    Die Prüfsummenfelder liegen an den Offsets, nach denen sie benannt sind:
    hash58 bei 0x58 (20 Byte), hash72 bei 0x72 (46 Byte), hashAB bei 0xAB (57 Byte).
    Das Verfahren selbst steht als 16-Bit-Wert bei 0x30.
    """
    if len(data) < 12 or data[:4] != b"mhbd":
        return {"gueltig": False}
    header_len, total_len = struct.unpack_from("<II", data, 4)
    result: dict[str, Any] = {"gueltig": True, "header_laenge": header_len, "gesamt_laenge": total_len}
    if len(data) >= 0x14:
        result["db_version"] = struct.unpack_from("<I", data, 0x10)[0]
    if header_len >= 0x32 and len(data) >= 0x32:
        result["hashing_scheme"] = struct.unpack_from("<H", data, 0x30)[0]

    def present(offset: int, size: int) -> bool:
        end = offset + size
        return header_len >= end and len(data) >= end and any(data[offset:end])

    result["hash58_vorhanden"] = present(0x58, 20)
    result["hash72_vorhanden"] = present(0x72, 46)
    result["hashAB_vorhanden"] = present(0xAB, 57)
    return result


def parse_sysinfo(text: str) -> dict[str, str]:
    """Liest die einfache SysInfo-Datei klassischer iPods (Zeilen ``Schlüssel: Wert``)."""
    info: dict[str, str] = {}
    for line in text.splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            if key.strip():
                info[key.strip()] = value.strip()
    return info


def load_plist_lenient(raw: bytes) -> Optional[dict[str, Any]]:
    """SysInfoExtended enthält manchmal Text vor dem XML-Kopf; der wird übersprungen."""
    start = raw.find(b"<?xml")
    if start < 0:
        start = raw.find(b"<plist")
    if start < 0:
        return None
    try:
        data = plistlib.loads(raw[start:])
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def classify_ios(product_type: str, product_version: str, db_version: Optional[int]) -> dict[str, str]:
    """Ordnet ein iOS-Gerät dem geplanten Syncweg zu (siehe docs/PLAN.md, Abschnitt 2)."""
    major = parse_major_version(product_version)
    if major is None:
        return {"syncweg": "unbekannt", "hinweis": "iOS-Version nicht lesbar (Gerät gekoppelt und entsperrt?)."}
    if product_type.strip().casefold() == "ipod1,1":
        if product_version.strip() == "3.1.3":
            return {
                "syncweg": "ios_legacy",
                "referenz_datenbank": "iTunes_Control/iTunes/iTunesCDB",
                "referenz_pruefsumme": "Hash58",
                "hinweis": (
                    "iPod touch 1G mit iOS 3.1.3: Laut ipod-sync-Anleitung iTunesCDB mit Hash58. "
                    "Referenz, kein Messwert. Nur lesende Diagnose, keine Schreibfreigabe."
                ),
            }
        return {
            "syncweg": "ios_legacy",
            "hinweis": (
                "iPod touch 1G: Nur lesende Diagnose. DBVersion und iOS-Version allein belegen "
                "weder das benötigte Datenbankformat noch eine Schreibfreigabe. Gerätebefund prüfen."
            ),
        }
    if major >= 26:
        return {"syncweg": "rustunes", "hinweis": "rustunes ab iOS 26 prüfen. Die Version allein belegt keine erfolgreiche Audioübertragung."}
    if major >= 5:
        return {
            "syncweg": "app_dateifreigabe",
            "hinweis": (
                f"iOS {major}: rustunes 0.4.0 ist erst ab iOS 26 freigegeben. "
                "App-Dateifreigabe ist kein Abgleich mit der Musik-App. Nativer Weg noch nicht bestätigt."
            ),
        }
    checksum = CHECKSUM_BY_DBVERSION.get(db_version) if db_version is not None else None
    if major == 4 or checksum == "hashAB":
        return {
            "syncweg": "libgpod_hashab",
            "hinweis": "Prüfsumme hashAB: voller Sync nur mit vom Nutzer bereitgestellter Hash-Bibliothek.",
        }
    if checksum is None:
        return {
            "syncweg": "libgpod",
            "hinweis": f"iOS {product_version}: libgpod über AFC; DBVersion unbekannt, Prüfsumme muss am Gerät bestimmt werden.",
        }
    note = {
        "keine": "keine Prüfsumme nötig.",
        "hash58": "Prüfsumme hash58 (aus der Geräte-ID berechenbar).",
        "hash72": "Prüfsumme hash72: braucht eine einmal von iTunes signierte Datenbank auf dem Gerät.",
    }[checksum]
    return {"syncweg": "libgpod", "pruefsumme": checksum, "hinweis": f"iOS {product_version}: libgpod über AFC; {note}"}


def first_line(text: str) -> str:
    for line in (text or "").splitlines():
        if line.strip():
            return line.strip()
    return ""


# ---------------------------------------------------------------- Umgebung
def probe_environment() -> dict[str, Any]:
    tools = {}
    for name in ("idevice_id", "ideviceinfo", "idevicepair", "afcclient", "idevicebackup", "idevicebackup2", "ifuse", "rustunes", "ffmpeg"):
        path = shutil.which(name)
        entry: dict[str, Any] = {"vorhanden": bool(path)}
        if path and name not in ("ifuse", "ffmpeg"):
            res = run([name, "--version"], timeout=5)
            entry["version"] = first_line(res["stdout"]) or first_line(res["stderr"])
        elif path and name == "ffmpeg":
            entry["version"] = first_line(run([name, "-version"], timeout=5)["stdout"])
        tools[name] = entry
    os_release = ""
    try:
        for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
            if line.startswith("PRETTY_NAME="):
                os_release = line.split("=", 1)[1].strip('"')
    except OSError:
        pass
    return {
        "probe_version": PROBE_VERSION,
        "zeitpunkt": _dt.datetime.now(_dt.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "flatpak": Path("/.flatpak-info").exists() or bool(os.environ.get("FLATPAK_ID")),
        "system": os_release or platform.platform(),
        "python": platform.python_version(),
        "usbmuxd_socket": any(Path(p).exists() for p in ("/run/usbmuxd", "/var/run/usbmuxd")),
        "werkzeuge": tools,
    }


# ---------------------------------------------------------------- iOS-Geräte
def _ideviceinfo(udid: str, domain: Optional[str] = None, simple: bool = False) -> dict[str, Any]:
    cmd = ["ideviceinfo", "-u", udid, "-x"]
    if simple:
        cmd.append("-s")
    if domain:
        cmd += ["-q", domain]
    res = run(cmd, timeout=15, binary=True)
    entry: dict[str, Any] = {"rc": res["rc"]}
    if res["rc"] == 0 and res["stdout"]:
        try:
            entry["werte"] = plistlib.loads(res["stdout"])
        except Exception as exc:  # pragma: no cover - defekte Ausgabe
            entry["fehler"] = f"plist nicht lesbar: {exc}"
    else:
        entry["fehler"] = res["stderr"] or "keine Ausgabe"
    return entry


def _afc(udid: str, *args: str, timeout: int = 20) -> dict[str, Any]:
    return run(["afcclient", "-u", udid, *args], timeout=timeout)


def probe_afc(udid: str) -> dict[str, Any]:
    if not shutil.which("afcclient"):
        return {"verfuegbar": False, "hinweis": "afcclient fehlt (libimobiledevice ab 1.3.1)."}
    report: dict[str, Any] = {"verfuegbar": True, "listen": {}, "dateien": {}}
    for path in AFC_LIST_PATHS:
        res = _afc(udid, "ls", path)
        entries = [line.strip() for line in res["stdout"].splitlines() if line.strip()]
        report["listen"][path] = {"rc": res["rc"], "eintraege": entries[:200], "anzahl": len(entries)}
        if res["rc"] != 0:
            report["listen"][path]["fehler"] = res["stderr"]
    music = _afc(udid, "ls", "/iTunes_Control/Music")
    report["musikordner_anzahl"] = len([line for line in music["stdout"].splitlines() if line.strip()]) if music["rc"] == 0 else None
    for path in AFC_INFO_PATHS:
        res = _afc(udid, "info", path)
        report["dateien"][path] = {"vorhanden": res["rc"] == 0, "info": res["stdout"].strip()[:500] if res["rc"] == 0 else ""}

    with tempfile.TemporaryDirectory(prefix="tunesync_probe_") as tmp:
        for remote in AFC_DB_CANDIDATES:
            if not report["dateien"].get(remote, {}).get("vorhanden"):
                continue
            local = Path(tmp) / Path(remote).name
            res = _afc(udid, "get", remote, str(local), timeout=120)
            if res["rc"] == 0 and local.is_file():
                with local.open("rb") as handle:
                    report["datenbank_kopf"] = {"datei": remote, **parse_mhbd_header(handle.read(0x200))}
            else:
                report["datenbank_kopf"] = {"datei": remote, "fehler": res["stderr"] or "Download fehlgeschlagen"}
            break
    return report


def probe_rustunes(udid: str, atc_probe: bool) -> dict[str, Any]:
    if not shutil.which("rustunes"):
        return {"verfuegbar": False}
    report: dict[str, Any] = {"verfuegbar": True, "version": first_line(run(["rustunes", "--version"], timeout=10)["stdout"])}
    res = run(["rustunes", "--device", udid, "device", "check", "--json"], timeout=300)
    report["device_check_rc"] = res["rc"]
    try:
        report["device_check"] = redact(json.loads(res["stdout"]))
    except (ValueError, TypeError):
        report["device_check_text"] = res["stdout"][-8000:]
    if res["stderr"]:
        report["device_check_fehler"] = res["stderr"]
    if atc_probe:
        with tempfile.TemporaryDirectory(prefix="tunesync_atc_") as tmp:
            trace_dir = Path(tmp) / "trace"
            probe = run(["rustunes", "--device", udid, "probe", "--trace-dir", str(trace_dir), "--seconds", "10"], timeout=60)
            files = sorted(p for p in trace_dir.rglob("*") if p.is_file()) if trace_dir.exists() else []
            report["atc_probe"] = {
                "rc": probe["rc"],
                "ausgabe": probe["stdout"][-4000:],
                "fehler": probe["stderr"],
                "trace_dateien": [{"name": p.name, "bytes": p.stat().st_size} for p in files[:50]],
            }
    return report


def probe_ios_device(udid: str, with_rustunes: bool, atc_probe: bool) -> dict[str, Any]:
    device: dict[str, Any] = {"art": "ios", "udid_kurz": short_udid(udid)}
    pair = run(["idevicepair", "-u", udid, "validate"], timeout=10)
    device["gekoppelt"] = pair["rc"] == 0
    if pair["rc"] != 0:
        device["kopplung_fehler"] = pair["stderr"] or first_line(pair["stdout"])

    info = _ideviceinfo(udid)
    if "werte" not in info:
        device["info_fehler"] = info.get("fehler", "")
        info = _ideviceinfo(udid, simple=True)
        device["info_modus"] = "einfach (ohne Kopplung)"
    values = info.get("werte") or {}
    device["info"] = redact(values)

    itunes = _ideviceinfo(udid, "com.apple.mobile.iTunes") if device["gekoppelt"] else {"fehler": "nicht gekoppelt"}
    itunes_values = itunes.get("werte") or {}
    device["itunes_domain"] = redact(itunes_values) if itunes_values else {"fehler": itunes.get("fehler", "")}
    if device["gekoppelt"]:
        disk = _ideviceinfo(udid, "com.apple.disk_usage")
        device["speicher"] = redact(disk.get("werte") or {"fehler": disk.get("fehler", "")})

    db_version_raw = itunes_values.get("DBVersion")
    db_version = int(db_version_raw) if isinstance(db_version_raw, int) or str(db_version_raw).isdigit() else None
    product_type = str(values.get("ProductType", ""))
    product_version = str(values.get("ProductVersion", ""))
    device["einordnung"] = classify_ios(product_type, product_version, db_version)
    major = parse_major_version(product_version)
    if major is not None:
        device["backup_werkzeug"] = "idevicebackup (mobilebackup, iOS < 4)" if major < 4 else "idevicebackup2"

    if device["gekoppelt"]:
        device["afc"] = probe_afc(udid)
        if with_rustunes and major is not None and major >= 5:
            device["rustunes"] = probe_rustunes(udid, atc_probe)
    return device


def list_ios_udids() -> tuple[list[str], str]:
    if not shutil.which("idevice_id"):
        return [], "idevice_id fehlt"
    res = run(["idevice_id", "-l"], timeout=10)
    udids = [line.strip() for line in res["stdout"].splitlines() if line.strip()]
    return udids, res["stderr"] if res["rc"] != 0 else ""


# ---------------------------------------------------------------- Klassische iPods
def _candidate_mounts() -> list[Path]:
    user = os.environ.get("USER") or "user"
    roots = [
        Path(f"/media/{user}"),
        Path(f"/run/media/{user}"),
        Path("/media"),
        Path("/mnt"),
        Path(f"/var/run/host/media/{user}"),
        Path(f"/var/run/host/run/media/{user}"),
    ]
    found: list[Path] = []
    for root in roots:
        try:
            children = list(root.iterdir()) if root.is_dir() else []
        except OSError:
            continue
        found.extend(child for child in children if (child / "iPod_Control").is_dir())
    try:
        for line in Path("/proc/mounts").read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 2:
                mount_point = Path(parts[1].replace("\\040", " "))
                if (mount_point / "iPod_Control").is_dir():
                    found.append(mount_point)
    except OSError:
        pass
    unique: list[Path] = []
    seen: set[Path] = set()
    for mount in found:
        real = mount.resolve()
        if real not in seen:
            seen.add(real)
            unique.append(mount)
    return unique


def _filesystem_type(mount: Path) -> str:
    try:
        real = str(mount.resolve())
        for line in Path("/proc/mounts").read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 3 and parts[1].replace("\\040", " ") == real:
                return parts[2]
    except OSError:
        pass
    return "unbekannt"


def probe_classic_ipod(mount: Path) -> dict[str, Any]:
    control = mount / "iPod_Control"
    device: dict[str, Any] = {"art": "ipod_massenspeicher", "dateisystem": _filesystem_type(mount)}
    try:
        usage = shutil.disk_usage(mount)
        device["speicher"] = {"gesamt": usage.total, "frei": usage.free}
    except OSError:
        pass
    sysinfo_path = control / "Device" / "SysInfo"
    if sysinfo_path.is_file():
        device["sysinfo"] = redact(parse_sysinfo(sysinfo_path.read_text(encoding="utf-8", errors="replace")))
    ext_path = control / "Device" / "SysInfoExtended"
    if ext_path.is_file():
        ext = load_plist_lenient(ext_path.read_bytes())
        if ext:
            keep = {k: ext.get(k) for k in ("FamilyID", "DBVersion", "UpdaterFamilyID", "SerialNumber", "FireWireGUID", "VisibleBuildID", "BuildID", "ProductType")}
            device["sysinfo_extended"] = redact({k: v for k, v in keep.items() if v is not None})
    db_path = control / "iTunes" / "iTunesDB"
    if db_path.is_file():
        with db_path.open("rb") as handle:
            device["datenbank_kopf"] = parse_mhbd_header(handle.read(0x200))
    device["itunessd_vorhanden"] = (control / "iTunes" / "iTunesSD").is_file()
    device["artworkdb_vorhanden"] = (control / "Artwork" / "ArtworkDB").is_file()
    device["hashinfo_vorhanden"] = (control / "Device" / "HashInfo").is_file()
    return device


# ---------------------------------------------------------------- Ausgabe
def summarize(report: dict[str, Any]) -> str:
    lines = ["TuneSync-Geräteprobe", "=" * 20]
    env = report["umgebung"]
    lines.append(f"System: {env['system']} | Flatpak: {'ja' if env['flatpak'] else 'nein'} | usbmuxd: {'ja' if env['usbmuxd_socket'] else 'nein'}")
    missing = [name for name, entry in env["werkzeuge"].items() if not entry["vorhanden"]]
    if missing:
        lines.append(f"Fehlende Werkzeuge: {', '.join(missing)}")
    if not report["geraete"]:
        lines.append("Kein Gerät gefunden. iPhone/iPod touch per USB anschließen, entsperren und 'Vertrauen' antippen.")
    for dev in report["geraete"]:
        lines.append("")
        if dev["art"] == "ios":
            info = dev.get("info", {})
            lines.append(f"iOS-Gerät {dev['udid_kurz']}: {info.get('ProductType', '?')} mit iOS {info.get('ProductVersion', '?')}")
            lines.append(f"  Gekoppelt: {'ja' if dev['gekoppelt'] else 'nein'}" + (f" ({dev.get('kopplung_fehler')})" if not dev["gekoppelt"] else ""))
            itunes = dev.get("itunes_domain", {})
            if "DBVersion" in itunes:
                lines.append(f"  DBVersion: {itunes['DBVersion']}")
            head = dev.get("afc", {}).get("datenbank_kopf")
            if head:
                if head.get("gueltig"):
                    lines.append(
                        f"  Datenbank {head['datei']}: Verfahren {head.get('hashing_scheme', '?')}, "
                        f"hash58 {'ja' if head['hash58_vorhanden'] else 'nein'}, "
                        f"hash72 {'ja' if head['hash72_vorhanden'] else 'nein'}, "
                        f"hashAB {'ja' if head['hashAB_vorhanden'] else 'nein'}"
                    )
                else:
                    lines.append(f"  Datenbank {head.get('datei')}: nicht lesbar ({head.get('fehler', 'unbekanntes Format')})")
            lines.append(f"  Einordnung: {dev['einordnung']['hinweis']}")
            rt = dev.get("rustunes")
            if rt and rt.get("verfuegbar"):
                lines.append(f"  rustunes device check: Rückgabecode {rt.get('device_check_rc')}")
        else:
            sysinfo = dev.get("sysinfo", {})
            lines.append(f"iPod (Massenspeicher): Modell {sysinfo.get('ModelNumStr', '?')}, Dateisystem {dev['dateisystem']}")
            head = dev.get("datenbank_kopf")
            if head and head.get("gueltig"):
                lines.append(f"  iTunesDB: Verfahren {head.get('hashing_scheme', '?')}, hash58 {'ja' if head['hash58_vorhanden'] else 'nein'}")
    lines.append("")
    lines.append(f"Bericht gespeichert: {report.get('_ausgabe', '-')}")
    lines.append("Bitte den Bericht vor dem Teilen auf persönliche Daten prüfen, besonders Werkzeugausgaben.")
    return "\n".join(lines)


def build_report(with_rustunes: bool = True, atc_probe: bool = False) -> dict[str, Any]:
    report: dict[str, Any] = {"umgebung": probe_environment(), "geraete": []}
    udids, error = list_ios_udids()
    if error:
        report["ios_suche_fehler"] = error
    for udid in udids:
        report["geraete"].append(probe_ios_device(udid, with_rustunes, atc_probe))
    for mount in _candidate_mounts():
        report["geraete"].append(probe_classic_ipod(mount))
    return report


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="tunesync-device-probe", description="Liest Apple-Geräte nur lesend aus und erstellt einen Diagnosebericht.")
    parser.add_argument("--output", help="Pfad der JSON-Datei (Standard: ~/tunesync-geraetebericht-<Zeit>.json)")
    parser.add_argument("--no-rustunes", action="store_true", help="rustunes nicht befragen")
    parser.add_argument("--atc-probe", action="store_true", help="Startmeldungen des Syncdienstes über rustunes mitschneiden (10 s)")
    parser.add_argument("--json", action="store_true", help="Nur den JSON-Bericht auf stdout ausgeben")
    args = parser.parse_args(argv)

    report = build_report(with_rustunes=not args.no_rustunes, atc_probe=args.atc_probe)
    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    out_path = Path(args.output).expanduser() if args.output else Path.home() / f"tunesync-geraetebericht-{stamp}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(report, indent=2, ensure_ascii=False, default=str)
    out_path.write_text(payload, encoding="utf-8")
    report["_ausgabe"] = str(out_path)
    print(payload if args.json else summarize(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
