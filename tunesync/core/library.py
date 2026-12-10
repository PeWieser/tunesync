"""Mediathek-Scanner, Cover-Art-Extraktor & Metadaten-Parser (MP3, M4A/AAC, FLAC, OGG, WAV, M4B, MP4) via Mutagen."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any, Callable, Optional

import mutagen

from .database import Database, default_data_dir

AUDIO_EXTENSIONS = {".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wav"}
AUDIOBOOK_EXTENSIONS = {".m4b"}
VIDEO_EXTENSIONS = {".mp4", ".m4v", ".mov"}
ALL_MEDIA_EXTENSIONS = AUDIO_EXTENSIONS | AUDIOBOOK_EXTENSIONS | VIDEO_EXTENSIONS


def _first_str(val: Any) -> str:
    if val is None:
        return ""
    if isinstance(val, (list, tuple)):
        return str(val[0]).strip() if val else ""
    return str(val).strip()


def _parse_int_prefix(val: str) -> int:
    if not val:
        return 0
    head = val.split("/")[0].split("-")[0].strip()
    digits = "".join(ch for ch in head if ch.isdigit())
    return int(digits) if digits else 0


def _artwork_cache_dir(custom_dir: Optional[Path] = None) -> Path:
    d = custom_dir if custom_dir else (default_data_dir() / "artwork_cache")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _extract_embedded_artwork(raw_file: Any, source_path: Path, cache_dir: Optional[Path] = None) -> str:
    """Extrahiert eingebettete Cover-Bilder (ID3 APIC, MP4 covr, FLAC pictures) oder cover.jpg im Ordner."""
    try:
        img_bytes: Optional[bytes] = None
        ext = ".jpg"

        if raw_file is not None:
            # FLAC Pictures
            if getattr(raw_file, "pictures", None):
                pic = raw_file.pictures[0]
                img_bytes = pic.data
                if "png" in (getattr(pic, "mime", "") or "").lower():
                    ext = ".png"
            # ID3 (MP3) APIC Frames oder MP4 'covr'
            elif getattr(raw_file, "tags", None) is not None:
                tags = raw_file.tags
                if hasattr(tags, "getall"):
                    apics = tags.getall("APIC")
                    if apics:
                        img_bytes = apics[0].data
                        if "png" in (getattr(apics[0], "mime", "") or "").lower():
                            ext = ".png"
                elif isinstance(tags, dict) or hasattr(tags, "get"):
                    covr = tags.get("covr")
                    if covr:
                        first_cov = covr[0]
                        img_bytes = bytes(first_cov)

        if img_bytes:
            digest = hashlib.sha1(img_bytes[:8192] + str(len(img_bytes)).encode()).hexdigest()[:20]
            out_file = _artwork_cache_dir(cache_dir) / f"cov_{digest}{ext}"
            if not out_file.exists():
                out_file.write_bytes(img_bytes)
            return str(out_file)

        # Fallback: cover.jpg / folder.jpg im selben Album-Ordner
        for candidate in ("cover.jpg", "cover.png", "folder.jpg", "folder.png", "Cover.jpg"):
            cand_p = source_path.parent / candidate
            if cand_p.is_file():
                return str(cand_p)
    except Exception:
        pass
    return ""


def extract_media_metadata(file_path: Path | str, artwork_dir: Optional[Path] = None) -> dict[str, Any]:
    """Liest ID3 / MP4 / Vorbis Tags + Album-Artwork aus einer Mediendatei."""
    p = Path(file_path).resolve()
    ext = p.suffix.lower()
    if ext in AUDIOBOOK_EXTENSIONS:
        kind = "audiobook"
    elif ext in VIDEO_EXTENSIONS:
        kind = "video"
    else:
        kind = "music"

    meta: dict[str, Any] = {
        "file_path": str(p),
        "title": p.stem,
        "artist": "Unbekannter Künstler",
        "album": "Unbekanntes Album",
        "album_artist": "",
        "genre": "",
        "track_number": 0,
        "year": 0,
        "duration_sec": 0.0,
        "bitrate_kbps": 0,
        "file_size": p.stat().st_size if p.exists() else 0,
        "media_kind": kind,
        "artwork_path": "",
    }

    try:
        easy = mutagen.File(str(p), easy=True)
        raw = mutagen.File(str(p), easy=False)
        if raw and getattr(raw, "info", None):
            info = raw.info
            meta["duration_sec"] = float(getattr(info, "length", 0.0) or 0.0)
            br = getattr(info, "bitrate", 0) or 0
            meta["bitrate_kbps"] = int(br / 1000) if br > 1000 else int(br)

        if easy and easy.tags:
            tags = easy.tags
            title = _first_str(tags.get("title"))
            artist = _first_str(tags.get("artist"))
            album = _first_str(tags.get("album"))
            album_artist = _first_str(tags.get("albumartist"))
            genre = _first_str(tags.get("genre"))
            track_nr = _parse_int_prefix(_first_str(tags.get("tracknumber")))
            year = _parse_int_prefix(_first_str(tags.get("date") or tags.get("year")))

            if title:
                meta["title"] = title
            if artist:
                meta["artist"] = artist
            if album:
                meta["album"] = album
            if album_artist:
                meta["album_artist"] = album_artist
            if genre:
                meta["genre"] = genre
                if "audiobook" in genre.lower() or "hörbuch" in genre.lower():
                    meta["media_kind"] = "audiobook"
            meta["track_number"] = track_nr
            meta["year"] = year

        meta["artwork_path"] = _extract_embedded_artwork(raw, p, artwork_dir)
    except Exception:
        pass

    return meta


class MediaLibraryManager:
    """Verwaltet das Scannen von Musikordnern, Einzelimport und M3U-Playlist-Export."""

    def __init__(self, db: Database, artwork_dir: Optional[Path] = None) -> None:
        self.db = db
        self.artwork_dir = artwork_dir

    def import_file(self, file_path: Path | str) -> Optional[int]:
        p = Path(file_path)
        if not p.is_file() or p.suffix.lower() not in ALL_MEDIA_EXTENSIONS:
            return None
        meta = extract_media_metadata(p, self.artwork_dir)
        return self.db.upsert_track(meta)

    def scan_directory(
        self,
        directory: Path | str,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
    ) -> int:
        root = Path(directory)
        if not root.exists():
            return 0

        candidates: list[Path] = []
        for dirpath, _, filenames in os.walk(root):
            for fn in filenames:
                p = Path(dirpath) / fn
                if p.suffix.lower() in ALL_MEDIA_EXTENSIONS:
                    candidates.append(p)

        imported = 0
        total = len(candidates)
        for idx, file_path in enumerate(candidates, start=1):
            if progress_cb:
                progress_cb(idx, total, file_path.name)
            tid = self.import_file(file_path)
            if tid is not None:
                imported += 1
        return imported

    @staticmethod
    def export_m3u_playlist(playlist_name: str, tracks: list[dict[str, Any]], dest_file: Path, relative_prefix: str = "../Music") -> Path:
        """Schreibt eine kompatible .m3u8 Playlist (z. B. für VLC / foobar2000 auf iOS)."""
        dest_file.parent.mkdir(parents=True, exist_ok=True)
        lines = ["#EXTM3U", f"#PLAYLIST:{playlist_name}"]
        for t in tracks:
            dur = int(round(float(t.get("duration_sec") or 0)))
            artist = t.get("artist") or "Unknown"
            title = t.get("title") or Path(t["file_path"]).stem
            src_name = Path(t["file_path"]).name
            safe_artist = "".join(c if c not in '/\\:*?"<>|' else "_" for c in artist).strip() or "Unknown"
            safe_album = "".join(c if c not in '/\\:*?"<>|' else "_" for c in (t.get("album") or "Unknown")).strip() or "Unknown"
            rel_path = f"{relative_prefix}/{safe_artist}/{safe_album}/{src_name}"
            lines.append(f"#EXTINF:{dur},{artist} - {title}")
            lines.append(rel_path)
        dest_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return dest_file
