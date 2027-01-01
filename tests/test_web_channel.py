import json

import pytest

from tunesync.bridge.api import BackendAPI
from tunesync.core.media_database import MediaDatabase


def test_qt_resource_and_real_channel_dispatch(tmp_path):
    pytest.importorskip('PyQt6.QtWebEngineWidgets', exc_type=ImportError)
    from PyQt6.QtCore import QFile, QUrl
    from tunesync.ui.web_shell import Assets, Channel
    assert QFile.exists(':/qtwebchannel/qwebchannel.js')
    db = MediaDatabase(tmp_path / 'db')
    channel = Channel(BackendAPI(db))
    assert json.loads(channel.call('library.snapshot', '{}'))['result']['songs'] == []
    events = []
    channel.event.connect(lambda name, payload: events.append((name, json.loads(payload))))
    channel.send('library.changed', {'title': 'Hörbücher'})
    assert events == [('library.changed', {'title': 'Hörbücher'})]
    assets = Assets(db, None)
    for address in ['tunesync://app/../main.py', 'tunesync://art/t/123', 'tunesync://other/index.html']:
        with pytest.raises(FileNotFoundError):
            assets.resource(QUrl(address))
