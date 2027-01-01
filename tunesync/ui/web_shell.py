"""Qt WebEngine als optionale Oberfläche: python -m tunesync.ui.web_shell [--db PFAD]."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

from PyQt6.QtCore import (QBuffer, QFile, QIODevice, QObject, Qt, QThreadPool, QUrl,
                          pyqtSignal, pyqtSlot)
from PyQt6.QtWebChannel import QWebChannel
from PyQt6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile, QWebEngineScript,
                                   QWebEngineUrlRequestJob, QWebEngineUrlScheme, QWebEngineUrlSchemeHandler)
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication, QFileDialog, QMainWindow, QMessageBox

from .. import __app_id__
from ..bridge.api import BackendAPI, parse_ui_id
from ..bridge.devices import DeviceService
from ..bridge.playback import Playback
from ..core.library import ALL_MEDIA_EXTENSIONS, MediaLibraryManager
from ..core.media_database import MediaDatabase
from ..core.player import AudioPlayerBackend
from ..core.podcasts import PodcastEngine

WEB = Path(__file__).resolve().parent / 'web'
ENTRY = 'tunesync://app/index.html'
MIME = {'.html': b'text/html', '.js': b'application/javascript', '.css': b'text/css'}


def register_scheme():
    scheme = QWebEngineUrlScheme(b'tunesync')
    scheme.setSyntax(QWebEngineUrlScheme.Syntax.Host)
    flags = QWebEngineUrlScheme.Flag
    scheme.setFlags(flags.SecureScheme | flags.CorsEnabled | flags.FetchApiAllowed)
    QWebEngineUrlScheme.registerScheme(scheme)


class Assets(QWebEngineUrlSchemeHandler):
    def __init__(self, db, parent):
        super().__init__(parent)
        self.db = db

    def resource(self, url):
        path = url.path()
        if url.host() == 'app' and re.fullmatch(r'/(index\.html|[\w.-]+\.(js|css))', path):
            file = WEB / path[1:]
            if not file.is_symlink():
                return file.read_bytes(), MIME[file.suffix]
        if url.host() == 'art' and re.fullmatch(r'/[tp]/[1-9][0-9]{0,17}', path):
            kind, num = path[1:].split('/')
            row = self.db.get_track(int(num)) if kind == 't' else self.db.get_podcast(int(num))
            file = Path((row or {}).get('artwork_path' if kind == 't' else 'artwork_local') or '')
            if file.is_file() and file.stat().st_size <= 24 * 1024 * 1024:
                data = file.read_bytes()
                if data.startswith(b'\xff\xd8\xff'):
                    return data, b'image/jpeg'
                if data.startswith(b'\x89PNG\r\n\x1a\n'):
                    return data, b'image/png'
                if data.startswith(b'RIFF') and data[8:12] == b'WEBP':
                    return data, b'image/webp'
        raise FileNotFoundError(path)

    def requestStarted(self, job):
        try:
            data, mime = self.resource(job.requestUrl())
            buffer = QBuffer(job)
            buffer.setData(data)
            buffer.open(QIODevice.OpenModeFlag.ReadOnly)
            job.reply(mime, buffer)
        except OSError:
            job.fail(QWebEngineUrlRequestJob.Error.UrlNotFound)
        except Exception:
            job.fail(QWebEngineUrlRequestJob.Error.RequestFailed)


class LocalPage(QWebEnginePage):
    def acceptNavigationRequest(self, url, nav_type, is_main_frame):
        return is_main_frame and url.toString() == ENTRY


class Channel(QObject):
    event = pyqtSignal(str, str)

    def __init__(self, api, parent=None):
        super().__init__(parent)
        self.api = api

    @pyqtSlot(str, str, result=str)
    def call(self, method, raw):
        try:
            return self.api.dispatch_json(method, raw)
        except Exception as exc:
            return json.dumps({'ok': False, 'error': str(exc)})

    def send(self, name, data):
        self.event.emit(name, json.dumps(data, ensure_ascii=False))


class WebShell(QMainWindow):
    finished = pyqtSignal(str, object, str)
    ask_restore = pyqtSignal(object)

    def __init__(self, db):
        super().__init__()
        self.setWindowTitle('TuneSync')
        self.resize(1280, 820)
        self.setMinimumSize(760, 510)
        self.api = BackendAPI(db)
        self.bridge = Channel(self.api, self)
        self.devices = DeviceService(db)
        self.library = MediaLibraryManager(db)
        self.podcasts = PodcastEngine(db)
        self.player = AudioPlayerBackend(self)
        self.video = None
        self.playback = Playback(self.api, self.player, self.bridge.send, self.show_video)
        if self.player._qt_player is not None:
            self.player._qt_player.errorOccurred.connect(self.playback.error)
        else:
            self.api.handlers['player.play'] = self.no_audio
        self.busy = False
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.finished.connect(self.finish_job, Qt.ConnectionType.QueuedConnection)
        self.ask_restore.connect(self.confirm_restore, Qt.ConnectionType.BlockingQueuedConnection)
        self.api.handlers.update({
            'library.import': self.choose_files,
            'podcasts.subscribe': self.subscribe,
            'podcasts.refresh': lambda: self.job('refresh', self.refresh_feeds),
            'podcasts.download': self.download,
            'devices.refresh': lambda: self.job('scan', self.devices.scan),
            'devices.preview': lambda udid: self.job('preview', lambda: self.devices.preview(udid)),
            'devices.backup': self.backup,
            'devices.restore': self.restore,
        })
        self.profile = QWebEngineProfile(self)
        self.assets = Assets(db, self)
        self.profile.installUrlSchemeHandler(b'tunesync', self.assets)
        self.view = QWebEngineView(self)
        self.view.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.page = LocalPage(self.profile, self.view)
        self.channel = QWebChannel(self.page)
        self.channel.registerObject('backend', self.bridge)
        self.page.setWebChannel(self.channel)
        resource = QFile(':/qtwebchannel/qwebchannel.js')
        if not resource.open(QIODevice.OpenModeFlag.ReadOnly):
            raise RuntimeError('Qt WebChannel-Ressource fehlt.')
        script = QWebEngineScript()
        script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
        script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld.value)
        script.setRunsOnSubFrames(False)
        script.setSourceCode(bytes(resource.readAll()).decode('utf-8'))
        self.page.scripts().insert(script)
        self.view.setPage(self.page)
        self.setCentralWidget(self.view)
        self.view.setUrl(QUrl(ENTRY))

    @staticmethod
    def no_audio(**_):
        raise RuntimeError('Qt Multimedia ist nicht verfügbar.')

    def show_video(self, visible):
        if visible:
            if self.video is None:
                from PyQt6.QtMultimediaWidgets import QVideoWidget
                self.video = QVideoWidget()
                self.video.resize(960, 540)
                self.video.setWindowTitle('TuneSync – Video')
                self.player._qt_player.setVideoOutput(self.video)
            self.video.show()
        elif self.video:
            self.video.hide()

    def job(self, name, work):
        # Eine Geräteoperation zur Zeit. Der Worker berührt keine Qt-Widgets.
        if self.busy:
            raise RuntimeError('Bitte den laufenden Vorgang abwarten.')
        self.busy = True
        self.bridge.send('job.started', {'job': name})
        def run():
            try:
                result = work()
            except Exception as exc:
                self.finished.emit(name, None, str(exc) or type(exc).__name__)
            else:
                self.finished.emit(name, result, '')
        self.pool.start(run)
        return {'started': True}

    @pyqtSlot(str, object, str)
    def finish_job(self, name, result, error):
        self.busy = False
        self.bridge.send('job.finished', {'job': name, 'result': result, 'error': error})
        if name in ('import', 'subscribe', 'refresh', 'download'):
            self.bridge.send('library.changed', {})

    def choose_files(self, folder=False):
        if folder:
            path = QFileDialog.getExistingDirectory(self, 'Musikordner auswählen')
            if path:
                return self.job('import', lambda: self.library.scan_directory(path))
        else:
            extensions = ' '.join('*' + ext for ext in sorted(ALL_MEDIA_EXTENSIONS))
            paths, _ = QFileDialog.getOpenFileNames(self, 'Zur Mediathek hinzufügen', '', f'Medien ({extensions})')
            if paths:
                return self.job('import', lambda: sum(self.library.import_file(p) is not None for p in paths))
        return {'started': False}

    def subscribe(self, url):
        parsed = urlsplit(url.strip())
        if parsed.scheme not in ('http', 'https') or not parsed.hostname:
            raise ValueError('Bitte eine Feed-Adresse mit http oder https eingeben.')
        return self.job('subscribe', lambda: self.podcasts.subscribe(url.strip(), auto_download=False)['title'])

    def refresh_feeds(self):
        results = self.podcasts.refresh_all_podcasts()
        errors = [r['title'] for r in results if r.get('error')]
        if errors:
            raise RuntimeError('Aktualisierung fehlgeschlagen: ' + ', '.join(errors))
        return sum(r['new_episodes'] for r in results)

    def download(self, id):
        num = parse_ui_id(id, ('e',))[1]
        def fetch():
            self.podcasts.download_episode(num)
        return self.job('download', fetch)

    def backup(self, udid):
        parent = QFileDialog.getExistingDirectory(self, 'Ziel für ein neues Backup')
        if parent:
            return self.job('backup', lambda: self.devices.backup(udid, parent))

    def restore(self, udid):
        source = QFileDialog.getExistingDirectory(self, 'Backup-Ordner mit dem Geräte-Unterordner auswählen')
        if not source:
            return
        buttons = QMessageBox.StandardButton
        choice = QMessageBox.question(self, 'Daten sichern', 'Zuerst eine neue Sicherheitskopie erstellen?',
                                      buttons.Yes | buttons.No | buttons.Cancel, buttons.Yes)
        if choice not in (buttons.Yes, buttons.No):
            return
        parent = None
        if choice == buttons.Yes:
            parent = QFileDialog.getExistingDirectory(self, 'Ziel für die Sicherheitskopie')
            if not parent:
                return
        def confirm(device, path, date):
            request = dict(device=device, path=path, date=date, approved=False)
            self.ask_restore.emit(request)
            return request['approved']
        return self.job('restore', lambda: self.devices.restore(udid, source, confirm, parent))

    @pyqtSlot(object)
    def confirm_restore(self, request):
        d = request['device']
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle('Backup wiederherstellen?')
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(f"Auf {d.name} ({d.model_name}, …{d.udid[-6:]}) werden Daten und Einstellungen überschrieben.\n"
                    f"Quelle: {request['path']}\nStand: {request['date'] or 'unbekannt'}\n"
                    'Aktuelle Daten können unwiderruflich verloren gehen.')
        cancel = box.addButton('Abbrechen', QMessageBox.ButtonRole.RejectRole)
        approve = box.addButton('Daten überschreiben und wiederherstellen', QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(cancel)
        box.setEscapeButton(cancel)
        box.exec()
        request['approved'] = box.clickedButton() is approve

    def closeEvent(self, event):
        if self.busy:
            event.ignore()
            QMessageBox.information(self, 'TuneSync', 'Bitte den laufenden Vorgang vor dem Beenden abschließen.')
            return
        self.playback.stop()
        if self.video:
            self.video.close()
        event.accept()


def main():
    parser = argparse.ArgumentParser(description='TuneSync mit lokaler React-Oberfläche')
    parser.add_argument('--db')
    args = parser.parse_args()
    if not (WEB / 'index.html').is_file():
        parser.error('Oberfläche fehlt. Im Verzeichnis web: pnpm install && pnpm build')
    register_scheme()
    app = QApplication(sys.argv)
    app.setApplicationName('TuneSync')
    app.setDesktopFileName(__app_id__)
    window = WebShell(MediaDatabase(args.db))
    window.show()
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
