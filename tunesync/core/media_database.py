"""Abwärtskompatible Erweiterungen der TuneSync-Mediathek für die Weboberfläche."""

from __future__ import annotations

import json
import math
from contextlib import closing
from typing import Any

from .database import Database


class MediaDatabase(Database):
    def _init_schema(self) -> None:
        super()._init_schema()
        additions = {
            'tracks': {'loved': 'INTEGER DEFAULT 0', 'played': 'INTEGER DEFAULT 0',
                       'playback_position_sec': 'REAL DEFAULT 0.0'},
            'podcast_episodes': {'last_played_at': 'TEXT'},
            'playlists': {'description': "TEXT DEFAULT ''", 'folder': "TEXT DEFAULT ''",
                          'cover_path': "TEXT DEFAULT ''"},
        }
        with closing(self._connect()) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            for table, fields in additions.items():
                existing = {r['name'] for r in conn.execute(f'PRAGMA table_info({table})')}
                for name, definition in fields.items():
                    if name not in existing:
                        conn.execute(f'ALTER TABLE {table} ADD COLUMN {name} {definition}')

    def get_json_setting(self, key: str, default: Any = None) -> Any:
        try:
            return json.loads(self.get_setting(key, ''))
        except (TypeError, ValueError):
            return default

    def set_json_setting(self, key: str, value: Any) -> None:
        self.set_setting(key, json.dumps(value, ensure_ascii=False, allow_nan=False))

    def update_listening(self, items: list[tuple[str, int]], *, loved: bool | None = None,
                         played: bool | None = None, position: float | None = None) -> None:
        """Änderungen an gemischten Auswahlen gemeinsam speichern oder zurückrollen."""
        if loved is not None and type(loved) is not bool or played is not None and type(played) is not bool:
            raise ValueError('Ungültiger Wiedergabestatus.')
        if position is not None and (not math.isfinite(position) or position < 0):
            raise ValueError('Ungültige Hörposition.')
        with closing(self._connect()) as conn, conn:
            for kind, num in items:
                table, heart = {'t': ('tracks', 'loved'), 'e': ('podcast_episodes', 'favorited')}[kind]
                values = {}
                if loved is not None:
                    values[heart] = int(loved)
                if played is not None:
                    values.update(played=int(played), playback_position_sec=0)
                if position is not None:
                    values['playback_position_sec'] = position
                if not values:
                    raise ValueError('Keine Änderung angegeben.')
                fields = ', '.join(f'{name} = ?' for name in values)
                cur = conn.execute(f'UPDATE {table} SET {fields} WHERE id = ?', (*values.values(), num))
                if not cur.rowcount:
                    raise ValueError('Eintrag wurde nicht gefunden.')

    def record_play(self, kind: str, num: int) -> None:
        if kind == 't':
            self.increment_play_count(num)
        elif kind == 'e':
            with closing(self._connect()) as conn, conn:
                conn.execute('UPDATE podcast_episodes SET last_played_at = ? WHERE id = ?', (self.now_iso(), num))
        else:
            raise ValueError('Nicht abspielbar.')

    def save_playlist(self, name: str, track_ids: list[int], playlist_id: int | None = None,
                      description: str = '', folder: str = '') -> int:
        """Normale Playlists: keine stillen Teilimporte, keine Umwandlung intelligenter Listen."""
        if not name.strip():
            raise ValueError('Bitte einen Playlist-Namen eingeben.')
        with closing(self._connect()) as conn, conn:
            if playlist_id is None:
                cur = conn.execute('INSERT INTO playlists (name, description, folder, created_at) VALUES (?, ?, ?, ?)',
                                   (name.strip(), description, folder, self.now_iso()))
                playlist_id = int(cur.lastrowid)
            else:
                cur = conn.execute('UPDATE playlists SET name=?, description=?, folder=? WHERE id=? AND is_smart=0',
                                   (name.strip(), description, folder, playlist_id))
                if not cur.rowcount:
                    raise ValueError('Playlist fehlt oder ist intelligent.')
                conn.execute('DELETE FROM playlist_tracks WHERE playlist_id=?', (playlist_id,))
            conn.executemany('INSERT INTO playlist_tracks (playlist_id, track_id, position) VALUES (?, ?, ?)',
                             ((playlist_id, tid, i) for i, tid in enumerate(dict.fromkeys(track_ids), 1)))
            return playlist_id

    def playlist_contents(self, tracks: list[dict]) -> list[dict]:
        with closing(self._connect()) as conn:
            conn.execute('BEGIN')
            lists = [dict(row) for row in conn.execute('SELECT * FROM playlists ORDER BY name COLLATE NOCASE')]
            members = {pl['id']: [] for pl in lists}
            for row in conn.execute('SELECT playlist_id, track_id FROM playlist_tracks ORDER BY playlist_id, position'):
                members[row['playlist_id']].append(row['track_id'])
        for pl in lists:
            pl['ids'] = members[pl['id']]
            if pl['is_smart']:
                spec = json.loads(pl['smart_rules_json'] or '{}')
                matches = self.evaluate_smart_playlist(spec, _candidate_tracks=tracks.copy())
                pl['ids'] = [t['id'] for t in matches]
        return lists
