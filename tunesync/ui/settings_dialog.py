"""Einstellungs-Dialog (Strg+,):
Sprachumschaltung (Deutsch / Englisch) und Verwaltung der Metadaten-API-Schlüssel
(TMDB für Filme/Serien, TheAudioDB, AcoustID, Google Books)."""

from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QSize, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..core.database import Database
from ..core.i18n import get_language, set_language, tr
from .icons import make_glyph_icon


class SettingsDialog(QDialog):
    """Zentraler Einstellungs-Dialog für Sprache (DE/EN) und API-Keys."""

    language_changed = pyqtSignal(str)

    def __init__(self, db: Database, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.db = db
        self.setWindowTitle(tr("settings.title"))
        self.resize(540, 420)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        # 1. Sprache / Language
        lang_card = QFrame(self)
        lang_card.setObjectName("Card")
        lang_lay = QHBoxLayout(lang_card)
        lang_lay.setContentsMargins(14, 10, 14, 10)
        lang_ico = QLabel(lang_card)
        lang_ico.setPixmap(make_glyph_icon("globe", "#3a3a3c", 17).pixmap(17, 17))
        lang_lbl = QLabel(tr("settings.language"), lang_card)
        lang_lbl.setStyleSheet("font-weight: 600;")
        self.lang_combo = QComboBox(lang_card)
        self.lang_combo.addItem("Deutsch", "de")
        self.lang_combo.addItem("English", "en")
        cur_lang = self.db.get_setting("ui_language", get_language()) or "de"
        idx_l = self.lang_combo.findData(cur_lang)
        if idx_l >= 0:
            self.lang_combo.setCurrentIndex(idx_l)

        lang_lay.addWidget(lang_ico)
        lang_lay.addWidget(lang_lbl)
        lang_lay.addStretch()
        lang_lay.addWidget(self.lang_combo)
        root.addWidget(lang_card)

        # 2. Metadaten-API-Schlüssel (TMDB, AudioDB, AcoustID, Google Books)
        api_card = QFrame(self)
        api_card.setObjectName("Card")
        api_lay = QVBoxLayout(api_card)
        api_lay.setContentsMargins(14, 12, 14, 12)
        api_lay.setSpacing(8)

        api_hdr = QLabel(tr("settings.api_header"), api_card)
        api_hdr.setStyleSheet("font-weight: 700; color: #1d1d1f;")
        api_lay.addWidget(api_hdr)

        self.tmdb_edit = QLineEdit(self.db.get_setting("api_key_tmdb", ""), api_card)
        self.tmdb_edit.setPlaceholderText(tr("settings.tmdb_key"))
        self.tmdb_edit.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)

        self.audiodb_edit = QLineEdit(self.db.get_setting("api_key_audiodb", "2"), api_card)
        self.audiodb_edit.setPlaceholderText(tr("settings.audiodb_key"))

        self.acoustid_edit = QLineEdit(self.db.get_setting("api_key_acoustid", ""), api_card)
        self.acoustid_edit.setPlaceholderText(tr("settings.acoustid_key"))
        self.acoustid_edit.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)

        self.gbooks_edit = QLineEdit(self.db.get_setting("api_key_googlebooks", ""), api_card)
        self.gbooks_edit.setPlaceholderText(tr("settings.googlebooks_key"))
        self.gbooks_edit.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)

        for glyph, widget in (
            ("video", self.tmdb_edit),
            ("music", self.audiodb_edit),
            ("disc", self.acoustid_edit),
            ("audiobook", self.gbooks_edit),
        ):
            row = QHBoxLayout()
            ico = QLabel(api_card)
            ico.setPixmap(make_glyph_icon(glyph, "#515154", 15).pixmap(15, 15))
            row.addWidget(ico)
            row.addWidget(widget, 1)
            api_lay.addLayout(row)

        hint_lbl = QLabel(tr("settings.free_hint"), api_card)
        hint_lbl.setWordWrap(True)
        hint_lbl.setStyleSheet("color: #545458; font-size: 11px;")
        api_lay.addWidget(hint_lbl)
        root.addWidget(api_card)

        # 3. Verhalten
        beh_card = QFrame(self)
        beh_card.setObjectName("Card")
        beh_lay = QVBoxLayout(beh_card)
        beh_lay.setContentsMargins(14, 10, 14, 10)
        beh_lay.setSpacing(6)
        self.auto_sync_chk = QCheckBox(tr("settings.auto_sync"), beh_card)
        self.auto_sync_chk.setChecked(self.db.get_setting("auto_sync_devices", "1") == "1")
        self.tray_chk = QCheckBox(tr("settings.close_to_tray"), beh_card)
        self.tray_chk.setChecked(self.db.get_setting("close_to_tray", "1") == "1")
        beh_lay.addWidget(self.auto_sync_chk)
        beh_lay.addWidget(self.tray_chk)
        root.addWidget(beh_card)

        root.addStretch()

        btns = QHBoxLayout()
        btns.addStretch()
        cancel_btn = QPushButton(self)
        cancel_btn.setObjectName("IconBtn")
        cancel_btn.setIcon(make_glyph_icon("close", "#3a3a3c", 15))
        cancel_btn.setIconSize(QSize(15, 15))
        cancel_btn.setToolTip(tr("tip.cancel"))
        cancel_btn.clicked.connect(self.reject)

        ok_btn = QPushButton(self)
        ok_btn.setObjectName("IconPrimaryBtn")
        ok_btn.setIcon(make_glyph_icon("check", "#ffffff", 15))
        ok_btn.setIconSize(QSize(15, 15))
        ok_btn.setToolTip(tr("tip.save"))
        ok_btn.clicked.connect(self._save)

        btns.addWidget(cancel_btn)
        btns.addWidget(ok_btn)
        root.addLayout(btns)

    def _save(self) -> None:
        old_lang = get_language()
        new_lang = str(self.lang_combo.currentData() or "de")
        self.db.set_setting("ui_language", new_lang)
        self.db.set_setting("api_key_tmdb", self.tmdb_edit.text().strip())
        self.db.set_setting("api_key_audiodb", self.audiodb_edit.text().strip() or "2")
        self.db.set_setting("api_key_acoustid", self.acoustid_edit.text().strip())
        self.db.set_setting("api_key_googlebooks", self.gbooks_edit.text().strip())
        self.db.set_setting("auto_sync_devices", "1" if self.auto_sync_chk.isChecked() else "0")
        self.db.set_setting("close_to_tray", "1" if self.tray_chk.isChecked() else "0")

        set_language(new_lang)
        if new_lang != old_lang:
            self.language_changed.emit(new_lang)
        self.accept()
