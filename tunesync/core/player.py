"""Robuster Audio-Player für Linux (v1.2.0):
- Nutzt primär PyQt6.QtMultimedia (QMediaPlayer + QAudioOutput) auf Ubuntu/Debian-Desktops
- Fällt automatisch auf `mpv` / `ffplay` inklusive Live-Audio-Filter (10-Band-Equalizer & Tempo) zurück
- Unterstützt Podcast-Wiedergabetempo (0,75x – 2,0x), Skip-Sprünge (-15s / +30s),
  10-Band-Equalizer-Presets & Crossfade (Überblenden).
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QObject, QTimer, QUrl, pyqtSignal

EQ_FREQUENCIES_HZ: list[int] = [32, 64, 125, 250, 500, 1000, 2000, 4000, 8000, 16000]
EQ_BAND_LABELS: list[str] = ["32", "64", "125", "250", "500", "1K", "2K", "4K", "8K", "16K"]

ITUNES_EQ_PRESETS: dict[str, list[float]] = {
    "Flat (Neutral)": [0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
    "Acoustic": [5, 5, 4, 1, 2, 2, 3, 4, 3, 2],
    "Bass Booster": [6, 5, 4, 3, 1, 0, 0, 0, 0, 0],
    "Classical": [4.5, 3.5, 3, 2.5, -1.5, -1.5, 0, 2, 3.5, 4],
    "Electronic": [4.5, 4, 1.5, 0, -2, 2, 1, 1.5, 4, 5],
    "Hip-Hop": [5, 4.5, 1.5, 3, -1, -1, 1.5, -0.5, 2, 3],
    "Jazz": [4, 3, 1.5, 2, -1.5, -1.5, 0, 1.5, 3, 4],
    "Loudness": [6, 4, 0, 0, -2, 0, -1, -5, 5, 1],
    "Pop": [-1.5, -1, 0, 2, 4, 4, 2, 0, -1, -1.5],
    "Rock": [5, 4, 3, 1.5, -0.5, -1, 0.5, 2.5, 3.5, 4.5],
    "Spoken Word / Podcast": [-3, -1, 0, 1.5, 4, 5, 4.5, 2, 0, -2],
    "Vocal Booster": [-1.5, -3, -3, 1.5, 4, 4, 3.5, 1.5, 0, -1.5],
}

PLAYBACK_RATES: list[float] = [0.75, 1.0, 1.25, 1.5, 1.75, 2.0]


class AudioPlayerBackend(QObject):
    position_changed = pyqtSignal(float)   # Sekunden
    duration_changed = pyqtSignal(float)   # Sekunden
    state_changed = pyqtSignal(str)        # "playing", "paused", "stopped"
    rate_changed = pyqtSignal(float)       # Wiedergabetempo (0.75 .. 2.0)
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
        self._playback_rate: float = 1.0
        self._eq_preset: str = "Flat (Neutral)"
        self._eq_gains_db: list[float] = [0.0] * 10
        self._crossfade_sec: int = 0
        self._crossfade_triggered: bool = False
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
        self._apply_crossfade_envelope()
        self.position_changed.emit(self._position_sec)

    def _on_qt_dur(self, ms: int) -> None:
        self._duration_sec = ms / 1000.0
        self.duration_changed.emit(self._duration_sec)

    def _on_qt_status(self, status: object) -> None:
        if getattr(status, "value", -1) == 6 or str(status).endswith("EndOfMedia"):
            self._state = "stopped"
            self.state_changed.emit("stopped")
            self.track_finished.emit()

    def _apply_crossfade_envelope(self) -> None:
        """Sanftes Ein-/Ausblenden am Trackanfang/-ende, wenn Crossfade > 0 s aktiviert ist."""
        if self._crossfade_sec <= 0 or self._duration_sec <= self._crossfade_sec * 2:
            return
        cf = float(self._crossfade_sec)
        factor = 1.0
        if self._position_sec < cf:
            factor = max(0.15, self._position_sec / cf)
        elif (self._duration_sec - self._position_sec) <= cf:
            rem = max(0.0, self._duration_sec - self._position_sec)
            factor = max(0.10, rem / cf)
            if rem <= 0.4 and not self._crossfade_triggered:
                self._crossfade_triggered = True
                self.track_finished.emit()
        if self._qt_audio is not None:
            self._qt_audio.setVolume((self._volume / 100.0) * factor)

    def build_ffmpeg_audio_filter(self) -> str:
        """Erzeugt den FFmpeg/mpv Audio-Filtergraphen für 10-Band-Equalizer & Tempo (atempo)."""
        parts: list[str] = []
        for freq, gain in zip(EQ_FREQUENCIES_HZ, self._eq_gains_db):
            if abs(gain) >= 0.1:
                parts.append(f"equalizer=f={freq}:width_type=o:w=1.0:g={gain:.1f}")
        if abs(self._playback_rate - 1.0) >= 0.01:
            parts.append(f"atempo={self._playback_rate:.2f}")
        return ",".join(parts)

    def play_source(self, path_or_url: str, known_duration_sec: float = 0.0, start_pos_sec: float = 0.0) -> None:
        self.stop()
        self._current_source = path_or_url
        self._duration_sec = max(0.0, known_duration_sec)
        self._position_sec = max(0.0, start_pos_sec)
        self._crossfade_triggered = False
        if self._duration_sec > 0:
            self.duration_changed.emit(self._duration_sec)

        has_active_eq = any(abs(g) >= 0.1 for g in self._eq_gains_db)
        mpv = shutil.which("mpv")
        ffplay = shutil.which("ffplay")

        # Falls EQ aktiv ist und mpv/ffplay vorhanden, bevorzugen wir den Filter-fähigen Backend-Pfad
        if self._qt_player is not None and not (has_active_eq and (mpv or ffplay)):
            url = QUrl.fromLocalFile(path_or_url) if Path(path_or_url).exists() else QUrl(path_or_url)
            self._qt_player.setSource(url)
            self._qt_player.setPlaybackRate(self._playback_rate)
            if self._qt_audio is not None:
                self._qt_audio.setVolume(self._volume / 100.0)
            if start_pos_sec > 0:
                self._qt_player.setPosition(int(start_pos_sec * 1000))
            self._qt_player.play()
            self._state = "playing"
            self.state_changed.emit("playing")
            return

        af_chain = self.build_ffmpeg_audio_filter()
        if mpv:
            cmd = [
                mpv,
                "--no-video",
                f"--volume={self._volume}",
                f"--speed={self._playback_rate:.2f}",
                f"--start={int(start_pos_sec)}",
            ]
            eq_only = ",".join(
                f"equalizer=f={freq}:width_type=o:w=1.0:g={gain:.1f}"
                for freq, gain in zip(EQ_FREQUENCIES_HZ, self._eq_gains_db)
                if abs(gain) >= 0.1
            )
            if eq_only:
                cmd.append(f"--af=lavfi=[{eq_only}]")
            cmd.append(path_or_url)
            self._proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif ffplay:
            cmd = [
                ffplay,
                "-nodisp",
                "-autoexit",
                "-loglevel",
                "quiet",
                "-volume",
                str(self._volume),
                "-ss",
                str(int(start_pos_sec)),
            ]
            if af_chain:
                cmd += ["-af", af_chain]
            cmd.append(path_or_url)
            self._proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        self._state = "playing"
        self.state_changed.emit("playing")
        self._fallback_timer.start()

    def toggle_play_pause(self) -> None:
        if self._qt_player is not None and self._proc is None:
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
        if self._duration_sec > 0:
            seconds = min(self._duration_sec, max(0.0, seconds))
        else:
            seconds = max(0.0, seconds)
        self._position_sec = seconds
        if self._qt_player is not None and self._proc is None:
            self._qt_player.setPosition(int(seconds * 1000))
        elif self._state == "playing" and self._current_source:
            self.play_source(self._current_source, self._duration_sec, seconds)
        self.position_changed.emit(self._position_sec)

    def skip_relative(self, delta_seconds: float) -> None:
        """Springt relativ um delta_seconds (z. B. -15s zurück oder +30s vor für Podcasts/Hörbücher)."""
        self.seek(self._position_sec + delta_seconds)

    def set_playback_rate(self, rate: float) -> None:
        rate = max(0.5, min(3.0, float(rate)))
        self._playback_rate = rate
        if self._qt_player is not None and self._proc is None:
            self._qt_player.setPlaybackRate(rate)
        elif self._state == "playing" and self._current_source:
            self.play_source(self._current_source, self._duration_sec, self._position_sec)
        self.rate_changed.emit(rate)

    def cycle_playback_rate(self) -> float:
        try:
            idx = PLAYBACK_RATES.index(round(self._playback_rate, 2))
            nxt = PLAYBACK_RATES[(idx + 1) % len(PLAYBACK_RATES)]
        except ValueError:
            nxt = 1.0
        self.set_playback_rate(nxt)
        return nxt

    def set_equalizer(self, preset_name: str, gains_db: list[float], crossfade_sec: int = 0) -> None:
        self._eq_preset = preset_name
        padded = (list(gains_db) + [0.0] * 10)[:10]
        self._eq_gains_db = [max(-12.0, min(12.0, float(x))) for x in padded]
        self._crossfade_sec = max(0, min(12, int(crossfade_sec)))
        if self._state == "playing" and self._current_source:
            self.play_source(self._current_source, self._duration_sec, self._position_sec)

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
            self._position_sec += 0.5 * self._playback_rate
            self._apply_crossfade_envelope()
            self.position_changed.emit(self._position_sec)
            if self._duration_sec > 0 and self._position_sec >= self._duration_sec:
                self.stop()
                self.track_finished.emit()

    @property
    def current_position(self) -> float:
        return self._position_sec

    @property
    def playback_rate(self) -> float:
        return self._playback_rate

    @property
    def eq_preset(self) -> str:
        return self._eq_preset

    @property
    def eq_gains_db(self) -> list[float]:
        return list(self._eq_gains_db)

    @property
    def crossfade_sec(self) -> int:
        return self._crossfade_sec

    @property
    def state(self) -> str:
        return self._state
