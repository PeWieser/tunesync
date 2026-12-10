"""Online-Metadaten-Fetcher für Filme/Serien (TMDB wie PeWieser/videometaeditor),
Musik (MusicBrainz + Cover Art Archive, TheAudioDB, Apple/iTunes Search)
und Hörbücher (OpenLibrary, Google Books, Apple Audiobooks)."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import requests

from .database import Database, default_data_dir

USER_AGENT = "TuneSyncLinux/2.1.0 (https://github.com/tunesync/TuneSync)"


@dataclass
class MetadataCandidate:
    source: str
    title: str
    artist: str = ""          # Musik: Künstler | Hörbuch: Autor | Video: Regie/Studio
    album: str = ""           # Musik: Album | Hörbuch: Reihe/Buchtitel | Video: Kollektion/Serie
    album_artist: str = ""
    genre: str = ""
    year: int = 0
    track_number: int = 0
    description: str = ""     # Synopsis / Buchbeschreibung / Notiz
    cover_url: str = ""
    media_kind: str = "music" # music, audiobook, video
    show_name: str = ""
    season_number: int = 0
    episode_number: int = 0
    episode_id: str = ""
    tmdb_id: int = 0
    tmdb_media_type: str = "" # movie | tv


def guess_video_info_from_filename(file_path: str | Path) -> dict[str, Any]:
    """
    Erkennt wie in PeWieser/videometaeditor automatisch Titel, Jahr, Staffel und Folge
    aus typischen Videodateinamen (z. B. 'Severance.S01E04.1080p.mkv' oder 'Inception (2010).mp4').
    """
    stem = Path(file_path).stem
    cleaned = re.sub(r"[._]+", " ", stem).strip()

    se_match = re.search(r"\bS(\d{1,2})E(\d{1,3})\b", cleaned, flags=re.IGNORECASE)
    if not se_match:
        se_match = re.search(r"\b(\d{1,2})x(\d{1,3})\b", cleaned, flags=re.IGNORECASE)

    year_match = re.search(r"\b(19\d{2}|20\d{2})\b", cleaned)
    year = int(year_match.group(1)) if year_match else 0

    # Qualitäts-/Release-Tags abschneiden
    cut_tokens = r"\b(2160p|1080p|720p|480p|bluray|webrip|web-dl|x264|x265|hevc|h264|aac|dts|hdr)\b"
    base = re.split(cut_tokens, cleaned, maxsplit=1, flags=re.IGNORECASE)[0]

    if se_match:
        season = int(se_match.group(1))
        episode = int(se_match.group(2))
        show = cleaned[: se_match.start()].strip(" -_()[]")
        after = cleaned[se_match.end() :]
        after = re.split(cut_tokens, after, maxsplit=1, flags=re.IGNORECASE)[0].strip(" -_()[]")
        return {
            "title": after or show or stem,
            "show_name": show,
            "season_number": season,
            "episode_number": episode,
            "episode_id": f"S{season:02d}E{episode:02d}",
            "year": year,
            "is_tv": True,
        }

    if year_match:
        movie_title = base[: year_match.start()].strip(" -_()[]") or base.strip(" -_()[]")
    else:
        movie_title = base.strip(" -_()[]")

    return {
        "title": movie_title or stem,
        "show_name": "",
        "season_number": 0,
        "episode_number": 0,
        "episode_id": "",
        "year": year,
        "is_tv": False,
    }


class MetadataFetcher:
    """Abfrage kostenloser & API-Key-gestützter Metadaten-Quellen inkl. Poster-/Cover-Download."""

    def __init__(self, db: Database, timeout: int = 12) -> None:
        self.db = db
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})

    def _tmdb_headers_and_params(self) -> tuple[dict[str, str], dict[str, str]]:
        key = (self.db.get_setting("api_key_tmdb", "") or "").strip()
        if not key:
            raise ValueError("NO_TMDB_KEY")
        lang = "de-DE" if (self.db.get_setting("ui_language", "de") or "de").startswith("de") else "en-US"
        # Unterstützt sowohl TMDB v3 API-Key (32 Zeichen) als auch v4 Bearer Read-Access-Token (eyJ...)
        if len(key) > 60 or key.startswith("eyJ"):
            return {"Authorization": f"Bearer {key}"}, {"language": lang}
        return {}, {"api_key": key, "language": lang}

    # ---------------- 1. Filme & Serien via TMDB (wie PeWieser/videometaeditor) ----------------
    def search_tmdb(
        self,
        query: str,
        media_type: str = "movie",
        season: int = 0,
        episode: int = 0,
    ) -> list[MetadataCandidate]:
        q = query.strip()
        if not q:
            return []
        headers, base_params = self._tmdb_headers_and_params()
        endpoint = "tv" if media_type == "tv" else "movie"

        genre_map = self._fetch_tmdb_genres(endpoint, headers, base_params)
        params = {**base_params, "query": q, "include_adult": "false"}
        resp = self.session.get(
            f"https://api.themoviedb.org/3/search/{endpoint}",
            headers=headers,
            params=params,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        items = resp.json().get("results") or []
        results: list[MetadataCandidate] = []

        for it in items[:12]:
            tmdb_id = int(it.get("id") or 0)
            g_ids = it.get("genre_ids") or []
            genre = ", ".join(genre_map[g] for g in g_ids if g in genre_map)[:60]
            poster_path = it.get("poster_path") or ""
            cover_url = f"https://image.tmdb.org/t/p/w500{poster_path}" if poster_path else ""

            if endpoint == "movie":
                rel = str(it.get("release_date") or "")
                yr = int(rel[:4]) if len(rel) >= 4 and rel[:4].isdigit() else 0
                title = str(it.get("title") or it.get("original_title") or "")
                overview = str(it.get("overview") or "")
                director = self._fetch_tmdb_movie_director_or_studio(tmdb_id, headers, base_params)
                results.append(
                    MetadataCandidate(
                        source="TMDB",
                        title=title,
                        artist=director,
                        album="",
                        genre=genre,
                        year=yr,
                        description=overview,
                        cover_url=cover_url,
                        media_kind="video",
                        tmdb_id=tmdb_id,
                        tmdb_media_type="movie",
                    )
                )
            else:
                rel = str(it.get("first_air_date") or "")
                yr = int(rel[:4]) if len(rel) >= 4 and rel[:4].isdigit() else 0
                show_title = str(it.get("name") or it.get("original_name") or "")
                ep_title = show_title
                ep_overview = str(it.get("overview") or "")
                ep_code = ""
                if season > 0 and episode > 0 and tmdb_id > 0:
                    ep_info = self._fetch_tmdb_tv_episode(tmdb_id, season, episode, headers, base_params)
                    if ep_info:
                        ep_title = ep_info.get("name") or show_title
                        ep_overview = ep_info.get("overview") or ep_overview
                        air = str(ep_info.get("air_date") or "")
                        if len(air) >= 4 and air[:4].isdigit():
                            yr = int(air[:4])
                        still = ep_info.get("still_path")
                        if still and not cover_url:
                            cover_url = f"https://image.tmdb.org/t/p/w500{still}"
                    ep_code = f"S{season:02d}E{episode:02d}"

                results.append(
                    MetadataCandidate(
                        source="TMDB TV",
                        title=ep_title,
                        artist=show_title,
                        album=f"{show_title} · S{season:02d}" if season > 0 else show_title,
                        genre=genre,
                        year=yr,
                        track_number=episode if episode > 0 else 0,
                        description=ep_overview,
                        cover_url=cover_url,
                        media_kind="video",
                        show_name=show_title,
                        season_number=season,
                        episode_number=episode,
                        episode_id=ep_code,
                        tmdb_id=tmdb_id,
                        tmdb_media_type="tv",
                    )
                )
        return results

    def _fetch_tmdb_genres(
        self, endpoint: str, headers: dict[str, str], base_params: dict[str, str]
    ) -> dict[int, str]:
        try:
            r = self.session.get(
                f"https://api.themoviedb.org/3/genre/{endpoint}/list",
                headers=headers,
                params=base_params,
                timeout=6,
            )
            if r.ok:
                return {int(g["id"]): str(g["name"]) for g in (r.json().get("genres") or [])}
        except Exception:
            pass
        return {}

    def _fetch_tmdb_movie_director_or_studio(
        self, movie_id: int, headers: dict[str, str], base_params: dict[str, str]
    ) -> str:
        if movie_id <= 0:
            return ""
        try:
            r = self.session.get(
                f"https://api.themoviedb.org/3/movie/{movie_id}/credits",
                headers=headers,
                params=base_params,
                timeout=5,
            )
            if r.ok:
                crew = r.json().get("crew") or []
                directors = [c.get("name") for c in crew if c.get("job") == "Director" and c.get("name")]
                if directors:
                    return ", ".join(directors[:2])
        except Exception:
            pass
        return ""

    def _fetch_tmdb_tv_episode(
        self,
        tv_id: int,
        season: int,
        episode: int,
        headers: dict[str, str],
        base_params: dict[str, str],
    ) -> Optional[dict[str, Any]]:
        try:
            r = self.session.get(
                f"https://api.themoviedb.org/3/tv/{tv_id}/season/{season}/episode/{episode}",
                headers=headers,
                params=base_params,
                timeout=6,
            )
            if r.ok:
                return r.json()
        except Exception:
            pass
        return None

    # ---------------- 2. Musik (MusicBrainz + Cover Art Archive, TheAudioDB, Apple/iTunes) ----------------
    def search_musicbrainz(self, query: str) -> list[MetadataCandidate]:
        q = query.strip()
        if not q:
            return []
        r = self.session.get(
            "https://musicbrainz.org/ws/2/recording/",
            params={"query": q, "fmt": "json", "limit": 12},
            timeout=self.timeout,
        )
        r.raise_for_status()
        recs = r.json().get("recordings") or []
        out: list[MetadataCandidate] = []
        for rec in recs:
            title = str(rec.get("title") or "")
            credits = rec.get("artist-credit") or []
            artist = "".join(
                (c.get("name") or (c.get("artist") or {}).get("name", "")) + (c.get("joinphrase") or "")
                for c in credits
                if isinstance(c, dict)
            ).strip()
            releases = rec.get("releases") or []
            rel = releases[0] if releases else {}
            album = str(rel.get("title") or "")
            rel_id = str(rel.get("id") or "")
            date_s = str(rel.get("date") or rec.get("first-release-date") or "")
            yr = int(date_s[:4]) if len(date_s) >= 4 and date_s[:4].isdigit() else 0
            trk_no = 0
            media_list = rel.get("media") or []
            if media_list and isinstance(media_list[0], dict):
                trks = media_list[0].get("track") or []
                if trks and isinstance(trks[0], dict):
                    num_s = "".join(ch for ch in str(trks[0].get("number") or "") if ch.isdigit())
                    trk_no = int(num_s) if num_s else 0
            tags = rec.get("tags") or []
            genre = str(tags[0].get("name")).title() if tags and isinstance(tags[0], dict) else ""
            cover_url = f"https://coverartarchive.org/release/{rel_id}/front-500" if rel_id else ""
            out.append(
                MetadataCandidate(
                    source="MusicBrainz",
                    title=title,
                    artist=artist,
                    album=album,
                    album_artist=artist,
                    genre=genre,
                    year=yr,
                    track_number=trk_no,
                    cover_url=cover_url,
                    media_kind="music",
                )
            )
        return out

    def search_audiodb(self, query: str) -> list[MetadataCandidate]:
        q = query.strip()
        if not q:
            return []
        api_key = (self.db.get_setting("api_key_audiodb", "2") or "2").strip() or "2"
        parts = [p.strip() for p in re.split(r"[-–·]", q, maxsplit=1) if p.strip()]
        out: list[MetadataCandidate] = []
        if len(parts) == 2:
            r = self.session.get(
                f"https://www.theaudiodb.com/api/v1/json/{api_key}/searchtrack.php",
                params={"s": parts[0], "t": parts[1]},
                timeout=self.timeout,
            )
            if r.ok:
                for trk in (r.json().get("track") or [])[:10]:
                    yr_s = str(trk.get("intYearReleased") or "")
                    out.append(
                        MetadataCandidate(
                            source="TheAudioDB",
                            title=str(trk.get("strTrack") or ""),
                            artist=str(trk.get("strArtist") or ""),
                            album=str(trk.get("strAlbum") or ""),
                            album_artist=str(trk.get("strArtist") or ""),
                            genre=str(trk.get("strGenre") or ""),
                            year=int(yr_s) if yr_s.isdigit() else 0,
                            track_number=int(trk.get("intTrackNumber") or 0)
                            if str(trk.get("intTrackNumber") or "").isdigit()
                            else 0,
                            description=str(trk.get("strDescriptionDE") or trk.get("strDescriptionEN") or ""),
                            cover_url=str(trk.get("strTrackThumb") or ""),
                            media_kind="music",
                        )
                    )
        if not out:
            r = self.session.get(
                f"https://www.theaudiodb.com/api/v1/json/{api_key}/searchalbum.php",
                params={"s": parts[0]},
                timeout=self.timeout,
            )
            if r.ok:
                for alb in (r.json().get("album") or [])[:10]:
                    yr_s = str(alb.get("intYearReleased") or "")
                    out.append(
                        MetadataCandidate(
                            source="TheAudioDB",
                            title=str(alb.get("strAlbum") or ""),
                            artist=str(alb.get("strArtist") or ""),
                            album=str(alb.get("strAlbum") or ""),
                            album_artist=str(alb.get("strArtist") or ""),
                            genre=str(alb.get("strGenre") or ""),
                            year=int(yr_s) if yr_s.isdigit() else 0,
                            description=str(alb.get("strDescriptionDE") or alb.get("strDescriptionEN") or ""),
                            cover_url=str(alb.get("strAlbumThumb") or ""),
                            media_kind="music",
                        )
                    )
        return out

    def search_itunes(self, query: str, entity: str = "song") -> list[MetadataCandidate]:
        q = query.strip()
        if not q:
            return []
        country = "DE" if (self.db.get_setting("ui_language", "de") or "de").startswith("de") else "US"
        r = self.session.get(
            "https://itunes.apple.com/search",
            params={"term": q, "entity": entity, "country": country, "limit": 12},
            timeout=self.timeout,
        )
        r.raise_for_status()
        out: list[MetadataCandidate] = []
        for it in r.json().get("results") or []:
            art = str(it.get("artworkUrl100") or "").replace("100x100bb", "600x600bb")
            rel = str(it.get("releaseDate") or "")
            yr = int(rel[:4]) if len(rel) >= 4 and rel[:4].isdigit() else 0
            if entity == "audiobook":
                desc = re.sub(r"<[^>]+>", "", str(it.get("description") or "")).strip()
                out.append(
                    MetadataCandidate(
                        source="Apple Books",
                        title=str(it.get("collectionName") or it.get("trackName") or ""),
                        artist=str(it.get("artistName") or ""),
                        album=str(it.get("collectionName") or ""),
                        album_artist=str(it.get("artistName") or ""),
                        genre=str(it.get("primaryGenreName") or "Audiobook"),
                        year=yr,
                        description=desc,
                        cover_url=art,
                        media_kind="audiobook",
                    )
                )
            else:
                out.append(
                    MetadataCandidate(
                        source="Apple Music",
                        title=str(it.get("trackName") or ""),
                        artist=str(it.get("artistName") or ""),
                        album=str(it.get("collectionName") or ""),
                        album_artist=str(it.get("collectionArtistName") or it.get("artistName") or ""),
                        genre=str(it.get("primaryGenreName") or ""),
                        year=yr,
                        track_number=int(it.get("trackNumber") or 0),
                        cover_url=art,
                        media_kind="music",
                    )
                )
        return out

    # ---------------- 3. Hörbücher (OpenLibrary & Google Books — gratis) ----------------
    def search_openlibrary(self, query: str) -> list[MetadataCandidate]:
        q = query.strip()
        if not q:
            return []
        r = self.session.get(
            "https://openlibrary.org/search.json",
            params={"q": q, "limit": 12},
            timeout=self.timeout,
        )
        r.raise_for_status()
        out: list[MetadataCandidate] = []
        for doc in r.json().get("docs") or []:
            title = str(doc.get("title") or "")
            authors = doc.get("author_name") or []
            author = ", ".join(str(a) for a in authors[:2])
            yr = int(doc.get("first_publish_year") or 0) if doc.get("first_publish_year") else 0
            subjects = doc.get("subject") or []
            genre = str(subjects[0]) if subjects else "Audiobook"
            cov_i = doc.get("cover_i")
            cover_url = f"https://covers.openlibrary.org/b/id/{cov_i}-L.jpg" if cov_i else ""
            sub = str(doc.get("subtitle") or "")
            out.append(
                MetadataCandidate(
                    source="OpenLibrary",
                    title=title,
                    artist=author,
                    album=f"{title}: {sub}" if sub else title,
                    album_artist=author,
                    genre=genre[:48],
                    year=yr,
                    description=sub,
                    cover_url=cover_url,
                    media_kind="audiobook",
                )
            )
        return out

    def search_google_books(self, query: str) -> list[MetadataCandidate]:
        q = query.strip()
        if not q:
            return []
        params: dict[str, Any] = {"q": q, "maxResults": 12}
        gb_key = (self.db.get_setting("api_key_googlebooks", "") or "").strip()
        if gb_key:
            params["key"] = gb_key
        r = self.session.get(
            "https://www.googleapis.com/books/v1/volumes",
            params=params,
            timeout=self.timeout,
        )
        r.raise_for_status()
        out: list[MetadataCandidate] = []
        for item in r.json().get("items") or []:
            vi = item.get("volumeInfo") or {}
            title = str(vi.get("title") or "")
            sub = str(vi.get("subtitle") or "")
            authors = ", ".join(vi.get("authors") or [])
            pub = str(vi.get("publishedDate") or "")
            yr = int(pub[:4]) if len(pub) >= 4 and pub[:4].isdigit() else 0
            cats = vi.get("categories") or []
            genre = str(cats[0]) if cats else "Audiobook"
            imgs = vi.get("imageLinks") or {}
            cov = str(imgs.get("thumbnail") or imgs.get("smallThumbnail") or "").replace("http://", "https://")
            out.append(
                MetadataCandidate(
                    source="Google Books",
                    title=title,
                    artist=authors,
                    album=f"{title} — {sub}" if sub else title,
                    album_artist=authors,
                    genre=genre,
                    year=yr,
                    description=str(vi.get("description") or ""),
                    cover_url=cov,
                    media_kind="audiobook",
                )
            )
        return out

    # ---------------- Einheitlicher Dispatcher & Cover-Download ----------------
    def search_by_source(
        self,
        source_key: str,
        query: str,
        season: int = 0,
        episode: int = 0,
    ) -> list[MetadataCandidate]:
        if source_key == "tmdb_movie":
            return self.search_tmdb(query, media_type="movie")
        if source_key == "tmdb_tv":
            return self.search_tmdb(query, media_type="tv", season=season, episode=episode)
        if source_key == "musicbrainz":
            return self.search_musicbrainz(query)
        if source_key == "audiodb":
            return self.search_audiodb(query)
        if source_key == "itunes_music":
            return self.search_itunes(query, entity="song")
        if source_key == "openlibrary":
            return self.search_openlibrary(query)
        if source_key == "googlebooks":
            return self.search_google_books(query)
        if source_key == "itunes_book":
            return self.search_itunes(query, entity="audiobook")
        return []

    def download_cover_to_cache(self, url: str, cache_dir: Optional[Path] = None) -> Optional[Path]:
        if not url:
            return None
        try:
            r = self.session.get(url, timeout=self.timeout)
            if not r.ok or not r.content:
                return None
            ctype = (r.headers.get("Content-Type") or "").lower()
            ext = ".png" if "png" in ctype else ".jpg"
            digest = hashlib.sha1(url.encode("utf-8") + r.content[:4096]).hexdigest()[:20]
            dest_dir = cache_dir if cache_dir else (default_data_dir() / "artwork_cache")
            dest_dir.mkdir(parents=True, exist_ok=True)
            out = dest_dir / f"fetched_{digest}{ext}"
            out.write_bytes(r.content)
            return out
        except Exception:
            return None
