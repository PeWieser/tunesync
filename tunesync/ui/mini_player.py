"""Schwebender iTunes-MiniPlayer (Always-on-Top):
Zeigt das aktuelle Album-/Podcast-Cover, Titel & Interpret/Show, Play/Pause, Vor/Zurück,
Fortschritts-Scrubber, Lautstärke und einen Button zurück zum großen Hauptfenster."""

from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ..core.player import AudioPlayerBackend
from .artwork import make_cover_pixmap
from .icons import make_glyph_icon


def _fmt_sec(seconds: float) -> str:
    sec = max(0, int(round(seconds or 0)))
    m, s = divmod(sec, 60)
    h, m = divmod(m, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


class MiniPlayerWindow(QWidget):
    """Kompakter, schwebender iTunes-MiniPlayer."""

    restore_main_requested = pyqtSignal()
    prev_requested = pyqtSignal()
    next_requested = pyqtSignal()

    def __init__(self, player: AudioPlayerBackend, parent: Optional[QWidget] = None) -> None:
        super().__init__(
            parent,
            Qt.WindowType.Window
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.CustomizeWindowHint
            | Qt.WindowType.WindowTitleHint
            | Qt.WindowType.WindowCloseButtonHint,
        )
        self.player = player
        self._duration = 0.0

        self.setWindowTitle("TuneSync MiniPlayer")
        self.setFixedSize(410, 142)
        self.setStyleSheet(
            """
            QWidget#MiniRoot {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                                            stop:0 #2c2c34, stop:1 #1c1c22);
                color: #f5f5f7;
            }
            QLabel#MiniTitle {
                color: #ffffff;
                font-size: 14px;
                font-weight: 700;
            }
            QLabel#MiniSub {
                color: #aeaeb4;
                font-size: 12px;
            }
            QLabel#MiniTime {
                color: #98989f;
                font-size: 10px;
            }
            QPushButton#MiniCtrl {
                background-color: rgba(255, 255, 255, 0.10);
                border: 1px solid rgba(255, 255, 255, 0.14);
                border-radius: 15px;
                color: #ffffff;
                font-size: 13px;
                font-weight: bold;
                min-width: 30px;
                min-height: 30px;
                padding: 0px;
            }
            QPushButton#MiniCtrl:hover {
                background-color: rgba(255, 255, 255, 0.22);
            }
            QPushButton#MiniPlay {
                background-color: #007aff;
                border: none;
                border-radius: 17px;
                color: #ffffff;
                font-size: 15px;
                font-weight: bold;
                min-width: 34px;
                min-height: 34px;
                padding: 0px;
            }
            QPushButton#MiniPlay:hover {
                background-color: #1a88ff;
            }
            QPushButton#ExpandBtn {
                background-color: rgba(255, 255, 255, 0.12);
                border: 1px solid rgba(255, 255, 255, 0.20);
                border-radius: 6px;
                color: #ffffff;
                font-size: 11px;
                padding: 3px 8px;
            }
            QPushButton#ExpandBtn:hover {
                background-color: rgba(255, 255, 255, 0.24);
            }
            """
        )

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame(self)
        card.setObjectName("MiniRoot")
        outer.addWidget(card)

        row = QHBoxLayout(card)
        row.setContentsMargins(12, 12, 12, 12)
        row.setSpacing(12)

        self.cover_lbl = QLabel()
        self.cover_lbl.setFixedSize(112, 112)
        self.cover_lbl.setPixmap(make_cover_pixmap("TuneSync", "MiniPlayer", "", size=112, radius=10))
        row.addWidget(self.cover_lbl)

        right = QVBoxLayout()
        right.setSpacing(4)

        top_hdr = QHBoxLayout()
        self.title_lbl = QLabel("—")
        self.title_lbl.setObjectName("MiniTitle")
        self.expand_btn = QPushButton()
        self.expand_btn.setIcon(make_glyph_icon("expand", "#ffffff", 14))
        self.expand_btn.setToolTip("Vollansicht")
        self.expand_btn.setObjectName("ExpandBtn")
        self.expand_btn.clicked.connect(self._restore_main)
        top_hdr.addWidget(self.title_lbl, 1)
        top_hdr.addWidget(self.expand_btn)
        right.addLayout(top_hdr)

        self.sub_lbl = QLabel("")
        self.sub_lbl.setObjectName("MiniSub")
        right.addWidget(self.sub_lbl)

        scrub = QHBoxLayout()
        self.cur_lbl = QLabel("0:00")
        self.cur_lbl.setObjectName("MiniTime")
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 1000)
        self.slider.sliderMoved.connect(self._on_seek)
        self.tot_lbl = QLabel("0:00")
        self.tot_lbl.setObjectName("MiniTime")
        scrub.addWidget(self.cur_lbl)
        scrub.addWidget(self.slider, 1)
        scrub.addWidget(self.tot_lbl)
        right.addLayout(scrub)

        ctrls = QHBoxLayout()
        btn_prev = QPushButton()
        btn_prev.setIcon(make_glyph_icon("prev", "#ffffff", 14))
        btn_prev.setObjectName("MiniCtrl")
        btn_prev.clicked.connect(self.prev_requested.emit)

        self.btn_play = QPushButton()
        self.btn_play.setIcon(make_glyph_icon("play", "#ffffff", 16))
        self.btn_play.setObjectName("MiniPlay")
        self.btn_play.clicked.connect(self.player.toggle_play_pause)

        btn_next = QPushButton()
        btn_next.setIcon(make_glyph_icon("next", "#ffffff", 14))
        btn_next.setObjectName("MiniCtrl")
        btn_next.clicked.connect(self.next_requested.emit)

        vol_ico = QLabel()
        vol_ico.setPixmap(make_glyph_icon("volume", "#aeaeb4", 15).pixmap(15, 15))
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(80)
        self.vol_slider.setFixedWidth(74)
        self.vol_slider.valueChanged.connect(self.player.set_volume)

        ctrls.addWidget(btn_prev)
        ctrls.addWidget(self.btn_play)
        ctrls.addWidget(btn_next)
        ctrls.addStretch()
        ctrls.addWidget(vol_ico)
        ctrls.addWidget(self.vol_slider)
        right.addLayout(ctrls)

        row.addLayout(right, 1)

        # Player-Signale koppeln
        self.player.state_changed.connect(
            lambda st: self.btn_play.setIcon(
                make_glyph_icon("pause" if st == "playing" else "play", "#ffffff", 16)
            )
        )
        self.player.duration_changed.connect(self._on_dur)
        self.player.position_changed.connect(self._on_pos)

    def update_now_playing(self, title: str, subtitle: str, artwork_path: str = "") -> None:
        self.title_lbl.setText(title[:34] + ("…" if len(title) > 34 else ""))
        self.sub_lbl.setText(subtitle[:42] + ("…" if len(subtitle) > 42 else ""))
        self.cover_lbl.setPixmap(make_cover_pixmap(title, subtitle, artwork_path, size=112, radius=10))

    def _on_dur(self, dur: float) -> None:
        self._duration = max(0.0, dur)
        self.tot_lbl.setText(_fmt_sec(self._duration))

    def _on_pos(self, pos: float) -> None:
        self.cur_lbl.setText(_fmt_sec(pos))
        if self._duration > 0 and not self.slider.isSliderDown():
            self.slider.setValue(int(min(1000, round((pos / self._duration) * 1000))))

    def _on_seek(self, val: int) -> None:
        if self._duration > 0:
            self.player.seek((val / 1000.0) * self._duration)

    def _restore_main(self) -> None:
        self.hide()
        self.restore_main_requested.emit()

    def closeEvent(self, event) -> None:
        self.restore_main_requested.emit()
        super().closeEvent(event)
