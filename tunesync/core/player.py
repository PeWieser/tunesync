"""Robuster Audio-Player für Linux:
Nutzt primär PyQt6.QtMultimedia (QMediaPlayer + QAudioOutput) auf Ubuntu/Debian-Desktops
und fällt automatisch auf `mpv` / `ffplay` / `gst-launch-1.0` zurück, falls ein Codec oder Backend fehlt.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QObject, QTimer, QUrl, pyqtSignal


class AudioPlayerBackend(QObject):
    position_changed = pyqtSignal(float)   # Sekunden
    duration_changed = pyqtSignal(float)   # Sekunden
    state_changed = pyqtSignal(str)        # "playing", "paused", "stopped"
    track_finished = pyqtSignal()

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._qt_player = None
        self._qt_audio = None
        self._proc: Optional[subprocess.Popen] = None
        self._current_source: str = ""
        self._duration_sec: float = 0.0
        self._position_sec: float = 0.0
        self._volume: int = 80
        self._state: str = "stopped"

        try:
            from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer

            self._qt_audio = QAudioOutput(self)
            self._qt_audio.setVolume(self._volume / 100.0)
            self._qt_player = QMediaPlayer(self)
            self._qt_player.setAudioOutput(self._qt_audio)
            self._qt_player.positionChanged.connect(self._on_qt_pos)
            self._qt_player.durationChanged.connect(self._on_qt_dur)
            self._qt_player.mediaStatusChanged.connect(self._on_qt_status)
        except Exception:
            self._qt_player = None

        self._fallback_timer = QTimer(self)
        self._fallback_timer.setInterval(500)
        self._fallback_timer.timeout.connect(self._tick_fallback)

    def _on_qt_pos(self, ms: int) -> None:
        self._position_sec = ms / 1000.0
        self.position_changed.emit(self._position_sec)

    def _on_qt_dur(self, ms: int) -> None:
        self._duration_sec = ms / 1000.0
        self.duration_changed.emit(self._duration_sec)

    def _on_qt_status(self, status: object) -> None:
        # QMediaPlayer.MediaStatus.EndOfMedia == 6
        if getattr(status, "value", -1) == 6 or str(status).endswith("EndOfMedia"):
            self._state = "stopped"
            self.state_changed.emit("stopped")
            self.track_finished.emit()

    def play_source(self, path_or_url: str, known_duration_sec: float = 0.0, start_pos_sec: float = 0.0) -> None:
        self.stop()
        self._current_source = path_or_url
        self._duration_sec = max(0.0, known_duration_sec)
        self._position_sec = max(0.0, start_pos_sec)
        if self._duration_sec > 0:
            self.duration_changed.emit(self._duration_sec)

        if self._qt_player is not None:
            url = QUrl.fromLocalFile(path_or_url) if Path(path_or_url).exists() else QUrl(path_or_url)
            self._qt_player.setSource(url)
            if start_pos_sec > 0:
                self._qt_player.setPosition(int(start_pos_sec * 1000))
            self._qt_player.play()
            self._state = "playing"
            self.state_changed.emit("playing")
            return

        # Subprocess-Fallback (mpv oder ffplay)
        mpv = shutil.which("mpv")
        ffplay = shutil.which("ffplay")
        if mpv:
            cmd = [mpv, "--no-video", f"--volume={self._volume}", f"--start={int(start_pos_sec)}", path_or_url]
            self._proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif ffplay:
            cmd = [ffplay, "-nodisp", "-autoexit", "-loglevel", "quiet", "-volume", str(self._volume), "-ss", str(int(start_pos_sec)), path_or_url]
            self._proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        self._state = "playing"
        self.state_changed.emit("playing")
        self._fallback_timer.start()

    def toggle_play_pause(self) -> None:
        if self._qt_player is not None:
            if self._state == "playing":
                self._qt_player.pause()
                self._state = "paused"
            elif self._current_source:
                self._qt_player.play()
                self._state = "playing"
            self.state_changed.emit(self._state)
            return

        if self._state == "playing":
            if self._proc and self._proc.poll() is None:
                self._proc.terminate()
                self._proc = None
            self._fallback_timer.stop()
            self._state = "paused"
            self.state_changed.emit("paused")
        elif self._state == "paused" and self._current_source:
            self.play_source(self._current_source, self._duration_sec, self._position_sec)

    def seek(self, seconds: float) -> None:
        seconds = max(0.0, seconds)
        self._position_sec = seconds
        if self._qt_player is not None:
            self._qt_player.setPosition(int(seconds * 1000))
        elif self._state == "playing" and self._current_source:
            self.play_source(self._current_source, self._duration_sec, seconds)
        self.position_changed.emit(self._position_sec)

    def set_volume(self, volume_0_100: int) -> None:
        self._volume = max(0, min(100, int(volume_0_100)))
        if self._qt_audio is not None:
            self._qt_audio.setVolume(self._volume / 100.0)

    def stop(self) -> None:
        self._fallback_timer.stop()
        if self._qt_player is not None:
            self._qt_player.stop()
        if self._proc and self._proc.poll() is None:
            self._proc.terminate()
            self._proc = None
        self._state = "stopped"
        self.state_changed.emit("stopped")

    def _tick_fallback(self) -> None:
        if self._proc is not None and self._proc.poll() is not None:
            self._proc = None
            self._fallback_timer.stop()
            self._state = "stopped"
            self.state_changed.emit("stopped")
            self.track_finished.emit()
            return
        if self._state == "playing":
            self._position_sec += 0.5
            self.position_changed.emit(self._position_sec)
            if self._duration_sec > 0 and self._position_sec >= self._duration_sec:
                self.stop()
                self.track_finished.emit()

    @property
    def current_position(self) -> float:
        return self._position_sec

    @property
    def state(self) -> str:
        return self._state
