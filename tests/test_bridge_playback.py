from unittest.mock import Mock

import pytest

from tunesync.bridge.api import BackendAPI
from tunesync.bridge.playback import Playback
from tunesync.core.media_database import MediaDatabase


def test_player_events_and_persisted_progress(tmp_path):
    db = MediaDatabase(tmp_path / 'db')
    api = BackendAPI(db)
    audio = tmp_path / 'one.mp3'
    audio.touch()
    db.upsert_track({'file_path': str(audio), 'duration_sec': 30})
    player, emit, video = Mock(), Mock(), Mock()
    playback = Playback(api, player, emit, video)
    playback.play('t:1', 8)
    player.play_source.assert_called_once_with(str(audio), 30, 8)
    assert db.get_track(1)['play_count'] == 0
    player.state = 'playing'
    player.current_position = 9.5
    playback.position(9)
    playback.position(9.5)
    playback.pause()
    assert db.get_track(1)['playback_position_sec'] == 9.5
    assert db.get_track(1)['play_count'] == 1
    playback.ended()
    playback.stop()
    assert db.get_track(1)['playback_position_sec'] == 0
    assert db.get_track(1)['played']
    assert ('player.ended', {'id': 't:1'}) in [c.args for c in emit.call_args_list]
    with pytest.raises(ValueError):
        playback.play('t:99')
    player.play_source.assert_called_once()
