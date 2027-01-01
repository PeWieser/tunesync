import sqlite3

import pytest

from tunesync.core.database import Database
from tunesync.core.media_database import MediaDatabase


def test_migrate_24_preserves_library_and_reopens(tmp_path):
    path = tmp_path / 'library.db'
    old = Database(path)
    tid = old.upsert_track({'file_path': '/music/track.mp3'})
    old.set_track_rating(tid, 4)
    old.increment_play_count(tid)
    pid = old.create_playlist('Vorhanden')
    old.add_track_to_playlist(pid, tid)
    pod = old.upsert_podcast({'feed_url': 'https://example.org/rss'})
    eid, _ = old.upsert_episode(pod, {'guid': 'episode', 'title': 'Folge', 'audio_url': 'https://example.org/a'})
    old.mark_episode_played(eid, False, 21.5)
    db = MediaDatabase(path)
    assert db.get_track(tid)['rating'] == 4
    assert db.get_track(tid)['play_count'] == 1
    assert db.get_episode(eid)['playback_position_sec'] == 21.5
    assert db.playlist_contents(db.list_tracks())[0]['ids'] == [tid]
    db.update_listening([('t', tid), ('e', eid)], loved=True)
    db.update_listening([('t', tid)], position=33.5)
    db.record_play('e', eid)
    db.set_json_setting('ui_prefs', {'name': 'Bücher'})
    db = MediaDatabase(path)
    assert db.get_track(tid)['playback_position_sec'] == 33.5
    assert db.get_track(tid)['loved'] == 1
    assert db.get_episode(eid)['favorited'] == 1
    assert db.get_episode(eid)['last_played_at']
    assert db.get_json_setting('ui_prefs')['name'] == 'Bücher'
    db.update_listening([('t', tid), ('e', eid)], played=True)
    assert db.get_episode(eid)['playback_position_sec'] == db.get_track(tid)['playback_position_sec'] == 0
    assert Database(path).get_playlist(pid)['name'] == 'Vorhanden'


def test_playlist_order_rollback_and_smart_guard(tmp_path):
    db = MediaDatabase(tmp_path / 'library.db')
    a, b = [db.upsert_track({'file_path': name}) for name in ('a.mp3', 'b.mp3')]
    pid = db.save_playlist('Liste', [b, a, b], folder='Musik')
    with pytest.raises(sqlite3.IntegrityError):
        db.save_playlist('Unvollständig', [a, 999], pid)
    assert db.get_playlist(pid)['folder'] == 'Musik'
    assert [t['id'] for t in db.list_tracks(playlist_id=pid)] == [b, a]
    smart = db.create_smart_playlist('Regel', {'rules': [], 'limit': 1})
    with pytest.raises(ValueError):
        db.save_playlist('Keine Regel', [], smart)
    assert db.get_playlist(smart)['is_smart']
    assert len(next(p for p in db.playlist_contents(db.list_tracks()) if p['id'] == smart)['ids']) == 1
    db.save_playlist('Leer', [], pid)
    assert db.list_tracks(playlist_id=pid) == []


def test_mixed_edit_rejects_partial_update(tmp_path):
    db = MediaDatabase(tmp_path / 'library.db')
    tid = db.upsert_track({'file_path': 'a.mp3'})
    with pytest.raises(ValueError):
        db.update_listening([('t', tid), ('e', 999)], loved=True)
    assert not db.get_track(tid)['loved']
    for position in (-1, float('inf'), float('nan')):
        with pytest.raises(ValueError):
            db.update_listening([('t', tid)], position=position)
