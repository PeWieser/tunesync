"""Wiedergabesteuerung für den lokalen QWebChannel."""

import math
import time

from .api import parse_ui_id


class Playback:
    def __init__(self, api, player, emit, show_video):
        self.api = api
        self.player = player
        self.emit = emit
        self.show_video = show_video
        self.current = ''
        self.last_saved = 0
        self.last_event = 0
        self.duration = 0
        self.counted = False
        player.position_changed.connect(self.position)
        player.duration_changed.connect(self.set_duration)
        player.state_changed.connect(self.state)
        player.track_finished.connect(self.ended)
        api.handlers.update({
            'player.play': self.play,
            'player.pause': self.pause,
            'player.resume': self.resume,
            'player.seek': self.seek,
            'player.stop': self.stop,
            'player.volume': self.volume,
            'player.rate': lambda value: player.set_playback_rate(float(value)),
        })

    def event(self, name, **values):
        if self.current:
            self.emit('player.' + name, dict(id=self.current, **values))

    def play(self, id, start=0):
        source, duration = self.api.media_source(id)
        start = float(start)
        if not math.isfinite(start) or start < 0:
            raise ValueError('Ungültiger Startpunkt.')
        if duration and start >= duration:
            start = 0
        self.stop()
        self.current, self.duration = id, duration
        self.last_event = 0
        self.last_saved = time.monotonic()
        self.counted = False
        kind, num = parse_ui_id(id)
        self.show_video(kind == 't' and self.api.db.get_track(num)['media_kind'] == 'video')
        self.player.play_source(source, duration, start)
        return {'duration': duration}

    def state(self, state):
        self.event('state', state=state)

    def set_duration(self, seconds):
        if seconds > 0:
            self.duration = seconds
            self.event('duration', duration=seconds)

    def save(self):
        if self.current and self.counted:
            seconds = self.player.current_position
            if self.duration and seconds >= self.duration:
                seconds = 0
            self.api.set_position(self.current, seconds)
            self.last_saved = time.monotonic()

    def position(self, seconds):
        if not self.current:
            return
        now = time.monotonic()
        if seconds > 0 and not self.counted and self.player.state == 'playing':
            self.api.db.record_play(*parse_ui_id(self.current))
            self.counted = True
        if now - self.last_event >= 0.2:
            self.last_event = now
            self.event('position', time=seconds)
        if now - self.last_saved >= 10:
            self.save()

    def pause(self):
        if self.current and self.player.state == 'playing':
            self.player.toggle_play_pause()
            self.save()

    def resume(self):
        if self.current and self.player.state == 'paused':
            self.player.toggle_play_pause()

    def volume(self, value, muted=False):
        self.player.set_volume(0 if muted else round(max(0, min(1, float(value))) * 100))

    def seek(self, time):
        if self.current:
            self.last_event = 0
            self.player.seek(float(time))

    def ended(self):
        if self.current:
            self.api.mark_played([self.current], True)
            self.event('ended')
            self.current = ''
            self.show_video(False)

    def error(self, _code, message):
        self.event('error', message=message or 'Wiedergabe fehlgeschlagen.')
        self.current = ''
        self.player.stop()
        self.show_video(False)

    def stop(self):
        self.save()
        self.event('state', state='stopped')
        self.current = ''
        self.player.stop()
        self.show_video(False)
