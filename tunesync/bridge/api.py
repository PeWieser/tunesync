"""JSON-Schnittstelle für die lokale TuneSync-Oberfläche. Keine Qt-Abhängigkeit."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from urllib.parse import quote

from ..core.media_database import MediaDatabase


def parse_ui_id(value: str, kinds=('t', 'e')) -> tuple[str, int]:
    match = re.fullmatch(r'(t|e|pl|p):([1-9][0-9]{0,18})', str(value))
    if not match or match[1] not in kinds or int(match[2]) > 2**63 - 1:
        raise ValueError('Ungültige Medienkennung.')
    return match[1], int(match[2])


def items(ids, kinds=('t', 'e')):
    if not isinstance(ids, list):
        raise ValueError('Eine Liste von Medienkennungen wird benötigt.')
    return [parse_ui_id(value, kinds) for value in ids]


def medium(t):
    if t['media_kind'] == 'audiobook':
        return 'book'
    if t['media_kind'] == 'video':
        return 'tv' if t['show_name'] and (t['season_number'] or t['episode_number']) else 'film'
    return 'music'


def album_of(t, media):
    artist = (t['album_artist'] or t['artist'] or '').strip() or 'Unbekannter Künstler'
    title = t['album'] or 'Unbekanntes Album'
    identity = (artist, title)
    if media == 'film':
        title, identity = t['title'], (str(t['id']),)
    if media == 'tv':
        title = t['show_name'] + (f", Staffel {t['season_number']}" if t['season_number'] else '')
        identity = (title,)
    key = ':'.join(quote(s.strip().casefold(), safe='') for s in identity)
    return f'a:{media}:{key}', title, artist


class BackendAPI:
    def __init__(self, db: MediaDatabase):
        self.db = db
        # Nur explizit registrierte Methoden sind aus JavaScript erreichbar.
        self.handlers = {
            'library.snapshot': self.snapshot,
            'library.setLoved': self.set_loved,
            'library.markPlayed': self.mark_played,
            'library.setPosition': self.set_position,
            'library.setRating': self.set_rating,
            'library.setChecked': self.set_checked,
            'playlists.save': self.save_playlist,
            'prefs.save': lambda prefs: self.save_options('ui_prefs', prefs),
            'state.save': lambda state: self.save_options('ui_state', state),
        }

    def dispatch_json(self, method: str, raw: str = '') -> str:
        try:
            args = json.loads(raw or '{}')
            if not isinstance(args, dict) or method not in self.handlers:
                raise ValueError('Unbekannter Aufruf oder ungültige Parameter.')
            result = self.handlers[method](**args)
            return json.dumps({'ok': True, 'result': result}, ensure_ascii=False, allow_nan=False)
        except (TypeError, ValueError, OSError, RuntimeError, sqlite3.Error) as exc:
            return json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False)

    def snapshot(self):
        songs, albums, likes, ratings, counts = [], {}, [], {}, {}
        completed, downloaded, positions, history = [], [], {}, []

        def listen(row, sid):
            if row['played']:
                completed.append(sid)
            if row['playback_position_sec']:
                positions[sid] = row['playback_position_sec']
            if row['last_played_at']:
                history.append((row['last_played_at'], sid))

        tracks = self.db.list_tracks()
        for t in tracks:
            sid = f"t:{t['id']}"
            media = medium(t)
            aid, title, artist = album_of(t, media)
            cover = f"tunesync://art/t/{t['id']}" if t['artwork_path'] else ''
            album = albums.setdefault(aid, dict(id=aid, title=title, artist=artist, ids=[],
                                                genre=t['genre'], year=0, medium=media, cover=cover))
            album['ids'].append(sid)
            album['cover'] = album['cover'] or cover
            album['year'] = max(album['year'], t['year'] or 0)
            songs.append(dict(id=sid, title=t['title'], artist=t['artist'], album=title, albumId=aid,
                              medium=media, genre=t['genre'], year=t['year'], cover=cover,
                              duration=t['duration_sec'], size=t['file_size'], bitrate=t['bitrate_kbps'],
                              number=t['episode_number'] if media == 'tv' else t['track_number'],
                              added=t['added_at'], checked=bool(t['checked']), local=True,
                              video=media in ('tv', 'film'), lyrics=t['lyrics'], comments=t['comment']))
            if t['loved']:
                likes.append(sid)
            if t['rating']:
                ratings[sid] = t['rating']
            if t['play_count']:
                counts[sid] = t['play_count']
            listen(t, sid)
        order = {s['id']: (s['number'] or 10000, s['title'].casefold()) for s in songs}
        for album in albums.values():
            album['ids'].sort(key=order.get)

        for pod in self.db.list_podcasts():
            aid = f"p:{pod['id']}"
            cover = f"tunesync://art/p/{pod['id']}" if pod['artwork_local'] else ''
            albums[aid] = dict(id=aid, title=pod['title'], artist=pod['author'], ids=[],
                               medium='podcast', year=0, genre=pod['category'], cover=cover)
        for ep in self.db.list_episodes():
            sid, aid = f"e:{ep['id']}", f"p:{ep['podcast_id']}"
            if aid not in albums:  # Abonnement wurde parallel hinzugefügt
                continue
            album = albums[aid]
            album['ids'].append(sid)
            local = bool(ep['downloaded'] == 1 and ep['local_path'])
            songs.append(dict(id=sid, title=ep['title'], albumId=aid, album=album['title'],
                              artist=album['artist'], cover=album['cover'], genre=album['genre'],
                              medium='podcast', number=len(album['ids']), duration=ep['duration_sec'],
                              added=ep['pub_date'], year=0, size=ep['file_size'], local=local))
            if ep['favorited']:
                likes.append(sid)
            if local:
                downloaded.append(sid)
            listen(ep, sid)
        playlists = [dict(id=f"pl:{p['id']}", title=p['name'], ids=[f't:{i}' for i in p['ids']],
                          smart=bool(p['is_smart']), folder=p['folder'], description=p['description'])
                     for p in self.db.playlist_contents(tracks)]
        return dict(songs=songs, albums=list(albums.values()), playlists=playlists, likes=likes,
                    folders=sorted({pl['folder'] for pl in playlists if pl['folder']}),
                    counts=counts, ratings=ratings, positions=positions, completed=completed,
                    downloaded=downloaded, history=[sid for _, sid in sorted(history, reverse=True)[:200]],
                    prefs=self.db.get_json_setting('ui_prefs', {}), state=self.db.get_json_setting('ui_state', {}))

    def save_options(self, key, options):
        if not isinstance(options, dict):
            raise ValueError('Ungültige Einstellungen.')
        self.db.set_json_setting(key, options)

    def set_loved(self, ids, loved: bool):
        self.db.update_listening(items(ids), loved=loved)

    def mark_played(self, ids, played: bool):
        self.db.update_listening(items(ids), played=played)

    def set_position(self, id: str, time: float):
        self.db.update_listening([parse_ui_id(id)], position=float(time))

    def _track_id(self, id):
        _, num = parse_ui_id(id, ('t',))
        if not self.db.get_track(num):
            raise ValueError('Titel nicht gefunden.')
        return num

    def set_rating(self, id: str, rating: int):
        if type(rating) is not int or not 0 <= rating <= 5:
            raise ValueError('Bitte 0 bis 5 Sterne wählen.')
        self.db.set_track_rating(self._track_id(id), rating)

    def set_checked(self, id: str, checked: bool):
        if type(checked) is not bool:
            raise ValueError('Ungültige Auswahl.')
        self.db.set_track_checked(self._track_id(id), checked)

    def save_playlist(self, list):
        if not isinstance(list, dict) or not isinstance(list.get('title'), str) or list.get('rule') or list.get('smart'):
            raise ValueError('Nur normale Playlists können hier gespeichert werden.')
        pid = parse_ui_id(list['id'], ('pl',))[1] if 'id' in list else None
        ids = [num for _, num in items(list.get('ids'), ('t',))]
        title = list['title'].strip()
        folder, description = list.get('folder', ''), list.get('description', '')
        if not isinstance(folder, str) or not isinstance(description, str):
            raise ValueError('Ungültige Playlist-Angaben.')
        pid = self.db.save_playlist(title, ids, pid, description, folder)
        return dict(id=f'pl:{pid}', title=title, ids=[f't:{i}' for i in dict.fromkeys(ids)],
                    folder=folder, description=description, smart=False)

    def media_source(self, id: str):
        kind, num = parse_ui_id(id)
        row = self.db.get_track(num) if kind == 't' else self.db.get_episode(num)
        if row:
            path = row['file_path'] if kind == 't' else row['local_path']
            if path and Path(path).is_file():
                return path, row['duration_sec'] or 0
            if kind == 'e' and row['audio_url'].startswith(('https://', 'http://')):
                return row['audio_url'], row['duration_sec'] or 0
        raise ValueError('Keine abspielbare Datei oder Podcast-Quelle gefunden.')
