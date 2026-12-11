"""iTunes-kompatible Podcast-Engine:
- Suche im offiziellen Apple Podcast Verzeichnis (iTunes Search API)
- Abonnieren per RSS/Atom-Feed-URL oder OPML-Import/Export
- Automatisches Prüfen & Herunterladen neuer Episoden
- Aufbewahrungsregeln ("Alle", "Nur ungespielte", "Letzte 3/5/10 Folgen") & Auto-Cleanup
"""

from __future__ import annotations

import calendar
import email.utils
import hashlib
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Callable, Optional
from urllib.parse import urlparse

import feedparser
import requests

from .database import Database

USER_AGENT = "TuneSyncLinux/1.0 (+Linux Podcast & Media Sync; compatible with iTunes Podcasts)"


class DownloadPaused(Exception):
    """Interner Kontrollfluss: ein pausierter Download behält seine .part-Datei."""



def _parse_itunes_duration(raw: Any) -> float:
    if not raw:
        return 0.0
    s = str(raw).strip()
    if s.isdigit():
        return float(int(s))
    parts = s.split(":")
    try:
        if len(parts) == 3:
            return float(int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2]))
        if len(parts) == 2:
            return float(int(parts[0]) * 60 + float(parts[1]))
    except ValueError:
        pass
    return 0.0


def _strip_html(html_text: str) -> str:
    if not html_text:
        return ""
    text = re.sub(r"<br\s*/?>", "\n", html_text, flags=re.IGNORECASE)
    text = re.sub(r"</p\s*>", "\n\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _safe_filename(name: str, max_len: int = 110) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return (cleaned[:max_len].strip() or "episode")


class PodcastEngine:
    """Verwaltet Podcast-Verzeichnissuche, Abonnements, Feed-Refresh, Auto-Downloads & Aufbewahrung."""

    ITUNES_SEARCH_URL = "https://itunes.apple.com/search"

    def __init__(self, db: Database, download_root: Optional[Path | str] = None) -> None:
        self.db = db
        if download_root:
            self.db.set_setting("podcast_download_dir", str(Path(download_root)))

    @property
    def download_dir(self) -> Path:
        configured = (self.db.get_setting("podcast_download_dir", "") or "").strip()
        p = Path(configured) if configured else (Path.home() / "Podcasts" / "TuneSync")
        p.mkdir(parents=True, exist_ok=True)
        return p

    # ---------------- Apple Podcast Directory Suche ----------------
    def search_apple_directory(self, term: str, country: str = "DE", limit: int = 25) -> list[dict[str, Any]]:
        """Durchsucht das offizielle Apple/iTunes Podcast-Verzeichnis."""
        if not term.strip():
            return []
        resp = requests.get(
            self.ITUNES_SEARCH_URL,
            params={
                "term": term.strip(),
                "media": "podcast",
                "entity": "podcast",
                "country": country,
                "limit": limit,
            },
            headers={"User-Agent": USER_AGENT},
            timeout=15,
        )
        resp.raise_for_status()
        payload = resp.json()
        results: list[dict[str, Any]] = []
        for item in payload.get("results", []):
            feed_url = item.get("feedUrl")
            if not feed_url:
                continue
            results.append(
                {
                    "title": item.get("collectionName") or item.get("trackName") or "Unbekannt",
                    "author": item.get("artistName") or "",
                    "feed_url": feed_url,
                    "artwork_url": item.get("artworkUrl600") or item.get("artworkUrl100") or "",
                    "category": item.get("primaryGenreName") or "",
                    "track_count": item.get("trackCount") or 0,
                }
            )
        return results

    # ---------------- Feed Parsen & Abonnieren ----------------
    def parse_feed(self, feed_url_or_xml: str) -> dict[str, Any]:
        """Parst entweder eine HTTP(S)-Feed-URL, einen lokalen Dateipfad oder rohes XML."""
        if feed_url_or_xml.lstrip().startswith("<"):
            parsed = feedparser.parse(feed_url_or_xml)
            source_url = "local://xml"
        elif os.path.exists(feed_url_or_xml):
            parsed = feedparser.parse(feed_url_or_xml)
            source_url = str(Path(feed_url_or_xml).resolve())
        else:
            resp = requests.get(
                feed_url_or_xml.strip(),
                headers={"User-Agent": USER_AGENT},
                timeout=20,
            )
            resp.raise_for_status()
            parsed = feedparser.parse(resp.content)
            source_url = feed_url_or_xml.strip()

        feed = parsed.feed
        artwork = ""
        if hasattr(feed, "image") and isinstance(feed.image, dict):
            artwork = feed.image.get("href") or feed.image.get("url") or ""
        if not artwork and hasattr(feed, "itunes_image"):
            img = feed.itunes_image
            artwork = img.get("href", "") if isinstance(img, dict) else str(img)

        category = ""
        if hasattr(feed, "tags") and feed.tags:
            category = feed.tags[0].get("term", "")

        episodes: list[dict[str, Any]] = []
        for entry in parsed.entries:
            audio_url = ""
            file_size = 0
            for enc in getattr(entry, "enclosures", []) or []:
                href = enc.get("href") or enc.get("url") or ""
                etype = (enc.get("type") or "").lower()
                if href and (
                    "audio" in etype
                    or "video" in etype
                    or any(href.lower().split("?")[0].endswith(ext) for ext in (".mp3", ".m4a", ".aac", ".ogg", ".opus", ".mp4", ".m4b"))
                    or not audio_url
                ):
                    audio_url = href
                    try:
                        file_size = int(enc.get("length") or 0)
                    except (ValueError, TypeError):
                        file_size = 0
                    if "audio" in etype:
                        break

            if not audio_url:
                for link in getattr(entry, "links", []) or []:
                    if link.get("rel") == "enclosure" and link.get("href"):
                        audio_url = link["href"]
                        break

            if not audio_url:
                continue

            guid = (
                getattr(entry, "id", None)
                or getattr(entry, "guid", None)
                or hashlib.sha256(audio_url.encode("utf-8")).hexdigest()[:32]
            )
            pub_str = getattr(entry, "published", "") or getattr(entry, "updated", "")
            pub_ts = 0.0
            if getattr(entry, "published_parsed", None):
                pub_ts = float(calendar.timegm(entry.published_parsed))
            elif pub_str:
                try:
                    dt = email.utils.parsedate_to_datetime(pub_str)
                    pub_ts = dt.timestamp()
                except Exception:
                    pub_ts = 0.0

            summary_raw = (
                getattr(entry, "summary", "")
                or getattr(entry, "subtitle", "")
                or (entry.content[0].value if getattr(entry, "content", None) else "")
            )
            duration_sec = _parse_itunes_duration(getattr(entry, "itunes_duration", ""))

            episodes.append(
                {
                    "guid": str(guid),
                    "title": getattr(entry, "title", "Unbenannte Folge").strip(),
                    "subtitle": _strip_html(getattr(entry, "itunes_subtitle", ""))[:280],
                    "description": _strip_html(summary_raw),
                    "pub_date": pub_str,
                    "pub_timestamp": pub_ts,
                    "audio_url": audio_url,
                    "file_size": file_size,
                    "duration_sec": duration_sec,
                }
            )

        return {
            "feed_url": source_url,
            "title": getattr(feed, "title", "Unbekannter Podcast").strip(),
            "author": (getattr(feed, "author", "") or getattr(feed, "itunes_author", "")).strip(),
            "description": _strip_html(getattr(feed, "summary", "") or getattr(feed, "subtitle", "")),
            "artwork_url": artwork,
            "category": category,
            "episodes": episodes,
        }

    def ensure_podcast_artwork(self, podcast_id: int) -> str:
        """Lädt das Podcast-Cover einmalig lokal herunter (für Cover-Grid & MiniPlayer)."""
        pod = self.db.get_podcast(podcast_id)
        if not pod:
            return ""
        existing = pod.get("artwork_local") or ""
        if existing and Path(existing).is_file():
            return existing
        art_url = (pod.get("artwork_url") or "").strip()
        if not art_url:
            return ""
        try:
            art_dir = self.download_dir / "_artwork"
            art_dir.mkdir(parents=True, exist_ok=True)
            ext = ".png" if ".png" in art_url.lower() else ".jpg"
            dest = art_dir / f"podcast_{podcast_id}{ext}"
            if os.path.isfile(art_url):
                dest.write_bytes(Path(art_url).read_bytes())
            else:
                r = requests.get(art_url, headers={"User-Agent": USER_AGENT}, timeout=12)
                r.raise_for_status()
                dest.write_bytes(r.content)
            self.db.set_podcast_local_artwork(podcast_id, str(dest))
            return str(dest)
        except Exception:
            return ""

    def subscribe(
        self,
        feed_url: str,
        auto_download: bool = True,
        keep_rule: str = "unplayed",
        download_latest_count: int = 1,
        enqueue_downloads_cb: Optional[Callable[[list[int]], None]] = None,
    ) -> dict[str, Any]:
        """Abonniert einen Podcast wie in iTunes: speichert Feed + Episoden und lädt auf Wunsch direkt die neueste Folge."""
        parsed = self.parse_feed(feed_url)
        podcast_id = self.db.upsert_podcast(
            {
                "feed_url": parsed["feed_url"],
                "title": parsed["title"],
                "author": parsed["author"],
                "description": parsed["description"],
                "artwork_url": parsed["artwork_url"],
                "category": parsed["category"],
                "auto_download": 1 if auto_download else 0,
                "keep_rule": keep_rule,
            }
        )
        self.ensure_podcast_artwork(podcast_id)

        # Beim ersten Abonnieren in iTunes: Nur die neuesten N Folgen als Auto-Download-Kandidat behandeln
        sorted_eps = sorted(parsed["episodes"], key=lambda x: x.get("pub_timestamp", 0.0), reverse=True)
        new_ids: list[int] = []
        for idx, ep in enumerate(sorted_eps):
            ep_id, is_new = self.db.upsert_episode(podcast_id, ep)
            if is_new and idx < download_latest_count:
                new_ids.append(ep_id)

        downloaded_now = 0
        global_auto = self.db.get_setting("podcast_global_auto_download", "1") == "1"
        if global_auto and auto_download and new_ids:
            if enqueue_downloads_cb is not None:
                enqueue_downloads_cb(new_ids)
                downloaded_now = len(new_ids)
            else:
                for ep_id in new_ids:
                    try:
                        self.download_episode(ep_id)
                        downloaded_now += 1
                    except Exception:
                        pass

        self.apply_retention_policy(podcast_id)
        return {
            "podcast_id": podcast_id,
            "title": parsed["title"],
            "total_episodes": len(sorted_eps),
            "downloaded_now": downloaded_now,
            "queued_episode_ids": new_ids if (global_auto and auto_download) else [],
        }

    # ---------------- Feed-Aktualisierung & Auto-Download ----------------
    def refresh_podcast(
        self,
        podcast_id: int,
        enqueue_downloads_cb: Optional[Callable[[list[int]], None]] = None,
    ) -> dict[str, Any]:
        podcast = self.db.get_podcast(podcast_id)
        if not podcast:
            raise ValueError(f"Podcast {podcast_id} existiert nicht.")

        parsed = self.parse_feed(podcast["feed_url"])
        self.db.upsert_podcast(
            {
                "feed_url": podcast["feed_url"],
                "title": parsed["title"] or podcast["title"],
                "author": parsed["author"] or podcast["author"],
                "description": parsed["description"] or podcast["description"],
                "artwork_url": parsed["artwork_url"] or podcast["artwork_url"],
                "category": parsed["category"] or podcast["category"],
                "auto_download": podcast["auto_download"],
                "keep_rule": podcast["keep_rule"],
                "delete_played": podcast["delete_played"],
            }
        )
        self.ensure_podcast_artwork(podcast_id)

        new_episode_ids: list[int] = []
        for ep in parsed["episodes"]:
            ep_id, is_new = self.db.upsert_episode(podcast_id, ep)
            if is_new:
                new_episode_ids.append(ep_id)

        auto_downloaded = 0
        global_auto = self.db.get_setting("podcast_global_auto_download", "1") == "1"
        if global_auto and podcast["auto_download"] and new_episode_ids:
            if enqueue_downloads_cb is not None:
                enqueue_downloads_cb(new_episode_ids)
                auto_downloaded = len(new_episode_ids)
            else:
                for ep_id in new_episode_ids:
                    try:
                        self.download_episode(ep_id)
                        auto_downloaded += 1
                    except Exception:
                        pass

        cleaned = self.apply_retention_policy(podcast_id)
        return {
            "podcast_id": podcast_id,
            "title": podcast["title"],
            "new_episodes": len(new_episode_ids),
            "auto_downloaded": auto_downloaded,
            "cleaned_episodes": cleaned,
            "queued_episode_ids": new_episode_ids if (global_auto and podcast["auto_download"]) else [],
        }

    def refresh_all_podcasts(
        self,
        progress_cb: Optional[Callable[[int, int, str], None]] = None,
        enqueue_downloads_cb: Optional[Callable[[list[int]], None]] = None,
    ) -> list[dict[str, Any]]:
        podcasts = self.db.list_podcasts()
        summaries: list[dict[str, Any]] = []
        total = len(podcasts)
        for idx, p in enumerate(podcasts, start=1):
            if progress_cb:
                progress_cb(idx, total, p["title"])
            try:
                res = self.refresh_podcast(int(p["id"]), enqueue_downloads_cb=enqueue_downloads_cb)
                summaries.append(res)
            except Exception as exc:
                summaries.append(
                    {
                        "podcast_id": p["id"],
                        "title": p["title"],
                        "error": str(exc),
                        "new_episodes": 0,
                        "auto_downloaded": 0,
                    }
                )
        return summaries

    # ---------------- Episoden-Download ----------------
    def download_episode(
        self,
        episode_id: int,
        progress_cb: Optional[Callable[[int, int], None]] = None,
        should_pause: Optional[Callable[[], bool]] = None,
        should_cancel: Optional[Callable[[], bool]] = None,
    ) -> Path:
        """Lädt eine Episode atomar herunter und setzt HTTP-Downloads per Range fort.

        Pausieren und ein vorübergehender Netzfehler behalten die partielle Datei. Ein
        expliziter Abbruch entfernt sie, damit ein späterer Versuch sauber neu beginnt.
        Server, die Range nicht unterstützen, werden sicher mit einem Vollabruf bedient.
        """
        ep = self.db.get_episode(episode_id)
        if not ep:
            raise ValueError(f"Episode {episode_id} nicht gefunden.")

        if ep.get("local_path") and Path(ep["local_path"]).is_file():
            return Path(ep["local_path"])

        audio_url = ep["audio_url"]
        parsed_url = urlparse(audio_url)
        ext = Path(parsed_url.path).suffix.lower()
        if ext not in {".mp3", ".m4a", ".aac", ".ogg", ".opus", ".mp4", ".m4b"}:
            ext = ".mp3"

        pod_folder = self.download_dir / _safe_filename(ep["podcast_title"])
        pod_folder.mkdir(parents=True, exist_ok=True)
        dest_path = pod_folder / f"{_safe_filename(ep['title'])}_{episode_id}{ext}"
        part_path = dest_path.with_suffix(dest_path.suffix + ".part")

        def _check_control() -> None:
            if should_cancel and should_cancel():
                raise InterruptedError("Download vom Nutzer abgebrochen.")
            if should_pause and should_pause():
                raise DownloadPaused("Download pausiert.")

        try:
            if os.path.isfile(audio_url):
                source = Path(audio_url)
                offset = part_path.stat().st_size if part_path.exists() else 0
                total_bytes = source.stat().st_size
                if offset > total_bytes:
                    offset = 0
                mode = "ab" if offset else "wb"
                with source.open("rb") as src, part_path.open(mode) as dst:
                    src.seek(offset)
                    written = offset
                    if progress_cb:
                        progress_cb(written, total_bytes)
                    while True:
                        _check_control()
                        chunk = src.read(65536)
                        if not chunk:
                            break
                        dst.write(chunk)
                        written += len(chunk)
                        if progress_cb:
                            progress_cb(written, total_bytes)
                part_path.replace(dest_path)
                self.db.mark_episode_downloaded(episode_id, str(dest_path), dest_path.stat().st_size)
                return dest_path

            offset = part_path.stat().st_size if part_path.exists() else 0
            headers = {"User-Agent": USER_AGENT}
            if offset:
                headers["Range"] = f"bytes={offset}-"

            with requests.get(audio_url, headers=headers, stream=True, timeout=30) as resp:
                status_code = int(getattr(resp, "status_code", 200) or 200)
                content_range = str(resp.headers.get("Content-Range") or "")

                # A completed .part can remain after a crash immediately before rename.
                if status_code == 416 and offset:
                    unsatisfied_total = 0
                    if content_range.startswith("bytes */"):
                        try:
                            unsatisfied_total = int(content_range.rsplit("/", 1)[1])
                        except ValueError:
                            unsatisfied_total = 0
                    if unsatisfied_total and unsatisfied_total == offset:
                        part_path.replace(dest_path)
                        self.db.mark_episode_downloaded(episode_id, str(dest_path), dest_path.stat().st_size)
                        return dest_path

                resp.raise_for_status()
                append_mode = False
                range_total = 0
                if status_code == 206:
                    # RFC 7233: Content-Range must identify the requested starting byte.
                    try:
                        unit, span = content_range.split(" ", 1)
                        start_end, total_text = span.split("/", 1)
                        range_start = int(start_end.split("-", 1)[0])
                        range_total = 0 if total_text == "*" else int(total_text)
                        append_mode = bool(unit.lower() == "bytes" and offset and range_start == offset)
                    except (ValueError, IndexError):
                        append_mode = False
                if status_code == 206 and offset and not append_mode:
                    raise IOError("Server lieferte einen ungültigen Content-Range; partielle Datei bleibt erhalten.")
                if not append_mode:
                    offset = 0

                try:
                    content_length = int(resp.headers.get("Content-Length") or 0)
                except (TypeError, ValueError):
                    content_length = 0
                total_bytes = range_total or (offset + content_length if content_length > 0 else 0)

                mode = "ab" if append_mode else "wb"
                written = offset
                with part_path.open(mode) as fh:
                    if progress_cb:
                        progress_cb(written, total_bytes)
                    for chunk in resp.iter_content(chunk_size=65536):
                        _check_control()
                        if not chunk:
                            continue
                        fh.write(chunk)
                        written += len(chunk)
                        if progress_cb:
                            progress_cb(written, total_bytes)

                if total_bytes > 0 and written < total_bytes:
                    raise IOError(f"Download unvollständig: {written} von {total_bytes} Bytes empfangen.")
                part_path.replace(dest_path)
        except DownloadPaused:
            # Behalten, damit Fortsetzen mit Range-Request an der letzten Chunk-Grenze startet.
            raise
        except InterruptedError:
            # Nutzerabbruch ist bewusst nicht dasselbe wie Pause/Fortsetzen.
            try:
                part_path.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        except Exception:
            # Netzwerkfehler behalten valide Daten zum späteren Range-Retry.
            raise

        self.db.mark_episode_downloaded(episode_id, str(dest_path), dest_path.stat().st_size)
        return dest_path

    def delete_episode_download(self, episode_id: int) -> None:
        ep = self.db.get_episode(episode_id)
        if not ep:
            return
        lp = ep.get("local_path") or ""
        if lp and Path(lp).is_file():
            try:
                Path(lp).unlink()
            except OSError:
                pass
        self.db.mark_episode_downloaded(episode_id, "", 0)

    # ---------------- Aufbewahrungsregeln (wie in iTunes) ----------------
    def apply_retention_policy(self, podcast_id: int) -> int:
        """Setzt iTunes-Podcast-Regeln um:
        - delete_played: Gespielte heruntergeladene Folgen automatisch löschen
        - keep_rule: 'all', 'unplayed', 'last_3', 'last_5', 'last_10'
        """
        podcast = self.db.get_podcast(podcast_id)
        if not podcast:
            return 0

        episodes = self.db.list_episodes(podcast_id=podcast_id)
        removed = 0
        keep_rule = podcast.get("keep_rule") or "all"
        delete_played = bool(podcast.get("delete_played"))

        keep_limit: Optional[int] = None
        if keep_rule.startswith("last_"):
            try:
                keep_limit = int(keep_rule.split("_")[1])
            except (IndexError, ValueError):
                keep_limit = None

        for idx, ep in enumerate(episodes):
            if not ep.get("downloaded") or not ep.get("local_path"):
                continue
            if ep.get("favorited"):
                continue

            should_remove = False
            if (delete_played or keep_rule == "unplayed") and ep.get("played"):
                should_remove = True
            if keep_limit is not None and idx >= keep_limit:
                should_remove = True

            if should_remove:
                self.delete_episode_download(int(ep["id"]))
                removed += 1

        return removed

    # ---------------- OPML Import / Export ----------------
    def export_opml(self, dest_path: Path | str) -> Path:
        podcasts = self.db.list_podcasts()
        opml = ET.Element("opml", version="2.0")
        head = ET.SubElement(opml, "head")
        ET.SubElement(head, "title").text = "TuneSync Linux Podcast Subscriptions"
        body = ET.SubElement(opml, "body")
        for p in podcasts:
            ET.SubElement(
                body,
                "outline",
                text=p["title"],
                title=p["title"],
                type="rss",
                xmlUrl=p["feed_url"],
            )
        out = Path(dest_path)
        tree = ET.ElementTree(opml)
        ET.indent(tree, space="  ")
        tree.write(out, encoding="utf-8", xml_declaration=True)
        return out

    def import_opml(self, opml_path: Path | str) -> int:
        tree = ET.parse(str(opml_path))
        root = tree.getroot()
        count = 0
        for outline in root.findall(".//outline"):
            url = outline.attrib.get("xmlUrl") or outline.attrib.get("xmlurl")
            if url:
                try:
                    self.subscribe(url, auto_download=False, download_latest_count=0)
                    count += 1
                except Exception:
                    pass
        return count
