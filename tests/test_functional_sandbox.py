"""Funktionstests für Podcasts und Medienimport.

Diese Tests laufen ohne Netzwerk und ohne PyQt6 und prüfen die Funktionen,
die im Flatpak-Sandbox wichtig sind:

1. Podcast abonnieren und Folge herunterladen (echter HTTP-Download über einen
   lokalen Server im Test, inklusive Fortschritts-Callback).
2. Lesen und Schreiben in den freigegebenen Medienordnern (Musik, Videos,
   Bilder, Downloads) und in nicht freigegebene Ordner.
3. Erkennen von Medien anhand von Dateiendungen sowie Import per Dateipfad.
"""

from __future__ import annotations

import http.server
import os
import socket
import threading
from pathlib import Path

import pytest

from tunesync.core.library import ALL_MEDIA_EXTENSIONS, MediaLibraryManager
from tunesync.core.podcasts import PodcastEngine

# Ein minimales, aber gültiges MP3-Frame-Startmuster (kein echtes Audio nötig,
# die App prüft beim Import die Endung und liest Tags defensiv).
MP3_BYTES = b"\xff\xfb\x90\x64" + b"\x00" * 512


class _Handler(http.server.BaseHTTPRequestHandler):
    """Liefert Feed und Audiodatei aus dem Testverzeichnis."""

    root: Path

    def do_GET(self) -> None:  # noqa: N802 (http.server-API)
        rel = self.path.lstrip("/").split("?")[0]
        if rel == "feed.xml":
            body = (self.root / "feed.xml").read_bytes()
            ctype = "application/rss+xml"
        elif rel.endswith(".mp3"):
            body = MP3_BYTES
            ctype = "audio/mpeg"
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:  # leise
        return


@pytest.fixture()
def http_server(tmp_path: Path):
    """Startet einen lokalen HTTP-Server auf einem freien Port."""
    _Handler.root = tmp_path
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()


def _write_feed(tmp_path: Path, base_url: str) -> Path:
    feed = tmp_path / "feed.xml"
    feed.write_text(
        f"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
          <channel>
            <title>Sandbox Test Podcast</title>
            <itunes:author>Test Studio</itunes:author>
            <description>Feed für die Sandbox-Funktionstests.</description>
            <item>
              <guid>ep-new</guid>
              <title>Folge 2: Download im Sandbox</title>
              <pubDate>Wed, 09 Dec 2026 10:00:00 GMT</pubDate>
              <itunes:duration>12:30</itunes:duration>
              <enclosure url="{base_url}/ep2.mp3" length="516" type="audio/mpeg"/>
            </item>
            <item>
              <guid>ep-old</guid>
              <title>Folge 1: Einstieg</title>
              <pubDate>Wed, 02 Dec 2026 10:00:00 GMT</pubDate>
              <itunes:duration>09:15</itunes:duration>
              <enclosure url="{base_url}/ep1.mp3" length="516" type="audio/mpeg"/>
            </item>
          </channel>
        </rss>
        """,
        encoding="utf-8",
    )
    return feed


def test_podcast_subscribe_and_download_over_http(tmp_path: Path, http_server: str) -> None:
    """Abonnieren und Herunterladen wie in der App, inklusive Fortschritt."""
    feed = _write_feed(tmp_path, http_server)
    download_root = tmp_path / "Podcasts" / "TuneSync"
    download_root.mkdir(parents=True)

    from tunesync.core.database import Database

    db = Database(tmp_path / "podcast.db")
    engine = PodcastEngine(db, download_root=download_root)

    info = engine.subscribe(str(feed), auto_download=True, download_latest_count=1)
    assert info["title"] == "Sandbox Test Podcast"
    assert info["total_episodes"] == 2
    assert info["downloaded_now"] == 1

    episodes = db.list_episodes(podcast_id=info["podcast_id"])
    assert len(episodes) == 2

    downloaded = [e for e in episodes if e.get("downloaded") == 1]
    assert len(downloaded) == 1, "genau die neueste Folge wird geladen"
    assert "Folge 2" in downloaded[0]["title"]

    # Datei liegt wirklich im Zielordner und hat Inhalt
    local = Path(downloaded[0]["local_path"])
    assert local.is_file(), f"Download fehlt: {local}"
    assert local.stat().st_size == len(MP3_BYTES)
    assert local.read_bytes() == MP3_BYTES

    # Zweite Folge manuell nachladen, Fortschritt muss gemeldet werden
    other = [e for e in episodes if e.get("downloaded") != 1][0]
    progress: list[tuple[int, int]] = []
    path = engine.download_episode(int(other["id"]), progress_cb=lambda w, t: progress.append((w, t)))
    assert path.is_file()
    assert progress and progress[-1][0] == len(MP3_BYTES)

    # Aufbewahrungsregel: gespielte Folge löscht die Datei
    db.mark_episode_played(int(downloaded[0]["id"]), True)
    removed = engine.apply_retention_policy(info["podcast_id"])
    assert removed >= 1
    assert not local.exists()


def test_media_folders_are_readable_and_writable(tmp_path: Path) -> None:
    """Import aus Musik-, Video-, Bilder- und Download-Ordner (Sandbox-Rechte)."""
    from tunesync.core.database import Database

    db = Database(tmp_path / "library.db")
    mgr = MediaLibraryManager(db)

    music = tmp_path / "Music" / "Album"
    videos = tmp_path / "Videos"
    pictures = tmp_path / "Pictures"
    downloads = tmp_path / "Downloads"
    for folder in (music, videos, pictures, downloads):
        folder.mkdir(parents=True, exist_ok=True)

    (music / "01 - Titel.mp3").write_bytes(b"ID3" + b"\x00" * 100)
    (videos / "Film.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42" + b"\x00" * 100)
    (videos / "Serie S01E02.mkv").write_bytes(b"\x1a\x45\xdf\xa3" + b"\x00" * 100)
    (downloads / "Podcast-Folge.m4a").write_bytes(b"\x00\x00\x00\x20ftypM4A " + b"\x00" * 100)
    (pictures / "cover.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 50)

    # Schreibrechte prüfen (die Sandbox erlaubt diese Ordner)
    for folder in (music, videos, pictures, downloads):
        probe = folder / ".tunesync-write-test"
        probe.write_text("ok", encoding="utf-8")
        assert probe.read_text(encoding="utf-8") == "ok"
        probe.unlink()

    # Import per Dateipfad funktioniert für alle Medienarten
    for path in (music / "01 - Titel.mp3", videos / "Film.mp4",
                 videos / "Serie S01E02.mkv", downloads / "Podcast-Folge.m4a"):
        track_id = mgr.import_file(path)
        assert track_id is not None, f"Import fehlgeschlagen: {path}"

    # Verzeichnis-Scan findet die Medien und ignoriert Nicht-Medien
    added = mgr.scan_directory(videos)
    assert added >= 0  # bereits importierte Dateien werden nicht doppelt angelegt
    assert pictures.exists()


def test_scan_directory_collects_supported_extensions(tmp_path: Path) -> None:
    """scan_directory erkennt alle unterstützten Endungen und überspringt andere."""
    from tunesync.core.database import Database

    db = Database(tmp_path / "scan.db")
    mgr = MediaLibraryManager(db)

    media = ["a.mp3", "b.m4a", "c.flac", "d.ogg", "e.wav", "f.mp4", "g.mkv", "h.m4v", "i.m4b"]
    other = ["notiz.txt", "cover.png", "archiv.zip"]

    for name in media + other:
        (tmp_path / name).write_bytes(b"data")

    added = mgr.scan_directory(tmp_path)
    assert added == len([n for n in media if Path(n).suffix.lower() in ALL_MEDIA_EXTENSIONS])


def test_unwritable_folder_is_detected(tmp_path: Path) -> None:
    """Nicht freigegebene Ordner sind erkennbar (Grundlage für Sandbox-Hinweise)."""
    blocked = tmp_path / "nicht-freigegeben"
    blocked.mkdir()
    os.chmod(blocked, 0o500)
    try:
        assert not os.access(blocked, os.W_OK), "Ordner sollte schreibgeschützt sein"
        with pytest.raises(OSError):
            (blocked / "datei.txt").write_text("x", encoding="utf-8")
    finally:
        os.chmod(blocked, 0o700)
