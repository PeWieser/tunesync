import plistlib
from unittest.mock import Mock

import pytest

from tunesync.bridge.devices import DeviceService
from tunesync.core.apple_sync import AppleDevice
from tunesync.core.media_database import MediaDatabase


@pytest.fixture
def service(tmp_path, monkeypatch):
    svc = DeviceService(MediaDatabase(tmp_path / 'db'))
    device = AppleDevice('abc-123', 'Telefon', 'ios_modern', 'iPhone8,1', '15.8.8',
                         free_bytes=0, storage_available_known=True)
    monkeypatch.setattr(svc.manager, 'detect_devices', Mock(return_value=[device]))
    monkeypatch.setattr(svc.manager, 'sync_device', Mock(side_effect=AssertionError('Kein Schreibzugriff')))
    monkeypatch.setattr(svc.manager, 'restore_ios_backup', Mock(return_value=(True, '')))
    monkeypatch.setattr(svc.manager, 'create_ios_backup', Mock(return_value=(True, '')))
    assert svc.scan()[0]['free'] == 0
    return svc


def test_preview_only_compares_local_records(service, tmp_path):
    track = tmp_path / 'music.mp3'
    track.touch()
    service.db.upsert_track({'file_path': str(track), 'title': 'Musik'})
    service.db.upsert_track({'file_path': str(tmp_path / 'missing.mp3'), 'title': 'Fehlt'})
    service.db.replace_device_synced_items('abc-123', 'track', [(35, 'Music/alt.mp3')])
    preview = service.preview('abc-123')
    assert preview['added'] == ['Musik']
    assert preview['removed'] == ['Music/alt.mp3']
    assert preview['missing'] == ['Fehlt']
    assert service.db.list_device_synced_items('abc-123', 'track')[0]['item_id'] == 35
    service.device('abc-123').device_class = 'ios_legacy'
    with pytest.raises(ValueError):
        service.preview('abc-123')
    service.manager.sync_device.assert_not_called()


def backup(root, identifier='abc-123'):
    path = root / 'abc-123'
    path.mkdir()
    for name, data in [('Info', {'Target Identifier': identifier}), ('Status', {'SnapshotState': 'finished'}),
                       ('Manifest', {'IsEncrypted': False})]:
        (path / f'{name}.plist').write_bytes(plistlib.dumps(data))
    (path / 'Manifest.db').write_bytes(b'index')


def test_restore_requires_matching_backup_and_explicit_confirmation(service, tmp_path):
    backup(tmp_path)
    assert not service.restore('abc-123', tmp_path, lambda *_: False)
    assert not service.restore('abc-123', tmp_path, lambda *_: 'yes')
    service.manager.restore_ios_backup.assert_not_called()
    assert service.restore('abc-123', tmp_path, lambda *_: True, tmp_path)
    service.manager.create_ios_backup.assert_called_once()
    service.manager.restore_ios_backup.assert_called_once_with(service.device('abc-123'), tmp_path)


def test_reject_foreign_backup(service, tmp_path):
    backup(tmp_path, 'different')
    with pytest.raises(ValueError):
        service.restore('abc-123', tmp_path, lambda *_: True)
    service.manager.restore_ios_backup.assert_not_called()


def test_no_restore_after_disconnect_or_failed_safety_backup(service, tmp_path):
    backup(tmp_path)
    service.manager.create_ios_backup.return_value = False, 'Abbruch'
    with pytest.raises(RuntimeError):
        service.restore('abc-123', tmp_path, lambda *_: True, tmp_path)
    service.manager.detect_devices.return_value = []
    with pytest.raises(ValueError):
        service.restore('abc-123', tmp_path, lambda *_: True)
    service.manager.restore_ios_backup.assert_not_called()
