import json

import pytest

from tunesync.bridge.api import BackendAPI
from tunesync.core.media_database import MediaDatabase


@pytest.fixture
def api(tmp_path):
    return BackendAPI(MediaDatabase(tmp_path / 'library.db'))


def invoke(api, method, **args):
    response = json.loads(api.dispatch_json(method, json.dumps(args)))
    assert response['ok'], response
    return response['result']


def test_empty_library_and_dispatch_boundary(api):
    data = invoke(api, 'library.snapshot')
    assert data['songs'] == data['playlists'] == data['albums'] == []
    for name, raw in [('__dict__', '{}'), ('library.snapshot', '['), ('library.snapshot', '[]'),
                      ('library.setRating', '{"id":"p:1","rating":3}'), ('library.setLoved', '{}'),
                      ('devices.restore', '{}'), ('devices.sync', '{}')]:
        assert not json.loads(api.dispatch_json(name, raw))['ok']


def test_album_grouping_and_playlist_round_trip(api, tmp_path):
    for n in (2, 1):
        api.db.upsert_track(dict(file_path=f'{n}.mp3', artist=f'Gast {n}', album_artist='Band', album='LP', track_number=n))
    api.db.upsert_track(dict(file_path='show.mp4', media_kind='video', show_name='Serie', season_number=1, episode_number=4))
    invoke(api, 'library.setRating', id='t:1', rating=5)
    invoke(api, 'library.setChecked', id='t:2', checked=False)
    invoke(api, 'prefs.save', prefs={'theme': 'dark'})
    saved = invoke(api, 'playlists.save', list={'title': 'Neu', 'ids': ['t:2', 't:1', 't:2']})
    data = invoke(BackendAPI(MediaDatabase(api.db.db_path)), 'library.snapshot')
    assert data['playlists'] == [saved]
    assert saved['ids'] == ['t:2', 't:1']
    assert data['prefs'] == {'theme': 'dark'}
    assert data['ratings'] == {'t:1': 5}
    assert not next(s for s in data['songs'] if s['id'] == 't:2')['checked']
    assert {a['medium']: a['ids'] for a in data['albums']} == {'music': ['t:2', 't:1'], 'tv': ['t:3']}
    for bad in (['e:1'], ['t:3', 't:999'], ['t:0'], ['p:2'], None):
        raw = json.dumps({'list': {**saved, 'ids': bad}})
        assert not json.loads(api.dispatch_json('playlists.save', raw))['ok']
    assert invoke(api, 'library.snapshot')['playlists'] == [saved]


def test_episode_and_track_with_equal_numeric_id(api, tmp_path):
    api.db.upsert_track({'file_path': str(tmp_path / 'missing.mp3')})
    pod = api.db.upsert_podcast({'feed_url': 'https://example.org/feed', 'title': 'Podcast'})
    ep, _ = api.db.upsert_episode(pod, dict(title='Folge', guid='one', audio_url='https://example.org/audio.mp3'))
    invoke(api, 'library.setLoved', ids=['e:1', 't:1'], loved=True)
    invoke(api, 'library.setPosition', id='e:1', time=24)
    data = invoke(api, 'library.snapshot')
    assert data['likes'] == ['t:1', 'e:1']
    assert data['positions'] == {'e:1': 24}
    assert api.media_source('e:1')[0] == 'https://example.org/audio.mp3'
    with pytest.raises(ValueError):
        api.media_source('t:1')
    path = tmp_path / 'local.mp3'
    path.touch()
    api.db.mark_episode_downloaded(ep, str(path))
    assert api.media_source('e:1')[0] == str(path)
    invoke(api, 'library.markPlayed', ids=['e:1'], played=True)
    data = invoke(api, 'library.snapshot')
    assert data['completed'] == data['downloaded'] == ['e:1']
    assert data['positions'] == {}
