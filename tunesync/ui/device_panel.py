"""Selbsterklärende Geräte-Ansicht mit minimalem Text und klaren Vektor-Piktogrammen."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from PyQt6.QtCore import QSize, Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.apple_sync import KNOWN_IOS_MEDIA_APPS, AppleDevice, AppleDeviceManager
from ..core.database import Database
from .icons import make_device_hero_pixmap, make_glyph_icon


class DeviceSyncWorker(QThread):
    progress = pyqtSignal(int, int, str)
    finished_ok = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, mgr: AppleDeviceManager, device: AppleDevice) -> None:
        super().__init__()
        self.mgr = mgr
        self.device = device

    def run(self) -> None:
        try:
            res = self.mgr.sync_device(
                self.device,
                progress_cb=lambda cur, tot, label: self.progress.emit(cur, tot, label),
            )
            self.finished_ok.emit(res)
        except Exception as exc:
            self.failed.emit(str(exc))


class DeviceSummaryPanel(QWidget):
    """Geräte-Konfiguration mit minimalem Text und selbsterklärenden Symbolen."""

    sync_completed = pyqtSignal(str)

    def __init__(self, db: Database, sync_mgr: AppleDeviceManager, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.db = db
        self.sync_mgr = sync_mgr
        self._device: Optional[AppleDevice] = None
        self._worker: Optional[DeviceSyncWorker] = None

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 16, 20, 16)
        root.setSpacing(14)

        # --- Geräte-Header ---
        header_card = QFrame()
        header_card.setObjectName("Card")
        hc_layout = QHBoxLayout(header_card)
        hc_layout.setContentsMargins(18, 16, 18, 16)
        hc_layout.setSpacing(14)

        self.dev_icon_lbl = QLabel()
        self.dev_icon_lbl.setFixedSize(46, 46)
        self.dev_icon_lbl.setPixmap(make_device_hero_pixmap("ios_modern", 46))
        hc_layout.addWidget(self.dev_icon_lbl)

        info_col = QVBoxLayout()
        info_col.setSpacing(4)
        title_row = QHBoxLayout()
        self.dev_title_lbl = QLabel("—")
        self.dev_title_lbl.setStyleSheet("font-size: 16px; font-weight: 700; color: #1d1d1f;")
        self.battery_badge_lbl = QLabel("—")
        self.battery_badge_lbl.setStyleSheet(
            "background: #f2f2f7; color: #3a3a3c; border-radius: 10px; padding: 2px 9px; font-size: 11px; font-weight: 600;"
        )
        title_row.addWidget(self.dev_title_lbl)
        title_row.addSpacing(8)
        title_row.addWidget(self.battery_badge_lbl)
        title_row.addStretch()

        self.dev_meta_lbl = QLabel("")
        self.dev_meta_lbl.setStyleSheet("color: #86868b; font-size: 12px;")
        info_col.addLayout(title_row)
        info_col.addWidget(self.dev_meta_lbl)

        bars_row = QHBoxLayout()
        self.capacity_bar = QProgressBar()
        self.capacity_bar.setFixedHeight(6)
        self.capacity_bar.setRange(0, 100)
        self.capacity_bar.setValue(0)
        self.capacity_bar.setTextVisible(False)

        self.battery_bar = QProgressBar()
        self.battery_bar.setFixedHeight(6)
        self.battery_bar.setFixedWidth(96)
        self.battery_bar.setRange(0, 100)
        self.battery_bar.setValue(0)
        self.battery_bar.setTextVisible(False)
        self.battery_bar.setStyleSheet(
            "QProgressBar { background: #e5e5ea; border-radius: 3px; } "
            "QProgressBar::chunk { background: #34c759; border-radius: 3px; }"
        )
        bars_row.addWidget(self.capacity_bar, 1)
        bars_row.addSpacing(10)
        bars_row.addWidget(self.battery_bar)

        self.capacity_lbl = QLabel("")
        self.capacity_lbl.setStyleSheet("color: #6e6e73; font-size: 11px;")
        info_col.addLayout(bars_row)
        info_col.addWidget(self.capacity_lbl)
        hc_layout.addLayout(info_col, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)
        self.pair_btn = QPushButton()
        self.pair_btn.setObjectName("IconBtn")
        self.pair_btn.setIcon(make_glyph_icon("link", "#3a3a3c", 16))
        self.pair_btn.setIconSize(QSize(16, 16))
        self.pair_btn.setToolTip("Koppeln")
        self.pair_btn.clicked.connect(self._pair_device)

        self.sync_now_btn = QPushButton()
        self.sync_now_btn.setObjectName("IconPrimaryBtn")
        self.sync_now_btn.setIcon(make_glyph_icon("sync", "#ffffff", 16))
        self.sync_now_btn.setIconSize(QSize(16, 16))
        self.sync_now_btn.setToolTip("Synchronisieren")
        self.sync_now_btn.clicked.connect(self.trigger_sync)

        btn_row.addWidget(self.pair_btn)
        btn_row.addWidget(self.sync_now_btn)
        hc_layout.addLayout(btn_row)
        root.addWidget(header_card)

        # --- Tabs (reine Piktogramm-Reiter) ---
        self.tabs = QTabWidget()
        self.tabs.setIconSize(QSize(17, 17))
        root.addWidget(self.tabs, 1)

        # Tab 1: Allgemein
        ov_tab = QWidget()
        ov_layout = QVBoxLayout(ov_tab)
        ov_layout.setContentsMargins(18, 16, 18, 16)
        ov_layout.setSpacing(12)

        self.auto_sync_chk = QCheckBox("Auto-Sync")
        self.auto_sync_chk.setToolTip("Automatisch bei USB-Verbindung synchronisieren")
        self.auto_sync_chk.setChecked(True)
        ov_layout.addWidget(self.auto_sync_chk)

        self.two_way_sync_chk = QCheckBox("Zwei-Wege-Status")
        self.two_way_sync_chk.setToolTip("Gespielt-Status, Positionen und Wertungen vom Gerät übernehmen")
        self.two_way_sync_chk.setChecked(True)
        ov_layout.addWidget(self.two_way_sync_chk)

        conv_row = QHBoxLayout()
        self.transcode_chk = QCheckBox("MP3-Konvertierung")
        self.transcode_chk.setToolTip("FLAC / OGG / WAV beim Sync automatisch in MP3 wandeln")
        self.transcode_bitrate_combo = QComboBox()
        self.transcode_bitrate_combo.addItem("128k", 128)
        self.transcode_bitrate_combo.addItem("192k", 192)
        self.transcode_bitrate_combo.addItem("256k", 256)
        self.transcode_bitrate_combo.addItem("320k", 320)
        self.transcode_bitrate_combo.setCurrentIndex(1)
        conv_row.addWidget(self.transcode_chk)
        conv_row.addWidget(self.transcode_bitrate_combo)
        conv_row.addStretch()
        ov_layout.addLayout(conv_row)

        app_row = QHBoxLayout()
        app_ico = QLabel()
        app_ico.setPixmap(make_glyph_icon("iphone", "#6e6e73", 15).pixmap(15, 15))
        app_ico.setToolTip("Ziel-App auf iPhone / iPad")
        self.target_app_combo = QComboBox()
        self.target_app_combo.setToolTip("Ziel-App auf iPhone / iPad")
        for bid, label in KNOWN_IOS_MEDIA_APPS.items():
            short_lbl = label.split(" (")[0]
            self.target_app_combo.addItem(short_lbl, bid)
        app_row.addWidget(app_ico)
        app_row.addWidget(self.target_app_combo, 1)
        ov_layout.addLayout(app_row)

        ov_layout.addStretch()
        idx_t0 = self.tabs.addTab(ov_tab, make_glyph_icon("sliders", "#3a3a3c", 16), "")
        self.tabs.setTabToolTip(idx_t0, "Allgemein")

        # Tab 2: Musik
        mus_tab = QWidget()
        mus_layout = QVBoxLayout(mus_tab)
        mus_layout.setContentsMargins(18, 16, 18, 16)
        mus_layout.setSpacing(10)
        top_mus = QHBoxLayout()
        self.sync_music_chk = QCheckBox()
        self.sync_music_chk.setToolTip("Musik synchronisieren")
        self.sync_music_chk.setChecked(True)
        self.music_mode_combo = QComboBox()
        self.music_mode_combo.addItem("Alle", "all")
        self.music_mode_combo.addItem("Markierte", "checked")
        self.music_mode_combo.addItem("Auswahl", "selected_playlists")
        top_mus.addWidget(self.sync_music_chk)
        top_mus.addWidget(self.music_mode_combo, 1)
        mus_layout.addLayout(top_mus)

        self.playlist_list = QListWidget()
        mus_layout.addWidget(self.playlist_list, 1)
        idx_t1 = self.tabs.addTab(mus_tab, make_glyph_icon("music", "#3a3a3c", 16), "")
        self.tabs.setTabToolTip(idx_t1, "Musik")

        # Tab 3: Podcasts
        pod_tab = QWidget()
        pod_layout = QVBoxLayout(pod_tab)
        pod_layout.setContentsMargins(18, 16, 18, 16)
        pod_layout.setSpacing(10)

        top_pod = QHBoxLayout()
        self.sync_podcasts_chk = QCheckBox()
        self.sync_podcasts_chk.setToolTip("Podcasts synchronisieren")
        self.sync_podcasts_chk.setChecked(True)
        self.podcast_mode_combo = QComboBox()
        self.podcast_mode_combo.addItem("Ungespielte", "unplayed")
        self.podcast_mode_combo.addItem("10 neueste", "global_last_10")
        self.podcast_mode_combo.addItem("20 neueste", "global_last_20")
        self.podcast_mode_combo.addItem("10 je Sendung", "last_10")
        self.podcast_mode_combo.addItem("5 je Sendung", "last_5")
        self.podcast_mode_combo.addItem("3 je Sendung", "last_3")
        self.podcast_mode_combo.addItem("1 je Sendung", "last_1")
        self.podcast_mode_combo.addItem("10 ungespielte je Sendung", "last_unplayed_10")
        self.podcast_mode_combo.addItem("5 ungespielte je Sendung", "last_unplayed_5")
        self.podcast_mode_combo.addItem("Alle geladenen", "all_downloaded")
        self.remove_played_on_sync_chk = QCheckBox("Gespielte entfernen")
        self.remove_played_on_sync_chk.setChecked(True)
        top_pod.addWidget(self.sync_podcasts_chk)
        top_pod.addWidget(self.podcast_mode_combo, 1)
        top_pod.addWidget(self.remove_played_on_sync_chk)
        pod_layout.addLayout(top_pod)

        self.podcasts_list = QListWidget()
        pod_layout.addWidget(self.podcasts_list, 1)
        idx_t2 = self.tabs.addTab(pod_tab, make_glyph_icon("podcast", "#3a3a3c", 16), "")
        self.tabs.setTabToolTip(idx_t2, "Podcasts")

        # Tab 4: System (Backups & Fotos)
        bak_tab = QWidget()
        bak_layout = QVBoxLayout(bak_tab)
        bak_layout.setContentsMargins(18, 16, 18, 16)
        bak_layout.setSpacing(10)
        bak_btn_row = QHBoxLayout()
        self.bak_create_btn = QPushButton()
        self.bak_create_btn.setObjectName("IconBtn")
        self.bak_create_btn.setIcon(make_glyph_icon("backup", "#3a3a3c", 16))
        self.bak_create_btn.setIconSize(QSize(16, 16))
        self.bak_create_btn.setToolTip("Backup erstellen")
        self.bak_create_btn.clicked.connect(self._run_backup)

        self.bak_restore_btn = QPushButton()
        self.bak_restore_btn.setObjectName("IconBtn")
        self.bak_restore_btn.setIcon(make_glyph_icon("restore", "#3a3a3c", 16))
        self.bak_restore_btn.setIconSize(QSize(16, 16))
        self.bak_restore_btn.setToolTip("Backup wiederherstellen")
        self.bak_restore_btn.clicked.connect(self._run_restore_backup)

        self.dcim_import_btn = QPushButton()
        self.dcim_import_btn.setObjectName("IconBtn")
        self.dcim_import_btn.setIcon(make_glyph_icon("camera", "#3a3a3c", 16))
        self.dcim_import_btn.setIconSize(QSize(16, 16))
        self.dcim_import_btn.setToolTip("Kamera-Fotos (DCIM) importieren")
        self.dcim_import_btn.clicked.connect(self._run_dcim_import)

        bak_btn_row.addWidget(self.bak_create_btn)
        bak_btn_row.addWidget(self.bak_restore_btn)
        bak_btn_row.addWidget(self.dcim_import_btn)
        bak_btn_row.addStretch()
        bak_layout.addLayout(bak_btn_row)

        self.logs_list = QListWidget()
        bak_layout.addWidget(self.logs_list, 1)
        idx_t3 = self.tabs.addTab(bak_tab, make_glyph_icon("backup", "#3a3a3c", 16), "")
        self.tabs.setTabToolTip(idx_t3, "Backups, Fotos & Protokoll")

        # Untere Statuszeile (Auto-Save aller Regler)
        bottom_row = QHBoxLayout()
        self.sync_status_lbl = QLabel("")
        self.sync_status_lbl.setStyleSheet("color: #86868b; font-size: 11px;")
        bottom_row.addWidget(self.sync_status_lbl, 1)
        root.addLayout(bottom_row)

        self._loading_device = False
        # Auto-Save bei jeder Einstellungsänderung
        for chk in (
            self.auto_sync_chk,
            self.two_way_sync_chk,
            self.transcode_chk,
            self.sync_music_chk,
            self.sync_podcasts_chk,
            self.remove_played_on_sync_chk,
        ):
            chk.toggled.connect(self._auto_save_if_ready)
        for cmb in (
            self.transcode_bitrate_combo,
            self.target_app_combo,
            self.music_mode_combo,
            self.podcast_mode_combo,
        ):
            cmb.currentIndexChanged.connect(self._auto_save_if_ready)
        self.playlist_list.itemChanged.connect(lambda _it: self._auto_save_if_ready())
        self.podcasts_list.itemChanged.connect(lambda _it: self._auto_save_if_ready())

    def _auto_save_if_ready(self) -> None:
        if not getattr(self, "_loading_device", False) and self._device is not None:
            self.save_current_profile(silent=True)

    def load_device(self, device: AppleDevice) -> None:
        self._loading_device = True
        self._device = device
        profile = self.db.get_or_create_device_profile(
            device.udid,
            device.name,
            device.device_class,
            device.model_name,
            device.product_version,
        )

        self.dev_icon_lbl.setPixmap(make_device_hero_pixmap(device.device_class, 46))
        self.dev_title_lbl.setText(device.name)
        meta_parts = [p for p in (device.model_name, f"iOS {device.product_version}" if device.product_version else "") if p and p != "Vorschau"]
        self.dev_meta_lbl.setText(" · ".join(meta_parts) if meta_parts else device.udid[:16])
        self.battery_badge_lbl.setText(device.battery_status_label())

        if device.battery_percent >= 0:
            self.battery_bar.setVisible(True)
            self.battery_bar.setValue(device.battery_percent)
            if device.battery_percent <= 20 and not device.battery_charging:
                self.battery_badge_lbl.setStyleSheet(
                    "background: #ffeceb; color: #b71c1c; border-radius: 10px; padding: 2px 9px; font-size: 11px; font-weight: 600;"
                )
            elif device.battery_charging or device.external_power_connected:
                self.battery_badge_lbl.setStyleSheet(
                    "background: #e8f2ff; color: #0055cc; border-radius: 10px; padding: 2px 9px; font-size: 11px; font-weight: 600;"
                )
            else:
                self.battery_badge_lbl.setStyleSheet(
                    "background: #eaf7ed; color: #1b5e20; border-radius: 10px; padding: 2px 9px; font-size: 11px; font-weight: 600;"
                )
        else:
            self.battery_bar.setVisible(False)
            self.battery_badge_lbl.setStyleSheet(
                "background: #f2f2f7; color: #636366; border-radius: 10px; padding: 2px 9px; font-size: 11px;"
            )

        if device.total_bytes > 0:
            used = max(0, device.total_bytes - device.free_bytes)
            pct = int(round((used / device.total_bytes) * 100))
            used_gb = used / (1024**3)
            tot_gb = device.total_bytes / (1024**3)
            self.capacity_bar.setValue(pct)
            self.capacity_lbl.setText(f"{used_gb:.0f} / {tot_gb:.0f} GB")
        else:
            self.capacity_bar.setValue(0)
            self.capacity_lbl.setText("")

        self.target_app_combo.setEnabled(device.device_class == "ios_modern")
        idx_app = self.target_app_combo.findData(profile.get("target_ios_app"))
        if idx_app >= 0:
            self.target_app_combo.setCurrentIndex(idx_app)

        self.auto_sync_chk.setChecked(bool(profile.get("auto_sync_on_connect", 1)))
        self.sync_music_chk.setChecked(bool(profile.get("sync_music", 1)))
        idx_mm = self.music_mode_combo.findData(profile.get("sync_music_mode", "all"))
        if idx_mm >= 0:
            self.music_mode_combo.setCurrentIndex(idx_mm)

        self.sync_podcasts_chk.setChecked(bool(profile.get("sync_podcasts", 1)))
        idx_pm = self.podcast_mode_combo.findData(profile.get("sync_podcasts_mode", "unplayed"))
        if idx_pm >= 0:
            self.podcast_mode_combo.setCurrentIndex(idx_pm)
        self.remove_played_on_sync_chk.setChecked(bool(profile.get("remove_played_podcasts_on_sync", 1)))

        self.two_way_sync_chk.setChecked(bool(profile.get("two_way_status_sync", 1)))
        default_conv = 1 if device.device_class == "ipod_classic" else 0
        self.transcode_chk.setChecked(bool(profile.get("transcode_for_device", default_conv)))
        idx_br = self.transcode_bitrate_combo.findData(int(profile.get("transcode_bitrate_kbps") or 192))
        if idx_br >= 0:
            self.transcode_bitrate_combo.setCurrentIndex(idx_br)

        sel_pls = set(json.loads(profile.get("selected_playlists_json") or "[]"))
        self.playlist_list.clear()
        for pl in self.db.list_playlists():
            item = QListWidgetItem(f"{pl['name']}  ({pl['track_count']})")
            item.setIcon(make_glyph_icon("smart_playlist" if pl.get("is_smart") else "playlist", "#515154", 15))
            item.setData(Qt.ItemDataRole.UserRole, int(pl["id"]))
            item.setCheckState(Qt.CheckState.Checked if int(pl["id"]) in sel_pls else Qt.CheckState.Unchecked)
            self.playlist_list.addItem(item)

        sel_pods = set(json.loads(profile.get("selected_podcasts_json") or "[]"))
        self.podcasts_list.clear()
        for pod in self.db.list_podcasts():
            item = QListWidgetItem(f"{pod['title']}  ({pod['downloaded_count'] or 0})")
            item.setIcon(make_glyph_icon("podcast", "#515154", 15))
            item.setData(Qt.ItemDataRole.UserRole, int(pod["id"]))
            item.setCheckState(Qt.CheckState.Checked if int(pod["id"]) in sel_pods else Qt.CheckState.Unchecked)
            self.podcasts_list.addItem(item)

        self._reload_logs()
        self._loading_device = False

    def _reload_logs(self) -> None:
        self.logs_list.clear()
        if not self._device:
            return
        for log in self.db.list_sync_logs(self._device.udid):
            it = QListWidgetItem(f"{log['finished_at'][:16]}  ·  +{log['files_copied']} / -{log['files_removed']}")
            it.setIcon(
                make_glyph_icon(
                    "check_circle" if log["status"] == "success" else "refresh",
                    "#34c759" if log["status"] == "success" else "#ff3b30",
                    14,
                )
            )
            it.setToolTip(log["summary"])
            self.logs_list.addItem(it)

    def save_current_profile(self, silent: bool = False) -> None:
        if not self._device:
            return
        sel_pls = [
            int(self.playlist_list.item(i).data(Qt.ItemDataRole.UserRole))
            for i in range(self.playlist_list.count())
            if self.playlist_list.item(i).checkState() == Qt.CheckState.Checked
        ]
        sel_pods = [
            int(self.podcasts_list.item(i).data(Qt.ItemDataRole.UserRole))
            for i in range(self.podcasts_list.count())
            if self.podcasts_list.item(i).checkState() == Qt.CheckState.Checked
        ]
        self.db.save_device_profile(
            {
                "udid": self._device.udid,
                "target_ios_app": str(self.target_app_combo.currentData()),
                "auto_sync_on_connect": self.auto_sync_chk.isChecked(),
                "sync_music": self.sync_music_chk.isChecked(),
                "sync_music_mode": str(self.music_mode_combo.currentData()),
                "selected_playlists": sel_pls,
                "sync_podcasts": self.sync_podcasts_chk.isChecked(),
                "sync_podcasts_mode": str(self.podcast_mode_combo.currentData()),
                "selected_podcasts": sel_pods,
                "remove_played_podcasts_on_sync": self.remove_played_on_sync_chk.isChecked(),
                "two_way_status_sync": self.two_way_sync_chk.isChecked(),
                "transcode_for_device": self.transcode_chk.isChecked(),
                "transcode_bitrate_kbps": int(self.transcode_bitrate_combo.currentData() or 192),
            }
        )
        if not silent:
            self.sync_status_lbl.setText("")

    def trigger_sync(self) -> None:
        if not self._device:
            return
        self.save_current_profile()
        self.sync_now_btn.setEnabled(False)
        self.sync_status_lbl.setText(f"{self._device.name}…")
        self._worker = DeviceSyncWorker(self.sync_mgr, self._device)
        self._worker.progress.connect(
            lambda cur, tot, lbl: self.sync_status_lbl.setText(f"{cur}/{tot} · {lbl}")
        )
        self._worker.finished_ok.connect(self._on_sync_done)
        self._worker.failed.connect(self._on_sync_failed)
        self._worker.start()

    def _on_sync_done(self, res: dict[str, Any]) -> None:
        self.sync_now_btn.setEnabled(True)
        self.sync_status_lbl.setText(f"+{res['copied']} / -{res['removed']}")
        self._reload_logs()
        self.sync_completed.emit(res["summary"])

    def _on_sync_failed(self, err: str) -> None:
        self.sync_now_btn.setEnabled(True)
        self.sync_status_lbl.setText(err)
        self._reload_logs()
        QMessageBox.warning(self, "Sync", err)

    def _pair_device(self) -> None:
        if not self._device:
            return
        _ok, msg = self.sync_mgr.pair_ios_device(self._device.udid)
        QMessageBox.information(self, "Koppeln", msg)

    def _run_backup(self) -> None:
        if not self._device:
            return
        dest = QFileDialog.getExistingDirectory(self, "Backup-Ziel", str(Path.home()))
        if not dest:
            return
        ok, msg = self.sync_mgr.create_ios_backup(self._device.udid, dest)
        if ok:
            QMessageBox.information(self, "Backup", msg)
        else:
            QMessageBox.warning(self, "Backup", msg)

    def _run_restore_backup(self) -> None:
        if not self._device:
            return
        src = QFileDialog.getExistingDirectory(self, "Backup wählen", str(Path.home()))
        if not src:
            return
        ans = QMessageBox.question(
            self,
            "Wiederherstellen",
            f"{self._device.name} aus '{src}' wiederherstellen?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        ok, msg = self.sync_mgr.restore_ios_backup(self._device.udid, src)
        if ok:
            QMessageBox.information(self, "Wiederherstellen", msg)
        else:
            QMessageBox.warning(self, "Wiederherstellen", msg)

    def _run_dcim_import(self) -> None:
        if not self._device:
            return
        dest = QFileDialog.getExistingDirectory(self, "Zielordner", str(Path.home() / "Bilder"))
        if not dest:
            return
        ok, _count, msg = self.sync_mgr.import_dcim_photos(self._device, dest)
        if ok:
            self.sync_status_lbl.setText(msg)
            QMessageBox.information(self, "Fotos", msg)
        else:
            QMessageBox.warning(self, "Fotos", msg)
