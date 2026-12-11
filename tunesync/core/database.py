"""SQLite-Datenbankverwaltung für Mediathek, Playlists, Podcasts und Apple-Geräteprofile."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional


def default_data_dir() -> Path:
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg) if xdg else Path.home() / ".local" / "share"
    d = base / "tunesync"
    d.mkdir(parents=True, exist_ok=True)
    return d


def default_podcast_dir() -> Path:
    music = Path.home() / "Podcasts" / "TuneSync"
    music.mkdir(parents=True, exist_ok=True)
    return music


class Database:
    """Thread-sichere SQLite-Verwaltung für TuneSync."""

    def __init__(self, db_path: Optional[Path | str] = None) -> None:
        self.db_path = Path(db_path) if db_path else (default_data_dir() / "tunesync.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.execute("PRAGMA journal_mode = WAL;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS tracks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    file_path TEXT UNIQUE NOT NULL,
                    title TEXT NOT NULL,
                    artist TEXT DEFAULT 'Unbekannter Künstler',
                    album TEXT DEFAULT 'Unbekanntes Album',
                    album_artist TEXT DEFAULT '',
                    genre TEXT DEFAULT '',
                    track_number INTEGER DEFAULT 0,
                    year INTEGER DEFAULT 0,
                    duration_sec REAL DEFAULT 0.0,
                    bitrate_kbps INTEGER DEFAULT 0,
                    file_size INTEGER DEFAULT 0,
                    media_kind TEXT DEFAULT 'music', -- music, audiobook, video
                    play_count INTEGER DEFAULT 0,
                    rating INTEGER DEFAULT 0,        -- 0..5 Sterne wie iTunes
                    checked INTEGER DEFAULT 1,       -- Häkchen wie iTunes (für Sync)
                    added_at TEXT NOT NULL,
                    last_played_at TEXT DEFAULT NULL
                );

                CREATE TABLE IF NOT EXISTS playlists (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    is_smart INTEGER DEFAULT 0,
                    smart_rules_json TEXT DEFAULT '{}',
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS playlist_tracks (
                    playlist_id INTEGER NOT NULL REFERENCES playlists(id) ON DELETE CASCADE,
                    track_id INTEGER NOT NULL REFERENCES tracks(id) ON DELETE CASCADE,
                    position INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (playlist_id, track_id)
                );

                CREATE TABLE IF NOT EXISTS podcasts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    feed_url TEXT UNIQUE NOT NULL,
                    title TEXT NOT NULL,
                    author TEXT DEFAULT '',
                    description TEXT DEFAULT '',
                    artwork_url TEXT DEFAULT '',
                    artwork_local TEXT DEFAULT '',
                    category TEXT DEFAULT '',
                    auto_download INTEGER DEFAULT 1,      -- Neue Folgen automatisch laden
                    keep_rule TEXT DEFAULT 'unplayed',    -- all, unplayed, last_3, last_5, last_10
                    delete_played INTEGER DEFAULT 0,      -- Gespielte automatisch entfernen
                    refresh_interval_min INTEGER DEFAULT 60,
                    last_checked_at TEXT DEFAULT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS podcast_episodes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    podcast_id INTEGER NOT NULL REFERENCES podcasts(id) ON DELETE CASCADE,
                    guid TEXT NOT NULL,
                    title TEXT NOT NULL,
                    subtitle TEXT DEFAULT '',
                    description TEXT DEFAULT '',
                    pub_date TEXT DEFAULT '',
                    pub_timestamp REAL DEFAULT 0.0,
                    audio_url TEXT NOT NULL,
                    local_path TEXT DEFAULT '',
                    file_size INTEGER DEFAULT 0,
                    duration_sec REAL DEFAULT 0.0,
                    played INTEGER DEFAULT 0,             -- 0 = ungespielt (blauer Punkt), 1 = gespielt
                    playback_position_sec REAL DEFAULT 0.0,
                    downloaded INTEGER DEFAULT 0,         -- 0 = Cloud, 1 = Lokal geladen, 2 = Lädt...
                    favorited INTEGER DEFAULT 0,
                    UNIQUE(podcast_id, guid)
                );

                CREATE TABLE IF NOT EXISTS podcast_stations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    only_unplayed INTEGER NOT NULL DEFAULT 0,
                    max_episodes INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS podcast_station_members (
                    station_id INTEGER NOT NULL REFERENCES podcast_stations(id) ON DELETE CASCADE,
                    podcast_id INTEGER NOT NULL REFERENCES podcasts(id) ON DELETE CASCADE,
                    position INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (station_id, podcast_id)
                );
                CREATE INDEX IF NOT EXISTS idx_station_members_podcast
                    ON podcast_station_members(podcast_id, station_id);

                CREATE TABLE IF NOT EXISTS device_profiles (
                    udid TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    device_class TEXT NOT NULL,           -- ios_modern, ipod_classic
                    model_name TEXT DEFAULT '',
                    product_version TEXT DEFAULT '',
                    target_ios_app TEXT DEFAULT 'org.videolan.vlc-ios',
                    auto_sync_on_connect INTEGER DEFAULT 1,
                    sync_music INTEGER DEFAULT 1,
                    sync_music_mode TEXT DEFAULT 'all',   -- all, checked, selected_playlists
                    selected_playlists_json TEXT DEFAULT '[]',
                    sync_podcasts INTEGER DEFAULT 1,
                    sync_podcasts_mode TEXT DEFAULT 'unplayed', -- all_downloaded, unplayed, last_3, last_5
                    selected_podcasts_json TEXT DEFAULT '[]',
                    podcast_selection_mode TEXT NOT NULL DEFAULT 'all', -- all oder selected; selected + leere Liste = keine Sendungen
                    remove_played_podcasts_on_sync INTEGER DEFAULT 1,
                    last_sync_at TEXT DEFAULT NULL
                );

                CREATE TABLE IF NOT EXISTS sync_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    udid TEXT NOT NULL,
                    device_name TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    finished_at TEXT DEFAULT NULL,
                    status TEXT NOT NULL,
                    files_copied INTEGER DEFAULT 0,
                    files_removed INTEGER DEFAULT 0,
                    summary TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS device_synced_items (
                    udid TEXT NOT NULL,
                    item_type TEXT NOT NULL,          -- 'episode' oder 'track'
                    item_id INTEGER NOT NULL,
                    device_rel_path TEXT NOT NULL,
                    synced_at TEXT NOT NULL,
                    PRIMARY KEY (udid, item_type, item_id)
                );

                CREATE INDEX IF NOT EXISTS idx_tracks_kind_sort
                    ON tracks(media_kind, artist COLLATE NOCASE, album COLLATE NOCASE, track_number, title COLLATE NOCASE);
                CREATE INDEX IF NOT EXISTS idx_tracks_kind_checked_sort
                    ON tracks(media_kind, checked, artist COLLATE NOCASE, album COLLATE NOCASE, track_number, title COLLATE NOCASE);
                CREATE INDEX IF NOT EXISTS idx_playlist_tracks_track
                    ON playlist_tracks(track_id);
                CREATE INDEX IF NOT EXISTS idx_episodes_published
                    ON podcast_episodes(pub_timestamp DESC, id DESC);
                CREATE INDEX IF NOT EXISTS idx_episodes_podcast_published
                    ON podcast_episodes(podcast_id, pub_timestamp DESC, id DESC);
                CREATE INDEX IF NOT EXISTS idx_episodes_podcast_unplayed_published
                    ON podcast_episodes(podcast_id, played, pub_timestamp DESC, id DESC);
                """
            )
            # Standard-Einstellungen initialisieren
            defaults = {
                "ui_language": "de",
                "api_key_tmdb": "",
                "api_key_audiodb": "2",
                "api_key_googlebooks": "",
                "podcast_download_dir": str(default_podcast_dir()),
                "podcast_check_interval_min": "30",
                "podcast_global_auto_download": "1",
                "music_watch_dirs": json.dumps([str(Path.home() / "Music")]),
                "auto_sync_devices": "1",
                "close_to_tray": "1",
                "eq_preset": "Flat",
                "eq_bands_json": json.dumps([0] * 10),
                "crossfade_sec": "0",
            }
            for k, v in defaults.items():
                conn.execute(
                    "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                    (k, v),
                )
            # Schema-Migrationen (v1.1 – v2.1)
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(tracks)").fetchall()}
            if "artwork_path" not in cols:
                conn.execute("ALTER TABLE tracks ADD COLUMN artwork_path TEXT DEFAULT ''")
            if "lyrics" not in cols:
                conn.execute("ALTER TABLE tracks ADD COLUMN lyrics TEXT DEFAULT ''")
            if "comment" not in cols:
                conn.execute("ALTER TABLE tracks ADD COLUMN comment TEXT DEFAULT ''")
            if "show_name" not in cols:
                conn.execute("ALTER TABLE tracks ADD COLUMN show_name TEXT DEFAULT ''")
            if "season_number" not in cols:
                conn.execute("ALTER TABLE tracks ADD COLUMN season_number INTEGER DEFAULT 0")
            if "episode_number" not in cols:
                conn.execute("ALTER TABLE tracks ADD COLUMN episode_number INTEGER DEFAULT 0")
            if "episode_id" not in cols:
                conn.execute("ALTER TABLE tracks ADD COLUMN episode_id TEXT DEFAULT ''")

            dev_cols = {r["name"] for r in conn.execute("PRAGMA table_info(device_profiles)").fetchall()}
            if "podcast_selection_mode" not in dev_cols:
                conn.execute(
                    "ALTER TABLE device_profiles ADD COLUMN podcast_selection_mode TEXT NOT NULL DEFAULT 'all'"
                )
                # Alte Profile interpretierten eine nichtleere Auswahl als explizite Sendungsauswahl;
                # diese Semantik beim Upgrade bewahren. Eine leere Liste bleibt „alle“.
                if "selected_podcasts_json" in dev_cols:
                    rows = conn.execute(
                        "SELECT udid, selected_podcasts_json FROM device_profiles"
                    ).fetchall()
                    for row in rows:
                        try:
                            selected = json.loads(row["selected_podcasts_json"] or "[]")
                        except (TypeError, ValueError):
                            selected = []
                        if isinstance(selected, list) and selected:
                            conn.execute(
                                "UPDATE device_profiles SET podcast_selection_mode = 'selected' WHERE udid = ?",
                                (row["udid"],),
                            )
            if "two_way_status_sync" not in dev_cols:
                conn.execute("ALTER TABLE device_profiles ADD COLUMN two_way_status_sync INTEGER DEFAULT 1")
            if "transcode_for_device" not in dev_cols:
                conn.execute("ALTER TABLE device_profiles ADD COLUMN transcode_for_device INTEGER DEFAULT 0")
            if "transcode_bitrate_kbps" not in dev_cols:
                conn.execute("ALTER TABLE device_profiles ADD COLUMN transcode_bitrate_kbps INTEGER DEFAULT 192")
            if "sync_videos" not in dev_cols:
                conn.execute("ALTER TABLE device_profiles ADD COLUMN sync_videos INTEGER DEFAULT 1")
            if "sync_videos_mode" not in dev_cols:
                conn.execute("ALTER TABLE device_profiles ADD COLUMN sync_videos_mode TEXT DEFAULT 'all'")
            if "sync_audiobooks" not in dev_cols:
                conn.execute("ALTER TABLE device_profiles ADD COLUMN sync_audiobooks INTEGER DEFAULT 1")
            if "sync_audiobooks_mode" not in dev_cols:
                conn.execute("ALTER TABLE device_profiles ADD COLUMN sync_audiobooks_mode TEXT DEFAULT 'all'")

    @staticmethod
    def now_iso() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")

    # ---------------- Settings ----------------
    def get_setting(self, key: str, default: str = "") -> str:
        with self._connect() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    # ---------------- Tracks & Mediathek ----------------
    def upsert_track(self, meta: dict[str, Any]) -> int:
        now = self.now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO tracks (
                    file_path, title, artist, album, album_artist, genre,
                    track_number, year, duration_sec, bitrate_kbps, file_size,
                    media_kind, artwork_path, lyrics, comment,
                    show_name, season_number, episode_number, episode_id,
                    checked, added_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(file_path) DO UPDATE SET
                    title = excluded.title,
                    artist = excluded.artist,
                    album = excluded.album,
                    album_artist = excluded.album_artist,
                    genre = excluded.genre,
                    track_number = excluded.track_number,
                    year = excluded.year,
                    duration_sec = excluded.duration_sec,
                    bitrate_kbps = excluded.bitrate_kbps,
                    file_size = excluded.file_size,
                    media_kind = excluded.media_kind,
                    show_name = CASE WHEN excluded.show_name != '' THEN excluded.show_name ELSE tracks.show_name END,
                    season_number = CASE WHEN excluded.season_number > 0 THEN excluded.season_number ELSE tracks.season_number END,
                    episode_number = CASE WHEN excluded.episode_number > 0 THEN excluded.episode_number ELSE tracks.episode_number END,
                    episode_id = CASE WHEN excluded.episode_id != '' THEN excluded.episode_id ELSE tracks.episode_id END,
                    artwork_path = CASE WHEN excluded.artwork_path != '' THEN excluded.artwork_path ELSE tracks.artwork_path END
                RETURNING id
                """,
                (
                    str(meta["file_path"]),
                    meta.get("title") or Path(meta["file_path"]).stem,
                    meta.get("artist") or "Unbekannter Künstler",
                    meta.get("album") or "Unbekanntes Album",
                    meta.get("album_artist") or "",
                    meta.get("genre") or "",
                    int(meta.get("track_number") or 0),
                    int(meta.get("year") or 0),
                    float(meta.get("duration_sec") or 0.0),
                    int(meta.get("bitrate_kbps") or 0),
                    int(meta.get("file_size") or 0),
                    meta.get("media_kind") or "music",
                    meta.get("artwork_path") or "",
                    meta.get("lyrics") or "",
                    meta.get("comment") or "",
                    meta.get("show_name") or "",
                    int(meta.get("season_number") or 0),
                    int(meta.get("episode_number") or 0),
                    meta.get("episode_id") or "",
                    int(meta.get("checked", 1)),
                    now,
                ),
            )
            row = cur.fetchone()
            return int(row["id"])

    def list_tracks(
        self,
        media_kind: Optional[str] = None,
        search: str = "",
        playlist_id: Optional[int] = None,
        only_checked: bool = False,
    ) -> list[dict[str, Any]]:
        if playlist_id is not None:
            pl = self.get_playlist(playlist_id)
            if pl and pl.get("is_smart"):
                res = self.evaluate_smart_playlist(playlist_id, search=search)
                if only_checked:
                    res = [t for t in res if t.get("checked")]
                return res

        query = "SELECT t.* FROM tracks t "
        params: list[Any] = []
        where: list[str] = []

        if playlist_id is not None:
            query += "JOIN playlist_tracks pt ON pt.track_id = t.id "
            where.append("pt.playlist_id = ?")
            params.append(playlist_id)

        if media_kind:
            where.append("t.media_kind = ?")
            params.append(media_kind)

        if only_checked:
            where.append("t.checked = 1")

        if search.strip():
            s = f"%{search.strip()}%"
            where.append("(t.title LIKE ? OR t.artist LIKE ? OR t.album LIKE ? OR t.genre LIKE ?)")
            params.extend([s, s, s, s])

        if where:
            query += "WHERE " + " AND ".join(where) + " "

        if playlist_id is not None:
            query += "ORDER BY pt.position ASC, t.artist COLLATE NOCASE, t.album COLLATE NOCASE, t.track_number ASC"
        else:
            query += "ORDER BY t.artist COLLATE NOCASE, t.album COLLATE NOCASE, t.track_number ASC, t.title COLLATE NOCASE"

        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def list_albums(self, media_kind: str = "music", search: str = "") -> list[dict[str, Any]]:
        """Gruppiert Titel nach Album für die iTunes Cover-Grid-Ansicht."""
        where = ["media_kind = ?"]
        params: list[Any] = [media_kind]
        if search.strip():
            s = f"%{search.strip()}%"
            where.append("(album LIKE ? OR artist LIKE ? OR title LIKE ?)")
            params.extend([s, s, s])
        sql = f"""
            SELECT
                album,
                COALESCE(NULLIF(album_artist, ''), artist) AS artist,
                MAX(year) AS year,
                COUNT(id) AS track_count,
                SUM(duration_sec) AS total_duration_sec,
                MAX(artwork_path) AS artwork_path
            FROM tracks
            WHERE {' AND '.join(where)}
            GROUP BY album, COALESCE(NULLIF(album_artist, ''), artist)
            ORDER BY artist COLLATE NOCASE, album COLLATE NOCASE
        """
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

    def get_library_storage_totals(self) -> dict[str, int]:
        """Gibt Mediengrößen aggregiert zurück, ohne vollständige Track-/Episodenlisten zu laden."""
        totals = {"music": 0, "video": 0, "audiobook": 0, "podcasts": 0}
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT media_kind, COALESCE(SUM(file_size), 0) AS total_bytes FROM tracks GROUP BY media_kind"
            ).fetchall()
            for row in rows:
                kind = str(row["media_kind"] or "")
                if kind in totals:
                    totals[kind] = int(row["total_bytes"] or 0)
            row = conn.execute(
                "SELECT COALESCE(SUM(file_size), 0) AS total_bytes FROM podcast_episodes"
            ).fetchone()
            totals["podcasts"] = int(row["total_bytes"] or 0)
        return totals

    def list_latest_episodes_by_podcast(self, only_unplayed: bool = False) -> dict[int, dict[str, Any]]:
        """Liefert je Podcast genau die neueste Episode in einer Abfrage statt N Einzelabfragen."""
        unplayed_clause = " AND e2.played = 0" if only_unplayed else ""
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT e.*, p.title AS podcast_title, p.author AS podcast_author
                FROM podcasts p
                JOIN podcast_episodes e ON e.id = (
                    SELECT e2.id
                    FROM podcast_episodes e2
                    WHERE e2.podcast_id = p.id{unplayed_clause}
                    ORDER BY e2.pub_timestamp DESC, e2.id DESC
                    LIMIT 1
                )
                """
            ).fetchall()
            return {int(row["podcast_id"]): dict(row) for row in rows}

    def set_podcast_local_artwork(self, podcast_id: int, local_img_path: str) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE podcasts SET artwork_local = ? WHERE id = ?", (local_img_path, podcast_id))

    def set_track_checked(self, track_id: int, checked: bool) -> None:
        with self._connect() as conn:
            conn.execute("UPDATE tracks SET checked = ? WHERE id = ?", (1 if checked else 0, track_id))

    def set_track_rating(self, track_id: int, rating: int) -> None:
        rating = max(0, min(5, int(rating)))
        with self._connect() as conn:
            conn.execute("UPDATE tracks SET rating = ? WHERE id = ?", (rating, track_id))

    def increment_play_count(self, track_id: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE tracks SET play_count = play_count + 1, last_played_at = ? WHERE id = ?",
                (self.now_iso(), track_id),
            )

    def get_track(self, track_id: int) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM tracks WHERE id = ?", (track_id,)).fetchone()
            return dict(row) if row else None

    def update_track_metadata(self, track_id: int, fields: dict[str, Any]) -> None:
        """Aktualisiert Titel-/Video-/Hörbuch-Metadaten (Strg+I Dialog) in der SQLite-Datenbank."""
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE tracks
                SET title = ?, artist = ?, album = ?, album_artist = ?,
                    genre = ?, year = ?, track_number = ?, rating = ?,
                    media_kind = CASE WHEN ? != '' THEN ? ELSE media_kind END,
                    lyrics = ?, comment = ?,
                    show_name = ?, season_number = ?, episode_number = ?, episode_id = ?,
                    artwork_path = CASE WHEN ? != '' THEN ? ELSE artwork_path END
                WHERE id = ?
                """,
                (
                    fields.get("title") or "Unbekannter Titel",
                    fields.get("artist") or "Unbekannter Künstler",
                    fields.get("album") or "Unbekanntes Album",
                    fields.get("album_artist") or "",
                    fields.get("genre") or "",
                    int(fields.get("year") or 0),
                    int(fields.get("track_number") or 0),
                    max(0, min(5, int(fields.get("rating") or 0))),
                    fields.get("media_kind") or "",
                    fields.get("media_kind") or "",
                    fields.get("lyrics") or "",
                    fields.get("comment") or "",
                    fields.get("show_name") or "",
                    int(fields.get("season_number") or 0),
                    int(fields.get("episode_number") or 0),
                    fields.get("episode_id") or "",
                    fields.get("artwork_path") or "",
                    fields.get("artwork_path") or "",
                    track_id,
                ),
            )

    def set_track_play_count(self, track_id: int, new_count: int) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE tracks SET play_count = ?, last_played_at = ? WHERE id = ?",
                (max(0, int(new_count)), self.now_iso(), track_id),
            )

    def delete_track(self, track_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM tracks WHERE id = ?", (track_id,))

    # ---------------- Playlists & Intelligente Wiedergabelisten (Smart Playlists) ----------------
    def create_playlist(self, name: str) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO playlists (name, is_smart, smart_rules_json, created_at) VALUES (?, 0, '{}', ?) RETURNING id",
                (name.strip() or "Neue Wiedergabeliste", self.now_iso()),
            )
            return int(cur.fetchone()["id"])

    def create_smart_playlist(self, name: str, rules_payload: dict[str, Any]) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO playlists (name, is_smart, smart_rules_json, created_at) VALUES (?, 1, ?, ?) RETURNING id",
                (name.strip() or "Intelligente Liste", json.dumps(rules_payload), self.now_iso()),
            )
            return int(cur.fetchone()["id"])

    def update_smart_playlist(self, playlist_id: int, name: str, rules_payload: dict[str, Any]) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE playlists SET name = ?, is_smart = 1, smart_rules_json = ? WHERE id = ?",
                (name.strip(), json.dumps(rules_payload), playlist_id),
            )

    def get_playlist(self, playlist_id: int) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM playlists WHERE id = ?", (playlist_id,)).fetchone()
            return dict(row) if row else None

    def evaluate_smart_playlist(
        self,
        playlist_or_spec: int | dict[str, Any],
        search: str = "",
        _candidate_tracks: Optional[list[dict[str, Any]]] = None,
    ) -> list[dict[str, Any]]:
        """Wertet eine Intelligente Wiedergabeliste (ID oder Regel-Dict) dynamisch gegen alle Tracks aus."""
        if isinstance(playlist_or_spec, dict):
            spec = playlist_or_spec
        else:
            pl = self.get_playlist(int(playlist_or_spec))
            if not pl or not pl.get("is_smart"):
                return self.list_tracks(playlist_id=int(playlist_or_spec), search=search)
            spec = json.loads(pl.get("smart_rules_json") or "{}")

        match_mode = spec.get("match", "all")  # "all" (UND) oder "any" (ODER)
        rules: list[dict[str, Any]] = spec.get("rules", [])
        limit_count = int(spec.get("limit") or 0)
        sort_by = spec.get("sort_by", "recently_added")
        only_chk = bool(spec.get("only_checked", False))

        if _candidate_tracks is None:
            candidates = self.list_tracks(search=search, only_checked=only_chk)
        else:
            candidates = _candidate_tracks
            if only_chk:
                candidates = [t for t in candidates if t.get("checked")]
            if search.strip():
                needle = search.strip().lower()
                candidates = [
                    t for t in candidates
                    if any(needle in str(t.get(key) or "").lower() for key in ("title", "artist", "album", "genre"))
                ]

        def _check_rule(t: dict[str, Any], r: dict[str, Any]) -> bool:
            field = r.get("field", "genre")
            op = r.get("op", "contains")
            val = r.get("value", "")

            if field in ("title", "artist", "album", "genre", "media_kind"):
                actual_s = str(t.get(field) or "").lower()
                target_s = str(val).lower().strip()
                if op == "contains":
                    return target_s in actual_s
                if op == "not_contains":
                    return target_s not in actual_s
                if op in ("is", "=="):
                    return actual_s == target_s
                if op in ("is_not", "!="):
                    return actual_s != target_s
                if op == "starts_with":
                    return actual_s.startswith(target_s)
                return True

            if field in ("rating", "play_count", "year", "duration_sec", "bitrate_kbps"):
                actual_n = float(t.get(field) or 0)
                try:
                    target_n = float(val)
                except (ValueError, TypeError):
                    target_n = 0.0
                if op in (">=", "gte"):
                    return actual_n >= target_n
                if op in ("<=", "lte"):
                    return actual_n <= target_n
                if op in ("==", "is"):
                    return actual_n == target_n
                if op in ("!=", "is_not"):
                    return actual_n != target_n
                if op in (">", "gt"):
                    return actual_n > target_n
                if op in ("<", "lt"):
                    return actual_n < target_n
            return True

        matched: list[dict[str, Any]] = []
        for tr in candidates:
            if not rules:
                matched.append(tr)
            elif match_mode == "any":
                if any(_check_rule(tr, r) for r in rules):
                    matched.append(tr)
            else:
                if all(_check_rule(tr, r) for r in rules):
                    matched.append(tr)

        if sort_by in ("rating_desc", "highest_rated"):
            matched.sort(key=lambda x: (int(x.get("rating") or 0), int(x.get("play_count") or 0)), reverse=True)
        elif sort_by == "most_played":
            matched.sort(key=lambda x: int(x.get("play_count") or 0), reverse=True)
        elif sort_by == "least_played":
            matched.sort(key=lambda x: int(x.get("play_count") or 0))
        elif sort_by == "year_desc":
            matched.sort(key=lambda x: int(x.get("year") or 0), reverse=True)
        elif sort_by in ("artist_asc", "artist"):
            matched.sort(key=lambda x: (str(x.get("artist") or "").lower(), str(x.get("title") or "").lower()))
        elif sort_by == "title":
            matched.sort(key=lambda x: str(x.get("title") or "").lower())
        elif sort_by == "random":
            import random
            random.shuffle(matched)
        else:
            matched.sort(key=lambda x: str(x.get("date_added") or x.get("added_at") or ""), reverse=True)

        if limit_count > 0:
            matched = matched[:limit_count]
        return matched

    def list_playlists(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT p.*, COUNT(pt.track_id) AS track_count
                FROM playlists p
                LEFT JOIN playlist_tracks pt ON pt.playlist_id = p.id
                GROUP BY p.id
                ORDER BY p.is_smart DESC, p.name COLLATE NOCASE
                """
            ).fetchall()
            result = [dict(r) for r in rows]
        smart_items = [item for item in result if item.get("is_smart")]
        if smart_items:
            # Smart-Listen teilen einen einzigen Track-Snapshot; zuvor wurde die Mediathek je Liste
            # erneut vollständig aus SQLite geladen, was Sidebar-Aufbau mit vielen Regeln bremste.
            candidates = self.list_tracks()
            for item in smart_items:
                try:
                    spec = json.loads(item.get("smart_rules_json") or "{}")
                except (TypeError, ValueError):
                    spec = {}
                item["track_count"] = len(
                    self.evaluate_smart_playlist(spec, _candidate_tracks=candidates)
                )
        return result

    def delete_playlist(self, playlist_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM playlists WHERE id = ?", (playlist_id,))

    def add_track_to_playlist(self, playlist_id: int, track_id: int) -> None:
        with self._connect() as conn:
            pos_row = conn.execute(
                "SELECT COALESCE(MAX(position), 0) + 1 AS next_pos FROM playlist_tracks WHERE playlist_id = ?",
                (playlist_id,),
            ).fetchone()
            conn.execute(
                "INSERT OR IGNORE INTO playlist_tracks (playlist_id, track_id, position) VALUES (?, ?, ?)",
                (playlist_id, track_id, int(pos_row["next_pos"])),
            )

    # ---------------- Podcasts & Episoden ----------------
    def upsert_podcast(self, data: dict[str, Any]) -> int:
        now = self.now_iso()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO podcasts (
                    feed_url, title, author, description, artwork_url, artwork_local,
                    category, auto_download, keep_rule, delete_played,
                    last_checked_at, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(feed_url) DO UPDATE SET
                    title = excluded.title,
                    author = excluded.author,
                    description = excluded.description,
                    artwork_url = CASE WHEN excluded.artwork_url != '' THEN excluded.artwork_url ELSE podcasts.artwork_url END,
                    artwork_local = CASE WHEN excluded.artwork_local != '' THEN excluded.artwork_local ELSE podcasts.artwork_local END,
                    category = CASE WHEN excluded.category != '' THEN excluded.category ELSE podcasts.category END,
                    last_checked_at = excluded.last_checked_at
                RETURNING id
                """,
                (
                    data["feed_url"].strip(),
                    data.get("title") or "Unbenannter Podcast",
                    data.get("author") or "",
                    data.get("description") or "",
                    data.get("artwork_url") or "",
                    data.get("artwork_local") or "",
                    data.get("category") or "",
                    int(data.get("auto_download", 1)),
                    data.get("keep_rule", "unplayed"),
                    int(data.get("delete_played", 0)),
                    now,
                    now,
                ),
            )
            return int(cur.fetchone()["id"])

    def update_podcast_settings(
        self,
        podcast_id: int,
        auto_download: bool,
        keep_rule: str,
        delete_played: bool,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE podcasts
                SET auto_download = ?, keep_rule = ?, delete_played = ?
                WHERE id = ?
                """,
                (1 if auto_download else 0, keep_rule, 1 if delete_played else 0, podcast_id),
            )

    def delete_podcast(self, podcast_id: int) -> list[str]:
        """Löscht ein Podcast-Abo und gibt lokale Dateipfade zum Aufräumen zurück."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT local_path FROM podcast_episodes WHERE podcast_id = ? AND local_path != ''",
                (podcast_id,),
            ).fetchall()
            paths = [r["local_path"] for r in rows]
            conn.execute("DELETE FROM podcasts WHERE id = ?", (podcast_id,))
            return paths

    def list_podcasts(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT p.*,
                    COUNT(e.id) AS episode_count,
                    SUM(CASE WHEN e.played = 0 THEN 1 ELSE 0 END) AS unplayed_count,
                    SUM(CASE WHEN e.downloaded = 1 THEN 1 ELSE 0 END) AS downloaded_count
                FROM podcasts p
                LEFT JOIN podcast_episodes e ON e.podcast_id = p.id
                GROUP BY p.id
                ORDER BY p.title COLLATE NOCASE
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def get_podcast(self, podcast_id: int) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM podcasts WHERE id = ?", (podcast_id,)).fetchone()
            return dict(row) if row else None

    # ---------------- Podcast-Stationen (dynamische Sendungsgruppen) ----------------
    def create_podcast_station(
        self,
        name: str,
        podcast_ids: list[int],
        only_unplayed: bool = False,
        max_episodes: int = 0,
    ) -> int:
        clean_name = name.strip() or "Podcast Station"
        unique_ids = list(dict.fromkeys(int(pid) for pid in podcast_ids))
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO podcast_stations (name, only_unplayed, max_episodes, created_at) VALUES (?, ?, ?, ?) RETURNING id",
                (clean_name, 1 if only_unplayed else 0, max(0, int(max_episodes)), self.now_iso()),
            )
            station_id = int(cur.fetchone()["id"])
            conn.executemany(
                "INSERT OR IGNORE INTO podcast_station_members (station_id, podcast_id, position) VALUES (?, ?, ?)",
                [(station_id, pid, pos) for pos, pid in enumerate(unique_ids)],
            )
            return station_id

    def update_podcast_station(
        self,
        station_id: int,
        name: str,
        podcast_ids: list[int],
        only_unplayed: bool = False,
        max_episodes: int = 0,
    ) -> None:
        clean_name = name.strip() or "Podcast Station"
        unique_ids = list(dict.fromkeys(int(pid) for pid in podcast_ids))
        with self._connect() as conn:
            conn.execute(
                "UPDATE podcast_stations SET name = ?, only_unplayed = ?, max_episodes = ? WHERE id = ?",
                (clean_name, 1 if only_unplayed else 0, max(0, int(max_episodes)), station_id),
            )
            conn.execute("DELETE FROM podcast_station_members WHERE station_id = ?", (station_id,))
            conn.executemany(
                "INSERT OR IGNORE INTO podcast_station_members (station_id, podcast_id, position) VALUES (?, ?, ?)",
                [(station_id, pid, pos) for pos, pid in enumerate(unique_ids)],
            )

    def delete_podcast_station(self, station_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM podcast_stations WHERE id = ?", (station_id,))

    def get_podcast_station(self, station_id: int) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM podcast_stations WHERE id = ?", (station_id,)).fetchone()
            if not row:
                return None
            station = dict(row)
            station["podcast_ids"] = [
                int(item[0])
                for item in conn.execute(
                    "SELECT podcast_id FROM podcast_station_members WHERE station_id = ? ORDER BY position, podcast_id",
                    (station_id,),
                ).fetchall()
            ]
            return station

    def list_podcast_stations(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT s.*,
                    COUNT(DISTINCT m.podcast_id) AS podcast_count,
                    COUNT(e.id) AS episode_count,
                    COALESCE(SUM(CASE WHEN e.played = 0 THEN 1 ELSE 0 END), 0) AS unplayed_count
                FROM podcast_stations s
                LEFT JOIN podcast_station_members m ON m.station_id = s.id
                LEFT JOIN podcast_episodes e ON e.podcast_id = m.podcast_id
                GROUP BY s.id
                ORDER BY s.name COLLATE NOCASE
                """
            ).fetchall()
            return [dict(row) for row in rows]

    def list_station_episodes(self, station_id: int, only_unplayed: bool = False, search: str = "") -> list[dict[str, Any]]:
        station = self.get_podcast_station(station_id)
        if not station:
            return []
        where = ["m.station_id = ?"]
        params: list[Any] = [station_id]
        if only_unplayed or station.get("only_unplayed"):
            where.append("e.played = 0")
        if search.strip():
            pattern = f"%{search.strip()}%"
            where.append("(e.title LIKE ? OR p.title LIKE ? OR e.description LIKE ?)")
            params.extend([pattern, pattern, pattern])
        limit_clause = ""
        if int(station.get("max_episodes") or 0) > 0:
            limit_clause = " LIMIT ?"
            params.append(int(station["max_episodes"]))
        with self._connect() as conn:
            rows = conn.execute(
                f"""
                SELECT e.*, p.title AS podcast_title, p.author AS podcast_author,
                       p.artwork_local AS podcast_artwork
                FROM podcast_station_members m
                JOIN podcasts p ON p.id = m.podcast_id
                JOIN podcast_episodes e ON e.podcast_id = p.id
                WHERE {' AND '.join(where)}
                ORDER BY e.pub_timestamp DESC, e.id DESC{limit_clause}
                """,
                params,
            ).fetchall()
            return [dict(row) for row in rows]

    def upsert_episode(self, podcast_id: int, ep: dict[str, Any]) -> tuple[int, bool]:
        """Fügt eine Episode ein oder aktualisiert Metadaten. Gibt (id, is_new) zurück."""
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT id FROM podcast_episodes WHERE podcast_id = ? AND guid = ?",
                (podcast_id, ep["guid"]),
            ).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE podcast_episodes
                    SET title = ?, subtitle = ?, description = ?, pub_date = ?,
                        pub_timestamp = ?, audio_url = ?,
                        duration_sec = CASE WHEN ? > 0 THEN ? ELSE duration_sec END,
                        file_size = CASE WHEN ? > 0 THEN ? ELSE file_size END
                    WHERE id = ?
                    """,
                    (
                        ep["title"],
                        ep.get("subtitle", ""),
                        ep.get("description", ""),
                        ep.get("pub_date", ""),
                        float(ep.get("pub_timestamp", 0.0)),
                        ep["audio_url"],
                        float(ep.get("duration_sec", 0.0)),
                        float(ep.get("duration_sec", 0.0)),
                        int(ep.get("file_size", 0)),
                        int(ep.get("file_size", 0)),
                        int(existing["id"]),
                    ),
                )
                return int(existing["id"]), False

            cur = conn.execute(
                """
                INSERT INTO podcast_episodes (
                    podcast_id, guid, title, subtitle, description,
                    pub_date, pub_timestamp, audio_url, file_size, duration_sec,
                    played, downloaded
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
                RETURNING id
                """,
                (
                    podcast_id,
                    ep["guid"],
                    ep["title"],
                    ep.get("subtitle", ""),
                    ep.get("description", ""),
                    ep.get("pub_date", ""),
                    float(ep.get("pub_timestamp", 0.0)),
                    ep["audio_url"],
                    int(ep.get("file_size", 0)),
                    float(ep.get("duration_sec", 0.0)),
                    int(ep.get("played", 0)),
                ),
            )
            return int(cur.fetchone()["id"]), True

    def list_episodes(
        self,
        podcast_id: Optional[int] = None,
        only_unplayed: bool = False,
        only_downloaded: bool = False,
        search: str = "",
    ) -> list[dict[str, Any]]:
        query = """
            SELECT e.*, p.title AS podcast_title, p.author AS podcast_author,
                   p.artwork_local AS podcast_artwork
            FROM podcast_episodes e
            JOIN podcasts p ON p.id = e.podcast_id
        """
        where: list[str] = []
        params: list[Any] = []

        if podcast_id is not None:
            where.append("e.podcast_id = ?")
            params.append(podcast_id)
        if only_unplayed:
            where.append("e.played = 0")
        if only_downloaded:
            where.append("e.downloaded = 1 AND e.local_path != ''")
        if search.strip():
            s = f"%{search.strip()}%"
            where.append("(e.title LIKE ? OR p.title LIKE ? OR e.description LIKE ?)")
            params.extend([s, s, s])

        if where:
            query += "WHERE " + " AND ".join(where) + " "

        query += "ORDER BY e.pub_timestamp DESC, e.id DESC"
        with self._connect() as conn:
            rows = conn.execute(query, params).fetchall()
            return [dict(r) for r in rows]

    def get_episode(self, episode_id: int) -> Optional[dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT e.*, p.title AS podcast_title, p.author AS podcast_author,
                       p.artwork_local AS podcast_artwork
                FROM podcast_episodes e
                JOIN podcasts p ON p.id = e.podcast_id
                WHERE e.id = ?
                """,
                (episode_id,),
            ).fetchone()
            return dict(row) if row else None

    def mark_episode_downloaded(self, episode_id: int, local_path: str, file_size: int = 0) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE podcast_episodes
                SET downloaded = ?, local_path = ?,
                    file_size = CASE WHEN ? > 0 THEN ? ELSE file_size END
                WHERE id = ?
                """,
                (1 if local_path else 0, local_path, file_size, file_size, episode_id),
            )

    def mark_episode_played(self, episode_id: int, played: bool, position_sec: float = 0.0) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE podcast_episodes SET played = ?, playback_position_sec = ? WHERE id = ?",
                (1 if played else 0, position_sec, episode_id),
            )

    # ---------------- Apple-Geräteprofile ----------------
    def get_or_create_device_profile(
        self,
        udid: str,
        name: str,
        device_class: str,
        model_name: str = "",
        product_version: str = "",
    ) -> dict[str, Any]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM device_profiles WHERE udid = ?", (udid,)).fetchone()
            if row:
                conn.execute(
                    """
                    UPDATE device_profiles
                    SET name = ?, model_name = CASE WHEN ? != '' THEN ? ELSE model_name END,
                        product_version = CASE WHEN ? != '' THEN ? ELSE product_version END
                    WHERE udid = ?
                    """,
                    (name, model_name, model_name, product_version, product_version, udid),
                )
                return dict(conn.execute("SELECT * FROM device_profiles WHERE udid = ?", (udid,)).fetchone())

            conn.execute(
                """
                INSERT INTO device_profiles (udid, name, device_class, model_name, product_version)
                VALUES (?, ?, ?, ?, ?)
                """,
                (udid, name, device_class, model_name, product_version),
            )
            return dict(conn.execute("SELECT * FROM device_profiles WHERE udid = ?", (udid,)).fetchone())

    def save_device_profile(self, profile: dict[str, Any]) -> None:
        selection_mode = profile.get("podcast_selection_mode")
        if selection_mode not in ("all", "selected"):
            # Kompatibel zu älteren Aufrufern: ohne Modus bedeutet eine nichtleere ID-Liste „ausgewählt“.
            selection_mode = "selected" if profile.get("selected_podcasts") else "all"
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE device_profiles
                SET target_ios_app = ?,
                    auto_sync_on_connect = ?,
                    sync_music = ?,
                    sync_music_mode = ?,
                    selected_playlists_json = ?,
                    sync_videos = ?,
                    sync_videos_mode = ?,
                    sync_audiobooks = ?,
                    sync_audiobooks_mode = ?,
                    sync_podcasts = ?,
                    sync_podcasts_mode = ?,
                    selected_podcasts_json = ?,
                    podcast_selection_mode = ?,
                    remove_played_podcasts_on_sync = ?,
                    two_way_status_sync = ?,
                    transcode_for_device = ?,
                    transcode_bitrate_kbps = ?
                WHERE udid = ?
                """,
                (
                    profile.get("target_ios_app", "org.videolan.vlc-ios"),
                    1 if profile.get("auto_sync_on_connect", True) else 0,
                    1 if profile.get("sync_music", True) else 0,
                    profile.get("sync_music_mode", "all"),
                    json.dumps(profile.get("selected_playlists", [])),
                    1 if profile.get("sync_videos", True) else 0,
                    profile.get("sync_videos_mode", "all"),
                    1 if profile.get("sync_audiobooks", True) else 0,
                    profile.get("sync_audiobooks_mode", "all"),
                    1 if profile.get("sync_podcasts", True) else 0,
                    profile.get("sync_podcasts_mode", "unplayed"),
                    json.dumps(profile.get("selected_podcasts", [])),
                    selection_mode,
                    1 if profile.get("remove_played_podcasts_on_sync", True) else 0,
                    1 if profile.get("two_way_status_sync", True) else 0,
                    1 if profile.get("transcode_for_device", False) else 0,
                    int(profile.get("transcode_bitrate_kbps", 192)),
                    profile["udid"],
                ),
            )

    # ---------------- Zwei-Wege-Sync-Manifest (Device Synced Items) ----------------
    def list_device_synced_items(self, udid: str, item_type: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM device_synced_items WHERE udid = ? AND item_type = ?",
                (udid, item_type),
            ).fetchall()
            return [dict(r) for r in rows]

    def replace_device_synced_items(self, udid: str, item_type: str, entries: list[tuple[int, str]]) -> None:
        now = self.now_iso()
        with self._connect() as conn:
            conn.execute(
                "DELETE FROM device_synced_items WHERE udid = ? AND item_type = ?",
                (udid, item_type),
            )
            conn.executemany(
                """
                INSERT INTO device_synced_items (udid, item_type, item_id, device_rel_path, synced_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                [(udid, item_type, int(item_id), rel_p, now) for item_id, rel_p in entries],
            )

    def record_sync_log(
        self,
        udid: str,
        device_name: str,
        status: str,
        files_copied: int,
        files_removed: int,
        summary: str,
    ) -> None:
        now = self.now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO sync_logs (udid, device_name, started_at, finished_at, status, files_copied, files_removed, summary)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (udid, device_name, now, now, status, files_copied, files_removed, summary),
            )
            conn.execute("UPDATE device_profiles SET last_sync_at = ? WHERE udid = ?", (now, udid))

    def list_sync_logs(self, udid: Optional[str] = None, limit: int = 25) -> list[dict[str, Any]]:
        with self._connect() as conn:
            if udid:
                rows = conn.execute(
                    "SELECT * FROM sync_logs WHERE udid = ? ORDER BY id DESC LIMIT ?",
                    (udid, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM sync_logs ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [dict(r) for r in rows]
