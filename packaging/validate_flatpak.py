#!/usr/bin/env python3
"""Prüft Manifest, AppStream-Metainfo und Desktop-Datei vor einem Flathub-PR.

Das ist eine schnelle lokale Vorprüfung ohne Flathub-Toolchain. Die
verbindliche Prüfung macht `flatpak-builder-lint` in der CI
(siehe .github/workflows/flatpak.yml).

Aufruf:  python3 packaging/validate_flatpak.py
"""

from __future__ import annotations

import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
APP_ID = "io.github.PeWieser.TuneSync"

ALLOWED_METADATA_LICENSES = {"CC0-1.0", "CC-BY-3.0", "CC-BY-SA-3.0", "FSFAP", "MIT", "0BSD"}
MAIN_CATEGORIES = {"AudioVideo", "Audio", "Video", "Development", "Education", "Game",
                   "Graphics", "Network", "Office", "Science", "Settings", "System", "Utility"}
FLATHUB_FORBIDDEN_FILESYSTEMS = {"host", "home", "~/"}

errors: list[str] = []
warnings: list[str] = []


def err(msg: str) -> None:
    errors.append(msg)


def warn(msg: str) -> None:
    warnings.append(msg)


def check_manifest() -> None:
    path = ROOT / f"{APP_ID}.json"
    if not path.is_file():
        err(f"Manifest fehlt: {path.name}")
        return
    try:
        m = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        err(f"Manifest ist kein gültiges JSON: {exc}")
        return

    if m.get("id", m.get("app-id")) != APP_ID:
        err(f"Manifest-ID ist nicht {APP_ID}")
    if m.get("command") != "tunesync":
        err("command muss 'tunesync' sein")
    if m.get("runtime") != "org.kde.Platform":
        err("Runtime sollte org.kde.Platform sein")
    if not m.get("runtime-version"):
        err("runtime-version fehlt")

    args = m.get("finish-args", [])
    for arg in args:
        fs = arg.split("=", 1)[1] if "=" in arg else ""
        if arg.startswith("--filesystem=") and fs in FLATHUB_FORBIDDEN_FILESYSTEMS:
            err(f"Flathub lehnt breite Dateisystemzugriffe ab: {arg}")
        if arg in ("--socket=x11", "--share=network") and arg == "--socket=x11":
            warn("--socket=x11 statt --socket=fallback-x11")

    if m.get("build-options", {}).get("env", {}).get("BASEAPP_REMOVE_WEBENGINE") != "1":
        warn("BASEAPP_REMOVE_WEBENGINE=1 setzen, wenn QtWebEngine ungenutzt ist")

    def walk(modules: list) -> None:
        for mod in modules:
            if isinstance(mod, str):
                sub = ROOT / mod
                if not sub.is_file():
                    err(f"Referenziertes Modul fehlt: {mod}")
                continue
            for src in mod.get("sources", []):
                if src.get("type") in {"archive", "file", "git"} and not src.get("sha256") and src.get("type") != "git":
                    err(f"{mod.get('name')}: Quelle ohne sha256 ({src.get('url', src.get('path'))})")
                if src.get("type") == "git" and not src.get("commit"):
                    err(f"{mod.get('name')}: git-Quelle ohne commit")
                if src.get("type") == "dir" and mod.get("name") != "tunesync":
                    warn(f"{mod.get('name')}: 'dir'-Quelle ist nur lokal sinnvoll")
            walk(mod.get("modules", []))

    walk(m.get("modules", []))

    deps = ROOT / "flatpak" / "python3-dependencies.json"
    if not deps.is_file():
        err("flatpak/python3-dependencies.json fehlt")
        return
    pydeps = json.loads(deps.read_text(encoding="utf-8"))
    for src in pydeps.get("sources", []):
        if len(src.get("sha256", "")) != 64:
            err(f"Ungültiger SHA256 für {src.get('url')}")
        if not src.get("url", "").startswith("https://"):
            err(f"Quelle ohne HTTPS: {src.get('url')}")
    if any("pip download" in c or "pip install --upgrade" in c for c in pydeps.get("build-commands", [])):
        err("Keine Netzwerk-Downloads in den Python-Buildbefehlen (Flathub-Regel)")


def check_metainfo() -> None:
    path = ROOT / "flatpak" / f"{APP_ID}.metainfo.xml"
    if not path.is_file():
        err(f"Metainfo fehlt: {path.name}")
        return
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as exc:
        err(f"Metainfo ist kein gültiges XML: {exc}")
        return

    if root.tag != "component":
        err("Wurzelelement muss <component> sein")
    if root.get("type") != "desktop-application":
        err("component type muss 'desktop-application' sein")
    if root.findtext("id") != APP_ID:
        err(f"Metainfo-ID ist nicht {APP_ID}")
    if root.findtext("launchable") != f"{APP_ID}.desktop":
        err("launchable muss auf die Desktop-Datei zeigen")

    summary = (root.findtext("summary") or "").strip()
    if not summary:
        err("summary fehlt")
    elif summary.endswith("."):
        warn("summary sollte nicht mit einem Punkt enden")
    elif len(summary) > 100:
        warn(f"summary ist sehr lang ({len(summary)} Zeichen)")

    meta_license = root.findtext("metadata_license")
    if meta_license not in ALLOWED_METADATA_LICENSES:
        err(f"metadata_license '{meta_license}' ist für AppStream ungeeignet")
    if not root.findtext("project_license"):
        err("project_license fehlt")
    if root.find("developer") is None:
        warn("developer-Element fehlt (AppStream 1.0 empfiehlt es)")
    elif root.find("developer").get("id") != "io.github.pewieser":
        warn("developer id sollte io.github.pewieser sein")
    if root.find("content_rating") is None:
        err("content_rating (OARS) fehlt")

    desc = root.find("description")
    if desc is None or desc.find("p") is None:
        err("description mit mindestens einem <p> fehlt")

    shots = root.findall(".//screenshot")
    if not shots:
        err("Mindestens ein <screenshot> ist für Flathub nötig")
    for shot in shots:
        img = shot.find("image")
        if img is None or not (img.text or "").startswith("https://"):
            err("Screenshots brauchen eine HTTPS-<image>-URL")
        if shot.find("caption") is None:
            warn("Screenshot ohne <caption>")

    releases = root.findall(".//release")
    if not releases:
        err("<releases> mit mindestens einem <release> fehlt")
    for rel in releases:
        if not re.fullmatch(r"\d+(\.\d+)*", rel.get("version", "")):
            err(f"Ungültige Release-Version: {rel.get('version')}")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", rel.get("date", "")):
            err(f"Ungültiges Release-Datum: {rel.get('date')}")

    urls = {u.get("type") for u in root.findall("url")}
    if "homepage" not in urls:
        warn("<url type='homepage'> fehlt")


def check_desktop() -> None:
    path = ROOT / "flatpak" / f"{APP_ID}.desktop"
    if not path.is_file():
        err(f"Desktop-Datei fehlt: {path.name}")
        return
    text = path.read_text(encoding="utf-8")
    required = {"Type": "Application", "Name": "TuneSync", "Exec": "tunesync",
                "Icon": APP_ID, "Categories": None, "StartupWMClass": "TuneSync"}
    for key, want in required.items():
        match = re.search(rf"^{key}=(.*)$", text, re.MULTILINE)
        if not match:
            err(f"Desktop-Datei: {key} fehlt")
            continue
        if want is not None and match.group(1).strip() != want:
            err(f"Desktop-Datei: {key} ist '{match.group(1)}', erwartet '{want}'")
    cats = re.search(r"^Categories=(.*)$", text, re.MULTILINE)
    if cats:
        main = cats.group(1).split(";")[0]
        if main not in MAIN_CATEGORIES:
            err(f"Erste Kategorie muss eine Hauptkategorie sein, nicht '{main}'")


def check_files() -> None:
    for name in (f"{APP_ID}.svg", f"{APP_ID}.desktop", f"{APP_ID}.metainfo.xml"):
        if not (ROOT / "flatpak" / name).is_file():
            err(f"Datei fehlt: flatpak/{name}")
    if not (ROOT / "LICENSE").is_file():
        err("LICENSE fehlt")
    svg = ROOT / "flatpak" / f"{APP_ID}.svg"
    if svg.is_file() and not svg.read_text(encoding="utf-8").lstrip().startswith("<svg"):
        err("Icon ist kein SVG")


def main() -> int:
    check_manifest()
    check_metainfo()
    check_desktop()
    check_files()

    for w in warnings:
        print(f"WARNUNG: {w}")
    for e in errors:
        print(f"FEHLER:  {e}")
    print()
    if errors:
        print(f"{len(errors)} Fehler, {len(warnings)} Warnungen")
        return 1
    print(f"Alles in Ordnung ({len(warnings)} Warnungen).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
