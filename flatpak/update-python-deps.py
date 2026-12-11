#!/usr/bin/env python3
"""Erzeugt flatpak/python3-dependencies.json ohne Netzzugriff beim Build.

Das Manifest fuer Flathub darf keine `pip download`-Schritte enthalten: alle
Quellen muessen als gepinnte Dateien mit SHA256 im Manifest stehen. Dieses
Skript loest die Laufzeitabhaengigkeiten aus pyproject.toml auf, laedt die
passenden Wheels und schreibt die Quellenliste neu.

Aufruf:  python3 flatpak/update-python-deps.py
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import urllib.request
from pathlib import Path

PACKAGES = [
    # (Name auf PyPI, Importname) - sgmllib3k wird von feedparser benoetigt
    ("sgmllib3k", "sgmllib"),
    ("feedparser", "feedparser"),
    ("mutagen", "mutagen"),
    ("certifi", "certifi"),
    ("charset-normalizer", "charset_normalizer"),
    ("idna", "idna"),
    ("urllib3", "urllib3"),
    ("requests", "requests"),
]

OUT = Path(__file__).resolve().parent / "python3-dependencies.json"


def fetch_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=60) as resp:
        return json.load(resp)


def wheel_for(name: str) -> dict:
    data = fetch_json(f"https://pypi.org/pypi/{name}/json")
    version = data["info"]["version"]
    candidates = [
        f
        for f in data["releases"][version]
        if f["filename"].endswith((".whl", ".tar.gz")) and not f["filename"].endswith(".egg")
    ]
    # Bevorzuge reine Python-Wheels, damit ein Manifest fuer alle Architekturen gilt.
    pure = [f for f in candidates if f["filename"].endswith("-none-any.whl")]
    chosen = (pure or candidates)[0]
    return {"version": version, "url": chosen["url"], "sha256": chosen["digests"]["sha256"],
            "filename": chosen["filename"]}


def main() -> int:
    sources = []
    for name, _import in PACKAGES:
        info = wheel_for(name)
        print(f"{name:20} {info['version']:12} {info['filename']}")
        sources.append({"type": "file", "url": info["url"], "sha256": info["sha256"]})

    manifest = {
        "name": "python3-dependencies",
        "buildsystem": "simple",
        "build-commands": [
            "pip3 install --verbose --exists-action=i --no-index "
            '--find-links="file://${PWD}" --prefix=${FLATPAK_DEST} --no-build-isolation '
            + " ".join(name for name, _ in PACKAGES)
        ],
        "sources": sources,
    }
    OUT.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"\n{OUT} geschrieben ({len(sources)} Quellen).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
