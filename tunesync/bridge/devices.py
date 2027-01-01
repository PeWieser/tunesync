"""Geräteübersicht und lokaler Soll/Ist-Vergleich, ohne Aufruf von sync_device."""

from __future__ import annotations

import plistlib
import re
from datetime import datetime
from pathlib import Path

from ..core.apple_sync import AppleDeviceManager


class DeviceService:
    def __init__(self, db):
        self.db = db
        self.manager = AppleDeviceManager(db)
        self.connected = {}

    def scan(self):
        devices = self.manager.detect_devices()
        self.connected = {d.udid: d for d in devices if d.udid}
        return [dict(udid=d.udid, name=d.name, model=d.model_name, version=d.product_version,
                     deviceClass=d.device_class, paired=d.paired, battery=d.battery_percent,
                     charging=d.battery_charging or d.external_power_connected,
                     free=d.free_bytes if d.storage_available_known else None, total=d.total_bytes,
                     backupBlocked=self.manager.ios_backup2_block_reason(d) or '')
                for d in self.connected.values()]

    def device(self, udid):
        if not isinstance(udid, str) or udid not in self.connected:
            raise ValueError('Gerät nicht verbunden. Bitte erneut suchen.')
        return self.connected[udid]

    def preview(self, udid):
        d = self.device(udid)
        if not d.paired or d.device_class not in ('ios_modern', 'ipod_classic'):
            raise ValueError('Für dieses Gerät steht kein geprüfter Abgleich zur Verfügung.')
        self.db.get_or_create_device_profile(d.udid, d.name, d.device_class, d.model_name, d.product_version)
        plan = self.manager.build_sync_plan(udid)
        profile = plan['profile']
        result = dict(target=profile['target_ios_app'] if d.device_class == 'ios_modern' else d.name,
                      added=[], removed=[], missing=[], retained=0, playlists=[name for name, _ in plan['playlists']])
        for kind, paths, source in [('track', plan['tracks'], 'file_path'), ('episode', plan['episodes'], 'local_path')]:
            previous = {item['item_id']: item['device_rel_path'] for item in self.db.list_device_synced_items(udid, kind)}
            chosen = {row['id'] for row in paths}
            for row in paths:
                if not Path(row[source]).is_file():
                    result['missing'].append(row['title'])
                elif row['id'] not in previous:
                    result['added'].append(row['title'])
                else:
                    result['retained'] += 1
            for num, relative in previous.items():
                if num not in chosen:
                    result['removed'].append(relative)
        return result

    def _backup_device(self, udid):
        d = self.device(udid)
        reason = self.manager.ios_backup2_block_reason(d)
        if reason:
            raise ValueError(reason)
        if not re.fullmatch('[A-Za-z0-9-]+', d.udid):
            raise ValueError('Ungültige Gerätekennung.')
        return d

    def backup(self, udid, parent):
        d = self._backup_device(udid)
        target = Path(parent) / datetime.now().strftime('TuneSync-%Y%m%d-%H%M%S-%f')
        target.mkdir(mode=0o700, exist_ok=False)
        ok, message = self.manager.create_ios_backup(d, target)
        if not ok:
            raise RuntimeError(message or 'Backup fehlgeschlagen.')
        return str(target)

    def restore(self, udid, directory, confirm, backup_parent=None):
        """Nur aus der nativen Oberfläche aufrufen, nicht direkt über QWebChannel."""
        d = self._backup_device(udid)
        root = Path(directory).resolve(strict=True)
        source = root / udid
        if not source.is_dir() or source.is_symlink():
            raise ValueError('Kein Backup dieses Geräts im ausgewählten Ordner.')
        def read(name):
            path = source / name
            if not path.is_file() or path.is_symlink():
                raise ValueError('Backup-Metadaten fehlen.')
            with path.open('rb') as stream:
                data = plistlib.load(stream)
            if not isinstance(data, dict):
                raise ValueError('Ungültige Backup-Metadaten.')
            return data
        info, status = read('Info.plist'), read('Status.plist')
        if info.get('Target Identifier') != udid or status.get('SnapshotState') != 'finished':
            raise ValueError('Backup unvollständig oder für ein anderes Gerät erstellt.')
        if read('Manifest.plist').get('IsEncrypted', True):
            raise ValueError('Verschlüsselte Backups werden hier noch nicht unterstützt.')
        manifest = source / 'Manifest.db'
        if not manifest.is_file() or manifest.is_symlink() or not manifest.stat().st_size:
            raise ValueError('Backup-Index fehlt.')
        if backup_parent:
            parent = Path(backup_parent).resolve(strict=True)
            if parent.is_relative_to(source):
                raise ValueError('Sicherheitskopie außerhalb des zu lesenden Backups ablegen.')
            self.backup(udid, parent)
        if confirm(d, source, info.get('Last Backup Date')) is not True:
            return False
        # Nach dem Dialog eine Trennung oder fehlende Kopplung erneut prüfen.
        self.scan()
        current = self._backup_device(udid)
        if (current.model_name, current.product_version) != (d.model_name, d.product_version):
            raise ValueError('Gerätedaten haben sich geändert. Vorgang abgebrochen.')
        ok, message = self.manager.restore_ios_backup(current, root)
        if not ok:
            raise RuntimeError(message or 'Wiederherstellung fehlgeschlagen.')
        return True
