"""Einstiegspunkt der nativen Linux-Desktop-Anwendung TuneSync."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication

from .core.database import Database
from .ui.main_window import TuneSyncMainWindow


APP_ID = "io.github.PeWieser.TuneSync"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="tunesync",
        description="TuneSync Linux — iTunes-inspirierte Medienverwaltung, Podcast-Client & Apple-Geräte-Sync",
    )
    parser.add_argument("--db", help="Optionaler Pfad zur SQLite-Datenbank", default=None)
    parser.add_argument(
        "--demo-device",
        action="store_true",
        help="Blendet ein simuliertes iPhone ein, falls kein echtes USB-Gerät angesteckt ist",
    )
    args = parser.parse_args(argv)

    app = QApplication(sys.argv)
    app.setApplicationName("TuneSync")
    app.setOrganizationName("PeWieser")
    app.setDesktopFileName(APP_ID)

    # Prefer the installed Hicolor icon (the same ID used by the desktop entry),
    # with a source-tree fallback for `python -m tunesync.main` during development.
    app_icon = QIcon.fromTheme(APP_ID)
    source_icon = Path(__file__).resolve().parents[1] / "assets" / "tunesync.svg"
    if app_icon.isNull() and source_icon.is_file():
        app_icon = QIcon(str(source_icon))
    if not app_icon.isNull():
        app.setWindowIcon(app_icon)

    db = Database(args.db) if args.db else Database()
    win = TuneSyncMainWindow(db=db, enable_demo_device=args.demo_device)
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
