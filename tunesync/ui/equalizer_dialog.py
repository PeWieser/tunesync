"""Klassischer iTunes 10-Band-Equalizer & Crossfade-Überblendung (Strg+Alt+E)."""

from __future__ import annotations

import json
from typing import Optional

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ..core.database import Database
from ..core.i18n import tr
from ..core.player import EQ_BAND_LABELS, ITUNES_EQ_PRESETS, AudioPlayerBackend
from .icons import make_glyph_icon


class EqualizerDialog(QDialog):
    """10-Band-Equalizer (-12 dB bis +12 dB) mit Original-iTunes-Presets & Crossfade-Regler."""

    def __init__(
        self,
        db: Database,
        player: AudioPlayerBackend,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.player = player
        self.setWindowTitle(tr("eq.title"))
        self.resize(600, 325)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        top_row = QHBoxLayout()
        self.preset_combo = QComboBox(self)
        for name in ITUNES_EQ_PRESETS:
            self.preset_combo.addItem(name, name)
        self.preset_combo.addItem(tr("eq.custom"), "Custom")
        self.preset_combo.currentIndexChanged.connect(self._on_preset_selected)
        top_row.addWidget(self.preset_combo, 1)

        reset_btn = QPushButton(self)
        reset_btn.setObjectName("IconBtn")
        reset_btn.setIcon(make_glyph_icon("restore", "#3a3a3c", 15))
        reset_btn.setToolTip(tr("eq.reset"))
        reset_btn.clicked.connect(self._reset_flat)
        top_row.addWidget(reset_btn)
        root.addLayout(top_row)

        # 10 vertikale Fader in einer abgerundeten Karte
        card = QFrame(self)
        card.setObjectName("Card")
        sliders_row = QHBoxLayout(card)
        sliders_row.setContentsMargins(14, 12, 14, 12)
        sliders_row.setSpacing(10)

        # dB-Skala links
        scale_col = QVBoxLayout()
        for txt in ("+12 dB", "  0 dB", "-12 dB"):
            lbl = QLabel(txt, card)
            lbl.setStyleSheet("color: #6e6e73; font-size: 11px;")
            scale_col.addWidget(lbl)
        sliders_row.addLayout(scale_col)

        self._sliders: list[QSlider] = []
        self._val_labels: list[QLabel] = []
        self._updating_programmatically = False

        for freq_lbl in EQ_BAND_LABELS:
            col = QVBoxLayout()
            col.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            v_lbl = QLabel("0.0", card)
            v_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            v_lbl.setStyleSheet("font-size: 10px; color: #515154;")
            sl = QSlider(Qt.Orientation.Vertical, card)
            sl.setRange(-120, 120)  # Zehntel dB
            sl.setValue(0)
            sl.setMinimumHeight(130)
            sl.valueChanged.connect(self._on_slider_moved)
            f_lbl = QLabel(freq_lbl, card)
            f_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            f_lbl.setStyleSheet("font-size: 11px; font-weight: 600;")

            col.addWidget(v_lbl)
            col.addWidget(sl, 1, Qt.AlignmentFlag.AlignHCenter)
            col.addWidget(f_lbl)
            sliders_row.addLayout(col, 1)
            self._sliders.append(sl)
            self._val_labels.append(v_lbl)

        root.addWidget(card, 1)

        # Crossfade-Zeile
        cf_row = QHBoxLayout()
        cf_icon = QLabel(self)
        cf_icon.setPixmap(make_glyph_icon("sync", "#6e6e73", 15).pixmap(15, 15))
        cf_icon.setToolTip("Titel-Überblendung (Crossfade)")
        cf_row.addWidget(cf_icon)
        self.cf_slider = QSlider(Qt.Orientation.Horizontal, self)
        self.cf_slider.setRange(0, 12)
        self.cf_slider.setToolTip("Titel-Überblendung in Sekunden")
        self.cf_lbl = QLabel("0 s", self)
        self.cf_lbl.setFixedWidth(44)
        self.cf_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.cf_slider.valueChanged.connect(
            lambda v: self.cf_lbl.setText(f"{v} s")
        )
        cf_row.addWidget(self.cf_slider, 1)
        cf_row.addWidget(self.cf_lbl)
        root.addLayout(cf_row)

        btns = QHBoxLayout()
        btns.addStretch()
        close_btn = QPushButton(self)
        close_btn.setObjectName("IconBtn")
        close_btn.setIcon(make_glyph_icon("close", "#3a3a3c", 15))
        close_btn.setToolTip("Abbrechen")
        close_btn.clicked.connect(self.reject)
        apply_btn = QPushButton(self)
        apply_btn.setObjectName("IconPrimaryBtn")
        apply_btn.setIcon(make_glyph_icon("check", "#ffffff", 15))
        apply_btn.setToolTip("Übernehmen")
        apply_btn.clicked.connect(self._apply_and_close)
        btns.addWidget(close_btn)
        btns.addWidget(apply_btn)
        root.addLayout(btns)

        self._load_current_settings()

    def _load_current_settings(self) -> None:
        preset = self.db.get_setting("eq_preset", self.player.eq_preset) or "Flat (Neutral)"
        try:
            gains = json.loads(self.db.get_setting("eq_bands_json", "[]") or "[]")
            if len(gains) != 10:
                gains = self.player.eq_gains_db
        except Exception:
            gains = self.player.eq_gains_db
        cf = int(self.db.get_setting("crossfade_sec", str(self.player.crossfade_sec)) or 0)

        self._updating_programmatically = True
        idx = self.preset_combo.findData(preset)
        if idx >= 0:
            self.preset_combo.setCurrentIndex(idx)
        for sl, vl, g in zip(self._sliders, self._val_labels, gains):
            sl.setValue(int(round(float(g) * 10)))
            vl.setText(f"{float(g):+.1f}")
        self.cf_slider.setValue(cf)
        self._updating_programmatically = False

    def _on_preset_selected(self) -> None:
        if self._updating_programmatically:
            return
        key = str(self.preset_combo.currentData())
        if key in ITUNES_EQ_PRESETS:
            self._updating_programmatically = True
            for sl, vl, g in zip(self._sliders, self._val_labels, ITUNES_EQ_PRESETS[key]):
                sl.setValue(int(round(g * 10)))
                vl.setText(f"{g:+.1f}")
            self._updating_programmatically = False

    def _on_slider_moved(self) -> None:
        for sl, vl in zip(self._sliders, self._val_labels):
            vl.setText(f"{sl.value() / 10.0:+.1f}")
        if not self._updating_programmatically:
            idx_c = self.preset_combo.findData("Custom")
            if idx_c >= 0:
                self._updating_programmatically = True
                self.preset_combo.setCurrentIndex(idx_c)
                self._updating_programmatically = False

    def _reset_flat(self) -> None:
        idx = self.preset_combo.findData("Flat (Neutral)")
        if idx >= 0:
            self.preset_combo.setCurrentIndex(idx)

    def current_gains(self) -> list[float]:
        return [round(sl.value() / 10.0, 1) for sl in self._sliders]

    def _apply_and_close(self) -> None:
        preset = str(self.preset_combo.currentData())
        gains = self.current_gains()
        cf = int(self.cf_slider.value())
        self.db.set_setting("eq_preset", preset)
        self.db.set_setting("eq_bands_json", json.dumps(gains))
        self.db.set_setting("crossfade_sec", str(cf))
        self.player.set_equalizer(preset, gains, crossfade_sec=cf)
        self.accept()
