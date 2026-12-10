"""Mediathek-Scanner, Cover-Art-Extraktor, Metadaten-Editor (Strg+I), CD-Ripper & Audio-Transcoder via Mutagen/FFmpeg."""

from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable, Optional

import mutagen
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, COMM, ID3, TALB, TCON, TDRC, TIT2, TPE1, TPE2, TRCK, USLT
from mutagen.mp4 import MP4, MP4Cover

from .database import Database, default_data_dir

AUDIO_EXTENSIONS = {".mp3", ".m4a", ".aac", ".flac", ".ogg", ".opus", ".wav"}
AUDIOBOOK_EXTENSIONS = {".m4b"}
VIDEO_EXTENSIONS = {".mp4", ".m4v", ".mov", ".mkv", ".avi", ".webm"}
ALL_MEDIA_EXTENSIONS = AUDIO_EXTENSIONS | AUDIOBOOK_EXTENSIONS | VIDEO_EXTENSIONS

# Formate, die klassische iPods / Standard-Apple-Parser nicht direkt mögen und bei Bedarf per FFmpeg konvertiert werden
TRANSCODE_SOURCE_EXTENSIONS = {".flac", ".ogg", ".opus", ".wav"}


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
            if getattr(raw_file, "pictures", None):
                pic = raw_file.pictures[0]
                img_bytes = pic.data
                if "png" in (getattr(pic, "mime", "") or "").lower():
                    ext = ".png"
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

        for candidate in ("cover.jpg", "cover.png", "folder.jpg", "folder.png", "Cover.jpg"):
            cand_p = source_path.parent / candidate
            if cand_p.is_file():
                return str(cand_p)
    except Exception:
        pass
    return ""


def _extract_lyrics_and_comment(raw_file: Any) -> tuple[str, str]:
    """Liest Liedtext (USLT / ©lyr / LYRICS) und Kommentar (COMM / ©cmt / COMMENT) aus."""
    lyrics = ""
    comment = ""
    try:
        if raw_file is None or getattr(raw_file, "tags", None) is None:
            return "", ""
        tags = raw_file.tags
        # ID3
        if hasattr(tags, "getall"):
            uslts = tags.getall("USLT")
            if uslts:
                lyrics = str(getattr(uslts[0], "text", "") or "").strip()
            comms = tags.getall("COMM")
            if comms:
                txts = getattr(comms[0], "text", [])
                comment = _first_str(txts)
        # MP4 / M4A / M4B
        elif isinstance(raw_file, MP4):
            lyrics = _first_str(tags.get("\xa9lyr"))
            comment = _first_str(tags.get("\xa9cmt"))
        # Vorbis / FLAC / OGG
        elif hasattr(tags, "get"):
            lyrics = _first_str(tags.get("lyrics") or tags.get("unsyncedlyrics"))
            comment = _first_str(tags.get("comment") or tags.get("description"))
    except Exception:
        pass
    return lyrics, comment


def extract_media_metadata(file_path: Path | str, artwork_dir: Optional[Path] = None) -> dict[str, Any]:
    """Liest ID3 / MP4 / Vorbis Tags + Liedtext + Album-Artwork aus einer Mediendatei."""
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
        "artist": "Unbekannter Künstler" if kind != "video" else "",
        "album": "Unbekanntes Album" if kind != "video" else "",
        "album_artist": "",
        "genre": "",
        "track_number": 0,
        "year": 0,
        "duration_sec": 0.0,
        "bitrate_kbps": 0,
        "file_size": p.stat().st_size if p.exists() else 0,
        "media_kind": kind,
        "artwork_path": "",
        "lyrics": "",
        "comment": "",
        "show_name": "",
        "season_number": 0,
        "episode_number": 0,
        "episode_id": "",
    }

    try:
        try:
            easy = mutagen.File(str(p), easy=True)
        except Exception:
            easy = None
        try:
            raw = mutagen.File(str(p), easy=False)
        except Exception:
            raw = None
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
        elif p.suffix.lower() == ".mp3":
            # Fallback: Direkte ID3v2-Tag-Prüfung (funktioniert auch bei kurzen/headerlosen Test-MP3-Dateien)
            try:
                id3 = ID3(str(p))
                if id3.get("TIT2"):
                    meta["title"] = _first_str(id3["TIT2"].text)
                if id3.get("TPE1"):
                    meta["artist"] = _first_str(id3["TPE1"].text)
                if id3.get("TALB"):
                    meta["album"] = _first_str(id3["TALB"].text)
                if id3.get("TPE2"):
                    meta["album_artist"] = _first_str(id3["TPE2"].text)
                if id3.get("TCON"):
                    meta["genre"] = _first_str(id3["TCON"].text)
                if id3.get("TRCK"):
                    meta["track_number"] = _parse_int_prefix(_first_str(id3["TRCK"].text))
                if id3.get("TDRC"):
                    meta["year"] = _parse_int_prefix(_first_str(id3["TDRC"].text))
                raw = raw or type("_ID3Holder", (), {"tags": id3, "pictures": None})()
            except Exception:
                pass

        meta["artwork_path"] = _extract_embedded_artwork(raw, p, artwork_dir)
        lyr, cmt = _extract_lyrics_and_comment(raw)
        meta["lyrics"] = lyr
        meta["comment"] = cmt

        # TV-/Film-Metadaten (MP4 tvsh/tvsn/tves/tven/desc oder FFprobe für MKV/MOV/AVI/MP4)
        if isinstance(raw, MP4) and raw.tags:
            t = raw.tags
            if t.get("tvsh"):
                meta["show_name"] = _first_str(t.get("tvsh"))
            if t.get("tvsn"):
                meta["season_number"] = int(t["tvsn"][0]) if t["tvsn"] else 0
            if t.get("tves"):
                meta["episode_number"] = int(t["tves"][0]) if t["tves"] else 0
            if t.get("tven"):
                meta["episode_id"] = _first_str(t.get("tven"))
            if not meta["lyrics"] and (t.get("desc") or t.get("ldes")):
                meta["lyrics"] = _first_str(t.get("ldes") or t.get("desc"))

        if kind == "video":
            _enrich_video_via_ffprobe_and_filename(p, meta)
    except Exception:
        pass

    return meta


def _enrich_video_via_ffprobe_and_filename(p: Path, meta: dict[str, Any]) -> None:
    """Liest FFprobe-Container-Tags (wie PeWieser/videometaeditor) und ergänzt fehlende Werte aus dem Dateinamen."""
    import json as _json
    from .metadata_fetcher import guess_video_info_from_filename

    ffprobe = shutil.which("ffprobe")
    if ffprobe and p.is_file():
        try:
            proc = subprocess.run(
                [ffprobe, "-v", "quiet", "-print_format", "json", "-show_format", str(p)],
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout:
                fmt = (_json.loads(proc.stdout) or {}).get("format") or {}
                if not meta["duration_sec"] and fmt.get("duration"):
                    meta["duration_sec"] = float(fmt["duration"])
                if not meta["bitrate_kbps"] and fmt.get("bit_rate"):
                    meta["bitrate_kbps"] = int(int(fmt["bit_rate"]) / 1000)
                ftags = {str(k).lower(): str(v) for k, v in (fmt.get("tags") or {}).items()}
                if ftags.get("title") and meta["title"] == p.stem:
                    meta["title"] = ftags["title"]
                if ftags.get("artist") and not meta["artist"]:
                    meta["artist"] = ftags["artist"]
                if ftags.get("genre") and not meta["genre"]:
                    meta["genre"] = ftags["genre"]
                if ftags.get("date") and not meta["year"]:
                    meta["year"] = _parse_int_prefix(ftags["date"])
                if (ftags.get("synopsis") or ftags.get("description")) and not meta["lyrics"]:
                    meta["lyrics"] = ftags.get("synopsis") or ftags.get("description") or ""
                if ftags.get("comment") and not meta["comment"]:
                    meta["comment"] = ftags["comment"]
                if ftags.get("show") and not meta["show_name"]:
                    meta["show_name"] = ftags["show"]
                if ftags.get("season_number") and not meta["season_number"]:
                    meta["season_number"] = _parse_int_prefix(ftags["season_number"])
                if ftags.get("episode_sort") and not meta["episode_number"]:
                    meta["episode_number"] = _parse_int_prefix(ftags["episode_sort"])
                if ftags.get("episode_id") and not meta["episode_id"]:
                    meta["episode_id"] = ftags["episode_id"]
        except Exception:
            pass

    guess = guess_video_info_from_filename(p)
    if meta["title"] == p.stem and guess.get("title"):
        meta["title"] = guess["title"]
    if not meta["year"] and guess.get("year"):
        meta["year"] = int(guess["year"])
    if not meta["show_name"] and guess.get("show_name"):
        meta["show_name"] = str(guess["show_name"])
    if not meta["season_number"] and guess.get("season_number"):
        meta["season_number"] = int(guess["season_number"])
    if not meta["episode_number"] and guess.get("episode_number"):
        meta["episode_number"] = int(guess["episode_number"])
    if not meta["episode_id"] and guess.get("episode_id"):
        meta["episode_id"] = str(guess["episode_id"])
    if meta["show_name"] and not meta["album"]:
        meta["album"] = (
            f"{meta['show_name']} · S{meta['season_number']:02d}"
            if meta["season_number"] > 0
            else meta["show_name"]
        )
    if meta["show_name"] and not meta["artist"]:
        meta["artist"] = meta["show_name"]


def write_media_metadata(
    file_path: Path | str,
    fields: dict[str, Any],
    new_cover_path: Optional[Path | str] = None,
) -> bool:
    """Schreibt geänderte Metadaten (Strg+I Dialog) inkl. Cover-Art & Liedtext direkt in MP3/M4A/FLAC/OGG zurück."""
    p = Path(file_path)
    if not p.is_file():
        return False

    ext = p.suffix.lower()
    cover_bytes: Optional[bytes] = None
    cover_mime = "image/jpeg"
    if new_cover_path:
        cp = Path(new_cover_path)
        if cp.is_file():
            cover_bytes = cp.read_bytes()
            if cp.suffix.lower() == ".png":
                cover_mime = "image/png"

    title = str(fields.get("title", "")).strip()
    artist = str(fields.get("artist", "")).strip()
    album = str(fields.get("album", "")).strip()
    album_artist = str(fields.get("album_artist", "")).strip()
    genre = str(fields.get("genre", "")).strip()
    track_no = int(fields.get("track_number") or 0)
    year = int(fields.get("year") or 0)
    lyrics = str(fields.get("lyrics", "")).strip()
    comment = str(fields.get("comment", "")).strip()
    show_name = str(fields.get("show_name", "")).strip()
    season_no = int(fields.get("season_number") or 0)
    episode_no = int(fields.get("episode_number") or 0)
    episode_id = str(fields.get("episode_id", "")).strip()
    media_kind = str(fields.get("media_kind", "")).strip()

    try:
        if ext == ".mp3":
            try:
                tags = ID3(str(p))
            except Exception:
                tags = ID3()
            tags.delall("TIT2")
            tags.delall("TPE1")
            tags.delall("TALB")
            tags.delall("TPE2")
            tags.delall("TCON")
            tags.delall("TRCK")
            tags.delall("TDRC")
            tags.delall("USLT")
            tags.delall("COMM")
            if title:
                tags.add(TIT2(encoding=3, text=[title]))
            if artist:
                tags.add(TPE1(encoding=3, text=[artist]))
            if album:
                tags.add(TALB(encoding=3, text=[album]))
            if album_artist:
                tags.add(TPE2(encoding=3, text=[album_artist]))
            if genre:
                tags.add(TCON(encoding=3, text=[genre]))
            if track_no > 0:
                tags.add(TRCK(encoding=3, text=[str(track_no)]))
            if year > 0:
                tags.add(TDRC(encoding=3, text=[str(year)]))
            if lyrics:
                tags.add(USLT(encoding=3, lang="deu", desc="", text=lyrics))
            if comment:
                tags.add(COMM(encoding=3, lang="deu", desc="", text=[comment]))
            if cover_bytes:
                tags.delall("APIC")
                tags.add(APIC(encoding=3, mime=cover_mime, type=3, desc="Cover", data=cover_bytes))
            tags.save(str(p))
            return True

        if ext in {".m4a", ".m4b", ".mp4", ".m4v"}:
            try:
                mp4 = MP4(str(p))
                if mp4.tags is None:
                    mp4.add_tags()
                t = mp4.tags
                if title:
                    t["\xa9nam"] = [title]
                if artist:
                    t["\xa9ART"] = [artist]
                if album:
                    t["\xa9alb"] = [album]
                if album_artist:
                    t["aART"] = [album_artist]
                if genre:
                    t["\xa9gen"] = [genre]
                if track_no > 0:
                    t["trkn"] = [(track_no, 0)]
                if year > 0:
                    t["\xa9day"] = [str(year)]
                if lyrics:
                    t["\xa9lyr"] = [lyrics]
                    if media_kind == "video" or ext in {".mp4", ".m4v"}:
                        t["desc"] = [lyrics[:255]]
                        t["ldes"] = [lyrics]
                if comment:
                    t["\xa9cmt"] = [comment]
                if show_name:
                    t["tvsh"] = [show_name]
                if season_no > 0:
                    t["tvsn"] = [season_no]
                if episode_no > 0:
                    t["tves"] = [episode_no]
                if episode_id:
                    t["tven"] = [episode_id]
                if media_kind == "video" or ext in {".mp4", ".m4v"}:
                    # Apple-stik Media Kind: 10 = TV Show, 9 = Movie
                    t["stik"] = [10 if (show_name or season_no > 0) else 9]
                elif media_kind == "audiobook" or ext == ".m4b":
                    t["stik"] = [2]
                if cover_bytes:
                    img_fmt = MP4Cover.FORMAT_PNG if cover_mime == "image/png" else MP4Cover.FORMAT_JPEG
                    t["covr"] = [MP4Cover(cover_bytes, imageformat=img_fmt)]
                mp4.save()
                return True
            except Exception:
                # Fallback auf verlustfreies FFmpeg-Remuxing (wie PeWieser/videometaeditor)
                return write_video_metadata_ffmpeg(p, fields, new_cover_path)

        if ext in {".mkv", ".mov", ".avi", ".webm"}:
            return write_video_metadata_ffmpeg(p, fields, new_cover_path)

        if ext == ".flac":
            fl = FLAC(str(p))
            fl["title"] = [title] if title else []
            fl["artist"] = [artist] if artist else []
            fl["album"] = [album] if album else []
            fl["albumartist"] = [album_artist] if album_artist else []
            fl["genre"] = [genre] if genre else []
            fl["tracknumber"] = [str(track_no)] if track_no > 0 else []
            fl["date"] = [str(year)] if year > 0 else []
            fl["lyrics"] = [lyrics] if lyrics else []
            fl["comment"] = [comment] if comment else []
            if cover_bytes:
                fl.clear_pictures()
                pic = Picture()
                pic.type = 3
                pic.mime = cover_mime
                pic.desc = "Front Cover"
                pic.data = cover_bytes
                fl.add_picture(pic)
            fl.save()
            return True

        easy = mutagen.File(str(p), easy=True)
        if easy is not None:
            if easy.tags is None:
                easy.add_tags()
            if title:
                easy.tags["title"] = [title]
            if artist:
                easy.tags["artist"] = [artist]
            if album:
                easy.tags["album"] = [album]
            if genre:
                easy.tags["genre"] = [genre]
            if track_no > 0:
                easy.tags["tracknumber"] = [str(track_no)]
            if year > 0:
                easy.tags["date"] = [str(year)]
            easy.save()
            return True
    except Exception:
        return False
    return False


def write_video_metadata_ffmpeg(
    file_path: Path | str,
    fields: dict[str, Any],
    new_cover_path: Optional[Path | str] = None,
) -> bool:
    """
    Verlustfreies FFmpeg-Metadaten-Remuxing nach Vorbild von PeWieser/videometaeditor:
    Schreibt nur nicht-leere Metadatenfelder (`title`, `artist`, `genre`, `date`, `synopsis`,
    `description`, `comment`, `show`, `season_number`, `episode_sort`, `episode_id`) und bettet
    bei MP4/MOV/MKV optional das Poster als `attached_pic` / Anhang ein.
    """
    p = Path(file_path)
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin or not p.is_file():
        return False

    ext = p.suffix.lower()
    tmp_out = p.with_name(f".{p.stem}.tunesync_meta{ext}")

    cmd: list[str] = [ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error", "-i", str(p)]
    has_cover = bool(new_cover_path and Path(new_cover_path).is_file())

    if has_cover and ext in {".mp4", ".m4v", ".mov"}:
        cmd += ["-i", str(new_cover_path), "-map", "0:v:0?", "-map", "0:a?", "-map", "0:s?", "-map", "1:v:0"]
        cmd += ["-c", "copy", "-disposition:v:1", "attached_pic"]
    elif has_cover and ext == ".mkv":
        mime = "image/png" if str(new_cover_path).lower().endswith(".png") else "image/jpeg"
        cmd += [
            "-map", "0",
            "-c", "copy",
            "-attach", str(new_cover_path),
            "-metadata:s:t", f"mimetype={mime}",
            "-metadata:s:t", f"filename=cover{Path(str(new_cover_path)).suffix.lower()}",
        ]
    else:
        cmd += ["-map", "0", "-c", "copy"]

    cmd += ["-map_metadata", "0"]

    meta_pairs = {
        "title": str(fields.get("title") or "").strip(),
        "artist": str(fields.get("artist") or "").strip(),
        "album": str(fields.get("album") or "").strip(),
        "genre": str(fields.get("genre") or "").strip(),
        "date": str(int(fields.get("year") or 0)) if int(fields.get("year") or 0) > 0 else "",
        "description": str(fields.get("lyrics") or "").strip(),
        "synopsis": str(fields.get("lyrics") or "").strip(),
        "comment": str(fields.get("comment") or "").strip(),
        "show": str(fields.get("show_name") or "").strip(),
        "season_number": str(int(fields.get("season_number") or 0))
        if int(fields.get("season_number") or 0) > 0
        else "",
        "episode_sort": str(int(fields.get("episode_number") or 0))
        if int(fields.get("episode_number") or 0) > 0
        else "",
        "episode_id": str(fields.get("episode_id") or "").strip(),
    }
    # Niemals leere Felder schreiben (würde vorhandene Werte löschen)
    for k, v in meta_pairs.items():
        if v:
            cmd += ["-metadata", f"{k}={v}"]

    cmd.append(str(tmp_out))
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
    if res.returncode == 0 and tmp_out.is_file() and tmp_out.stat().st_size > 0:
        tmp_out.replace(p)
        return True
    tmp_out.unlink(missing_ok=True)
    return False


def transcode_audio_for_device(
    src_path: Path | str,
    dest_path: Path | str,
    bitrate_kbps: int = 192,
    codec: str = "mp3",
) -> tuple[bool, Path]:
    """
    Konvertiert inkompatible Formate (z. B. FLAC/OGG/OPUS/WAV) on-the-fly per FFmpeg
    in MP3 oder M4A (AAC) inklusive Metadatenübernahme für iPods/iPhones.
    Falls FFmpeg fehlt, wird die Originaldatei unverändert kopiert (Fallback).
    """
    src = Path(src_path)
    dest = Path(dest_path)
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin or src.suffix.lower() not in TRANSCODE_SOURCE_EXTENSIONS:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
        return False, dest

    out_ext = ".m4a" if codec == "aac" else ".mp3"
    target = dest.with_suffix(out_ext)
    target.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_bin,
        "-y",
        "-hide_banner",
        "-loglevel",
        "error",
        "-i",
        str(src),
        "-vn",
        "-map_metadata",
        "0",
    ]
    if codec == "aac":
        cmd += ["-c:a", "aac", "-b:a", f"{int(bitrate_kbps)}k", str(target)]
    else:
        cmd += ["-c:a", "libmp3lame", "-b:a", f"{int(bitrate_kbps)}k", str(target)]

    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
    if res.returncode == 0 and target.is_file() and target.stat().st_size > 0:
        return True, target

    # Fallback: Direktkopie
    shutil.copy2(src, dest)
    return False, dest


class MediaLibraryManager:
    """Verwaltet das Scannen von Musikordnern, Einzelimport, Metadaten-Schreiben, CD-Import & M3U-Export."""

    def __init__(self, db: Database, artwork_dir: Optional[Path] = None) -> None:
        self.db = db
        self.artwork_dir = artwork_dir

    def import_file(self, file_path: Path | str) -> Optional[int]:
        p = Path(file_path)
        if not p.is_file() or p.suffix.lower() not in ALL_MEDIA_EXTENSIONS:
            return None
        meta = extract_media_metadata(p, self.artwork_dir)
        return self.db.upsert_track(meta)

    def update_track_and_tags(
        self,
        track_id: int,
        fields: dict[str, Any],
        new_cover_path: Optional[Path | str] = None,
    ) -> tuple[bool, str]:
        """Speichert geänderte Track-Metadaten sowohl in die Audio-Datei (Mutagen) als auch in SQLite."""
        track = self.db.get_track(track_id)
        if not track:
            return False, "Titel nicht in Datenbank gefunden."

        db_fields = dict(fields)
        if new_cover_path and Path(new_cover_path).is_file():
            cp = Path(new_cover_path)
            raw_bytes = cp.read_bytes()
            ext = ".png" if cp.suffix.lower() == ".png" else ".jpg"
            digest = hashlib.sha1(raw_bytes[:8192] + str(len(raw_bytes)).encode()).hexdigest()[:20]
            cached_cov = _artwork_cache_dir(self.artwork_dir) / f"cov_{digest}{ext}"
            cached_cov.write_bytes(raw_bytes)
            db_fields["artwork_path"] = str(cached_cov)

        file_ok = write_media_metadata(track["file_path"], db_fields, new_cover_path=new_cover_path)
        self.db.update_track_metadata(track_id, db_fields)
        if file_ok:
            return True, "Metadaten in Datenbank und Audiodatei gespeichert."
        return True, "In Datenbank gespeichert (Audiodatei schreibgeschützt oder Format ohne Tag-Support)."

    def detect_audio_cd_device(self) -> Optional[str]:
        """Prüft auf ein vorhandenes optisches CD-Laufwerk unter Linux (/dev/cdrom oder /dev/sr0)."""
        for dev in ("/dev/cdrom", "/dev/sr0"):
            if Path(dev).exists():
                return dev
        return None

    def rip_audio_cd(
        self,
        output_dir: Path | str,
        album_artist: str = "Audio-CD",
        album_title: str = "Importierte CD",
        bitrate_kbps: int = 256,
        device_path: str = "/dev/cdrom",
        progress_cb: Optional[Callable[[str], None]] = None,
    ) -> tuple[int, str]:
        """
        Importiert eine Audio-CD unter Ubuntu/Debian mittels cdparanoia + ffmpeg (MP3/FLAC) in die Mediathek.
        Unterstützt auch das Konvertieren eines bereits gemounteten CD-WAV-Verzeichnisses.
        """
        out_root = Path(output_dir) / "".join(c if c not in '/\\:*?"<>|' else "_" for c in album_artist) / "".join(
            c if c not in '/\\:*?"<>|' else "_" for c in album_title
        )
        out_root.mkdir(parents=True, exist_ok=True)

        cdparanoia_bin = shutil.which("cdparanoia")
        ffmpeg_bin = shutil.which("ffmpeg")

        # Falls device_path ein Verzeichnis mit WAV/AIFF-Tracks ist (z. B. GVFS cdda Mount oder Testordner)
        dev_p = Path(device_path)
        if dev_p.is_dir():
            wav_files = sorted(
                [f for f in dev_p.iterdir() if f.is_file() and f.suffix.lower() in {".wav", ".aiff", ".flac", ".mp3"}]
            )
            imported = 0
            for idx, wf in enumerate(wav_files, start=1):
                if progress_cb:
                    progress_cb(f"Konvertiere CD-Titel {idx}/{len(wav_files)}: {wf.name} …")
                dest_mp3 = out_root / f"{idx:02d} - Track {idx:02d}.mp3"
                if ffmpeg_bin and wf.suffix.lower() in {".wav", ".aiff"}:
                    subprocess.run(
                        [
                            ffmpeg_bin,
                            "-y",
                            "-hide_banner",
                            "-loglevel",
                            "error",
                            "-i",
                            str(wf),
                            "-c:a",
                            "libmp3lame",
                            "-b:a",
                            f"{int(bitrate_kbps)}k",
                            str(dest_mp3),
                        ],
                        check=False,
                        timeout=120,
                    )
                    target_f = dest_mp3 if dest_mp3.is_file() else wf
                else:
                    target_f = out_root / wf.name
                    if wf.resolve() != target_f.resolve():
                        shutil.copy2(wf, target_f)
                write_media_metadata(
                    target_f,
                    {
                        "title": wf.stem,
                        "artist": album_artist,
                        "album": album_title,
                        "track_number": idx,
                    },
                )
                if self.import_file(target_f) is not None:
                    imported += 1
            return imported, f"{imported} CD-Titel nach {out_root} importiert."

        if not cdparanoia_bin:
            return 0, "Paket 'cdparanoia' ist nicht installiert (sudo apt install cdparanoia ffmpeg)."

        import tempfile

        with tempfile.TemporaryDirectory(prefix="tunesync_cdrip_") as tmp:
            if progress_cb:
                progress_cb(f"Lese Audio-CD von {device_path} via cdparanoia …")
            res = subprocess.run(
                [cdparanoia_bin, "-d", device_path, "-B"],
                cwd=tmp,
                capture_output=True,
                text=True,
                timeout=900,
                check=False,
            )
            wavs = sorted(Path(tmp).glob("track*.cdda.wav"))
            if res.returncode != 0 or not wavs:
                err = (res.stderr or res.stdout or "Keine Audio-CD erkannt.").strip()
                return 0, f"CD-Import fehlgeschlagen: {err[:180]}"

            imported = 0
            for idx, wf in enumerate(wavs, start=1):
                if progress_cb:
                    progress_cb(f"Kodiere Titel {idx}/{len(wavs)} ({bitrate_kbps} kbps MP3) …")
                dest_mp3 = out_root / f"{idx:02d} - Titel {idx:02d}.mp3"
                if ffmpeg_bin:
                    subprocess.run(
                        [
                            ffmpeg_bin,
                            "-y",
                            "-hide_banner",
                            "-loglevel",
                            "error",
                            "-i",
                            str(wf),
                            "-c:a",
                            "libmp3lame",
                            "-b:a",
                            f"{int(bitrate_kbps)}k",
                            str(dest_mp3),
                        ],
                        check=False,
                        timeout=180,
                    )
                target_f = dest_mp3 if dest_mp3.is_file() else (out_root / wf.name)
                if not target_f.is_file():
                    shutil.copy2(wf, target_f)
                write_media_metadata(
                    target_f,
                    {
                        "title": f"Titel {idx:02d}",
                        "artist": album_artist,
                        "album": album_title,
                        "track_number": idx,
                    },
                )
                if self.import_file(target_f) is not None:
                    imported += 1
            return imported, f"{imported} Audio-CD-Titel erfolgreich importiert."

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
    def export_m3u_playlist(
        playlist_name: str,
        tracks: list[dict[str, Any]],
        dest_file: Path,
        relative_prefix: str = "../Music",
        override_filenames: Optional[dict[int, str]] = None,
    ) -> Path:
        """Schreibt eine kompatible .m3u8 Playlist (z. B. für VLC / foobar2000 auf iOS)."""
        dest_file.parent.mkdir(parents=True, exist_ok=True)
        lines = ["#EXTM3U", f"#PLAYLIST:{playlist_name}"]
        for t in tracks:
            dur = int(round(float(t.get("duration_sec") or 0)))
            artist = t.get("artist") or "Unknown"
            title = t.get("title") or Path(t["file_path"]).stem
            tid = int(t.get("id") or 0)
            src_name = (override_filenames or {}).get(tid) or Path(t["file_path"]).name
            safe_artist = "".join(c if c not in '/\\:*?"<>|' else "_" for c in artist).strip() or "Unknown"
            safe_album = "".join(c if c not in '/\\:*?"<>|' else "_" for c in (t.get("album") or "Unknown")).strip() or "Unknown"
            rel_path = f"{relative_prefix}/{safe_artist}/{safe_album}/{src_name}"
            lines.append(f"#EXTINF:{dur},{artist} - {title}")
            lines.append(rel_path)
        dest_file.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return dest_file
