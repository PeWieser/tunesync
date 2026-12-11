"""Preferences dialog with General, Playback, Downloads, Podcasts, and API sections."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QSize, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.database import Database
from ..core.i18n import get_language, set_language, tr
from .icons import make_glyph_icon


class SettingsDialog(QDialog):
    """Central application preferences, retained in the local settings database."""

    language_changed = pyqtSignal(str)

    def __init__(self, db: Database, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.db = db
        self.setWindowTitle(tr("settings.title"))
        self.resize(650, 520)
        self.setMinimumSize(560, 440)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)
        self.tabs = QTabWidget(self)
        root.addWidget(self.tabs, 1)

        # General
        general_page = QWidget(self)
        general_layout = QVBoxLayout(general_page)
        general_layout.setContentsMargins(8, 10, 8, 8)
        general_layout.setSpacing(10)

        lang_card = QFrame(general_page)
        lang_card.setObjectName("Card")
        lang_lay = QHBoxLayout(lang_card)
        lang_lay.setContentsMargins(14, 10, 14, 10)
        lang_lay.setSpacing(8)
        lang_ico = QLabel(lang_card)
        lang_ico.setPixmap(make_glyph_icon("globe", "#3a3a3c", 17).pixmap(17, 17))
        lang_lbl = QLabel(tr("settings.language"), lang_card)
        lang_lbl.setStyleSheet("font-weight: 600;")
        self.lang_combo = QComboBox(lang_card)
        self.lang_combo.addItem("Deutsch", "de")
        self.lang_combo.addItem("English", "en")
        cur_lang = self.db.get_setting("ui_language", get_language()) or "de"
        idx = self.lang_combo.findData(cur_lang)
        if idx >= 0:
            self.lang_combo.setCurrentIndex(idx)
        lang_lay.addWidget(lang_ico)
        lang_lay.addWidget(lang_lbl)
        lang_lay.addStretch()
        lang_lay.addWidget(self.lang_combo)
        general_layout.addWidget(lang_card)

        behavior_card = QFrame(general_page)
        behavior_card.setObjectName("Card")
        behavior_layout = QVBoxLayout(behavior_card)
        behavior_layout.setContentsMargins(14, 12, 14, 12)
        behavior_layout.setSpacing(8)
        self.auto_sync_chk = QCheckBox(tr("settings.auto_sync"), behavior_card)
        self.auto_sync_chk.setChecked(self.db.get_setting("auto_sync_devices", "1") == "1")
        self.tray_chk = QCheckBox(tr("settings.close_to_tray"), behavior_card)
        self.tray_chk.setChecked(self.db.get_setting("close_to_tray", "1") == "1")
        behavior_layout.addWidget(self.auto_sync_chk)
        behavior_layout.addWidget(self.tray_chk)
        general_layout.addWidget(behavior_card)
        general_layout.addStretch()
        self.tabs.addTab(general_page, tr("settings.general_tab"))

        # Playback
        playback_page = QWidget(self)
        playback_layout = QVBoxLayout(playback_page)
        playback_layout.setContentsMargins(8, 10, 8, 8)
        playback_layout.setSpacing(10)
        playback_card = QFrame(playback_page)
        playback_card.setObjectName("Card")
        playback_form = QFormLayout(playback_card)
        playback_form.setContentsMargins(14, 12, 14, 12)
        playback_form.setHorizontalSpacing(16)
        playback_form.setVerticalSpacing(12)
        self.volume_spin = QSpinBox(playback_card)
        self.volume_spin.setRange(0, 100)
        self.volume_spin.setSuffix(" %")
        self.volume_spin.setValue(self._setting_int("playback_volume", 75, 0, 100))
        self.skip_back_spin = QSpinBox(playback_card)
        self.skip_back_spin.setRange(1, 180)
        self.skip_back_spin.setSuffix(" s")
        self.skip_back_spin.setValue(self._setting_int("skip_back_seconds", 15, 1, 180))
        self.skip_forward_spin = QSpinBox(playback_card)
        self.skip_forward_spin.setRange(1, 300)
        self.skip_forward_spin.setSuffix(" s")
        self.skip_forward_spin.setValue(self._setting_int("skip_forward_seconds", 30, 1, 300))
        playback_form.addRow(tr("settings.playback_header"), QLabel("", playback_card))
        playback_form.addRow(tr("settings.volume"), self.volume_spin)
        playback_form.addRow(tr("settings.skip_back"), self.skip_back_spin)
        playback_form.addRow(tr("settings.skip_forward"), self.skip_forward_spin)
        playback_layout.addWidget(playback_card)
        playback_layout.addStretch()
        self.tabs.addTab(playback_page, tr("settings.playback_tab"))

        # Downloads
        downloads_page = QWidget(self)
        downloads_layout = QVBoxLayout(downloads_page)
        downloads_layout.setContentsMargins(8, 10, 8, 8)
        downloads_layout.setSpacing(10)
        downloads_card = QFrame(downloads_page)
        downloads_card.setObjectName("Card")
        downloads_form = QFormLayout(downloads_card)
        downloads_form.setContentsMargins(14, 12, 14, 12)
        downloads_form.setHorizontalSpacing(14)
        downloads_form.setVerticalSpacing(12)
        default_download_dir = str(Path.home() / "Podcasts" / "TuneSync")
        self.download_dir_edit = QLineEdit(
            self.db.get_setting("podcast_download_dir", default_download_dir) or default_download_dir,
            downloads_card,
        )
        self.download_dir_edit.setReadOnly(True)
        self.browse_download_dir_btn = QPushButton(tr("settings.choose_folder"), downloads_card)
        self.browse_download_dir_btn.setObjectName("IconBtn")
        self.browse_download_dir_btn.clicked.connect(self._choose_download_directory)
        dir_row = QHBoxLayout()
        dir_row.addWidget(self.download_dir_edit, 1)
        dir_row.addWidget(self.browse_download_dir_btn)
        dir_host = QWidget(downloads_card)
        dir_host.setLayout(dir_row)
        self.concurrent_spin = QSpinBox(downloads_card)
        self.concurrent_spin.setRange(1, 8)
        self.concurrent_spin.setValue(self._setting_int("download_max_concurrent", 2, 1, 8))
        downloads_form.addRow(tr("settings.download_header"), QLabel("", downloads_card))
        downloads_form.addRow(tr("settings.download_dir"), dir_host)
        downloads_form.addRow(tr("settings.concurrent_downloads"), self.concurrent_spin)
        downloads_layout.addWidget(downloads_card)
        downloads_layout.addStretch()
        self.tabs.addTab(downloads_page, tr("settings.downloads_tab"))

        # Podcasts
        podcasts_page = QWidget(self)
        podcasts_layout = QVBoxLayout(podcasts_page)
        podcasts_layout.setContentsMargins(8, 10, 8, 8)
        podcasts_layout.setSpacing(10)
        podcast_card = QFrame(podcasts_page)
        podcast_card.setObjectName("Card")
        podcast_form = QFormLayout(podcast_card)
        podcast_form.setContentsMargins(14, 12, 14, 12)
        podcast_form.setHorizontalSpacing(16)
        podcast_form.setVerticalSpacing(12)
        self.podcast_interval_spin = QSpinBox(podcast_card)
        self.podcast_interval_spin.setRange(5, 1440)
        self.podcast_interval_spin.setSuffix(" min")
        self.podcast_interval_spin.setValue(self._setting_int("podcast_check_interval_min", 30, 5, 1440))
        self.global_auto_download_chk = QCheckBox(tr("settings.global_auto_download"), podcast_card)
        self.global_auto_download_chk.setChecked(self.db.get_setting("podcast_global_auto_download", "1") == "1")
        podcast_form.addRow(tr("settings.podcast_header"), QLabel("", podcast_card))
        podcast_form.addRow(tr("settings.podcast_interval"), self.podcast_interval_spin)
        podcast_form.addRow(self.global_auto_download_chk)
        podcasts_layout.addWidget(podcast_card)
        self.apple_account_note = QLabel(tr("settings.apple_account_note"), podcasts_page)
        self.apple_account_note.setWordWrap(True)
        self.apple_account_note.setStyleSheet("color: #545458; font-size: 11px; padding: 4px 2px;")
        podcasts_layout.addWidget(self.apple_account_note)
        podcasts_layout.addStretch()
        self.tabs.addTab(podcasts_page, tr("settings.podcasts_tab"))

        # Metadata APIs
        api_page = QWidget(self)
        api_layout = QVBoxLayout(api_page)
        api_layout.setContentsMargins(8, 10, 8, 8)
        api_layout.setSpacing(10)
        api_card = QFrame(api_page)
        api_card.setObjectName("Card")
        api_form = QFormLayout(api_card)
        api_form.setContentsMargins(14, 12, 14, 12)
        api_form.setHorizontalSpacing(14)
        api_form.setVerticalSpacing(10)
        self.tmdb_edit = QLineEdit(self.db.get_setting("api_key_tmdb", ""), api_card)
        self.tmdb_edit.setPlaceholderText(tr("settings.tmdb_key"))
        self.tmdb_edit.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)
        self.audiodb_edit = QLineEdit(self.db.get_setting("api_key_audiodb", "2"), api_card)
        self.audiodb_edit.setPlaceholderText(tr("settings.audiodb_key"))
        self.gbooks_edit = QLineEdit(self.db.get_setting("api_key_googlebooks", ""), api_card)
        self.gbooks_edit.setPlaceholderText(tr("settings.googlebooks_key"))
        self.gbooks_edit.setEchoMode(QLineEdit.EchoMode.PasswordEchoOnEdit)
        api_form.addRow(tr("settings.api_header"), QLabel("", api_card))
        api_form.addRow("TMDB", self.tmdb_edit)
        api_form.addRow("TheAudioDB", self.audiodb_edit)
        api_form.addRow("Google Books", self.gbooks_edit)
        api_layout.addWidget(api_card)
        self.free_hint_lbl = QLabel(tr("settings.free_hint"), api_page)
        self.free_hint_lbl.setWordWrap(True)
        self.free_hint_lbl.setStyleSheet("color: #545458; font-size: 11px; padding: 4px 2px;")
        api_layout.addWidget(self.free_hint_lbl)
        api_layout.addStretch()
        self.tabs.addTab(api_page, tr("settings.api_tab"))

        buttons = QHBoxLayout()
        buttons.addStretch()
        self.cancel_btn = QPushButton(self)
        self.cancel_btn.setObjectName("IconBtn")
        self.cancel_btn.setIcon(make_glyph_icon("close", "#3a3a3c", 15))
        self.cancel_btn.setIconSize(QSize(15, 15))
        self.cancel_btn.setToolTip(tr("tip.cancel"))
        self.cancel_btn.clicked.connect(self.reject)
        self.save_btn = QPushButton(self)
        self.save_btn.setObjectName("IconPrimaryBtn")
        self.save_btn.setIcon(make_glyph_icon("check", "#ffffff", 15))
        self.save_btn.setIconSize(QSize(15, 15))
        self.save_btn.setToolTip(tr("tip.save"))
        self.save_btn.clicked.connect(self._save)
        buttons.addWidget(self.cancel_btn)
        buttons.addWidget(self.save_btn)
        root.addLayout(buttons)

    def _setting_int(self, key: str, default: int, minimum: int, maximum: int) -> int:
        try:
            return max(minimum, min(maximum, int(self.db.get_setting(key, str(default)) or default)))
        except (TypeError, ValueError):
            return default

    def _choose_download_directory(self) -> None:
        start = self.download_dir_edit.text().strip() or str(Path.home() / "Podcasts")
        directory = QFileDialog.getExistingDirectory(self, tr("settings.download_dir"), start)
        if directory:
            self.download_dir_edit.setText(directory)

    def _save(self) -> None:
        old_lang = get_language()
        new_lang = str(self.lang_combo.currentData() or "de")
        self.db.set_setting("ui_language", new_lang)
        self.db.set_setting("api_key_tmdb", self.tmdb_edit.text().strip())
        self.db.set_setting("api_key_audiodb", self.audiodb_edit.text().strip() or "2")
        self.db.set_setting("api_key_googlebooks", self.gbooks_edit.text().strip())
        self.db.set_setting("auto_sync_devices", "1" if self.auto_sync_chk.isChecked() else "0")
        self.db.set_setting("close_to_tray", "1" if self.tray_chk.isChecked() else "0")
        self.db.set_setting("playback_volume", str(self.volume_spin.value()))
        self.db.set_setting("skip_back_seconds", str(self.skip_back_spin.value()))
        self.db.set_setting("skip_forward_seconds", str(self.skip_forward_spin.value()))
        self.db.set_setting("download_max_concurrent", str(self.concurrent_spin.value()))
        download_dir = self.download_dir_edit.text().strip() or str(Path.home() / "Podcasts" / "TuneSync")
        self.db.set_setting("podcast_download_dir", download_dir)
        self.db.set_setting("podcast_check_interval_min", str(self.podcast_interval_spin.value()))
        self.db.set_setting("podcast_global_auto_download", "1" if self.global_auto_download_chk.isChecked() else "0")

        set_language(new_lang)
        if new_lang != old_lang:
            self.language_changed.emit(new_lang)
        self.accept()
