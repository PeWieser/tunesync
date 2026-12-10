"""Geräte-Ansicht nach Apple Human Interface Guidelines (keine Emojis, reduzierte Beschriftungen)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from PyQt6.QtCore import Qt, QThread, pyqtSignal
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
from .icons import make_device_hero_pixmap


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
    """Klare Geräte-Konfigurationsseite nach HIG-Prinzipien."""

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

        # --- Geräte-Header-Karte ---
        header_card = QFrame()
        header_card.setObjectName("Card")
        hc_layout = QHBoxLayout(header_card)
        hc_layout.setContentsMargins(18, 16, 18, 16)
        hc_layout.setSpacing(14)

        self.dev_icon_lbl = QLabel()
        self.dev_icon_lbl.setFixedSize(48, 48)
        self.dev_icon_lbl.setPixmap(make_device_hero_pixmap("ios_modern", 48))
        hc_layout.addWidget(self.dev_icon_lbl)

        info_col = QVBoxLayout()
        info_col.setSpacing(4)
        title_row = QHBoxLayout()
        self.dev_title_lbl = QLabel("Kein Gerät ausgewählt")
        self.dev_title_lbl.setStyleSheet("font-size: 16px; font-weight: 700; color: #1d1d1f;")
        self.battery_badge_lbl = QLabel("Akku n/v")
        self.battery_badge_lbl.setStyleSheet(
            "background: #f2f2f7; color: #3a3a3c; border-radius: 10px; padding: 2px 9px; font-size: 11px; font-weight: 600;"
        )
        title_row.addWidget(self.dev_title_lbl)
        title_row.addSpacing(8)
        title_row.addWidget(self.battery_badge_lbl)
        title_row.addStretch()

        self.dev_meta_lbl = QLabel("Gerät per USB verbinden")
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
        self.battery_bar.setFixedWidth(120)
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

        self.capacity_lbl = QLabel("Speicher nicht verfügbar")
        self.capacity_lbl.setStyleSheet("color: #6e6e73; font-size: 11px;")
        info_col.addLayout(bars_row)
        info_col.addWidget(self.capacity_lbl)
        hc_layout.addLayout(info_col, 1)

        btn_col = QVBoxLayout()
        btn_col.setSpacing(6)
        self.sync_now_btn = QPushButton("Synchronisieren")
        self.sync_now_btn.setObjectName("PrimaryBtn")
        self.sync_now_btn.clicked.connect(self.trigger_sync)
        self.pair_btn = QPushButton("Koppeln")
        self.pair_btn.clicked.connect(self._pair_device)
        btn_col.addWidget(self.sync_now_btn)
        btn_col.addWidget(self.pair_btn)
        hc_layout.addLayout(btn_col)
        root.addWidget(header_card)

        # --- Einstellungs-Tabs ---
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        # Tab 1: Übersicht (knapp & übersichtlich)
        ov_tab = QWidget()
        ov_layout = QVBoxLayout(ov_tab)
        ov_layout.setContentsMargins(18, 16, 18, 16)
        ov_layout.setSpacing(12)

        self.auto_sync_chk = QCheckBox("Automatisch synchronisieren bei Verbindung")
        self.auto_sync_chk.setChecked(True)
        ov_layout.addWidget(self.auto_sync_chk)

        self.two_way_sync_chk = QCheckBox("Zwei-Wege-Status-Sync (Gespielt-Status, Positionen && Wertungen abgleichen)")
        self.two_way_sync_chk.setChecked(True)
        ov_layout.addWidget(self.two_way_sync_chk)

        conv_row = QHBoxLayout()
        self.transcode_chk = QCheckBox("FLAC / OGG / WAV beim Sync nach MP3 konvertieren")
        self.transcode_bitrate_combo = QComboBox()
        self.transcode_bitrate_combo.addItem("128 kbps", 128)
        self.transcode_bitrate_combo.addItem("192 kbps", 192)
        self.transcode_bitrate_combo.addItem("256 kbps", 256)
        self.transcode_bitrate_combo.addItem("320 kbps", 320)
        self.transcode_bitrate_combo.setCurrentIndex(1)
        conv_row.addWidget(self.transcode_chk, 1)
        conv_row.addWidget(self.transcode_bitrate_combo)
        ov_layout.addLayout(conv_row)

        form = QFormLayout()
        form.setSpacing(8)
        self.target_app_combo = QComboBox()
        for bid, label in KNOWN_IOS_MEDIA_APPS.items():
            short_lbl = label.split(" (")[0]
            self.target_app_combo.addItem(short_lbl, bid)
        form.addRow("Ziel-App (iOS):", self.target_app_combo)

        deps = self.sync_mgr.check_system_dependencies()
        ready_cnt = sum(1 for ok in deps.values() if ok)
        missing = [name for name, ok in deps.items() if not ok]
        dep_txt = f"{ready_cnt}/{len(deps)} Systemmodule bereit"
        if missing:
            dep_txt += f"  (Optional: {', '.join(missing[:3])})"
        self.deps_lbl = QLabel(dep_txt)
        self.deps_lbl.setStyleSheet("color: #6e6e73; font-size: 12px;")
        form.addRow("Treiberstatus:", self.deps_lbl)
        ov_layout.addLayout(form)

        ov_layout.addStretch()
        self.tabs.addTab(ov_tab, "Allgemein")

        # Tab 2: Musik
        mus_tab = QWidget()
        mus_layout = QVBoxLayout(mus_tab)
        mus_layout.setContentsMargins(18, 16, 18, 16)
        mus_layout.setSpacing(10)
        self.sync_music_chk = QCheckBox("Musik synchronisieren")
        self.sync_music_chk.setChecked(True)
        mus_layout.addWidget(self.sync_music_chk)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Auswahl:"))
        self.music_mode_combo = QComboBox()
        self.music_mode_combo.addItem("Gesamte Mediathek", "all")
        self.music_mode_combo.addItem("Nur markierte Titel", "checked")
        self.music_mode_combo.addItem("Ausgewählte Wiedergabelisten", "selected_playlists")
        mode_row.addWidget(self.music_mode_combo, 1)
        mus_layout.addLayout(mode_row)

        self.playlist_list = QListWidget()
        mus_layout.addWidget(self.playlist_list, 1)
        self.tabs.addTab(mus_tab, "Musik")

        # Tab 3: Podcasts
        pod_tab = QWidget()
        pod_layout = QVBoxLayout(pod_tab)
        pod_layout.setContentsMargins(18, 16, 18, 16)
        pod_layout.setSpacing(10)
        self.sync_podcasts_chk = QCheckBox("Podcasts synchronisieren")
        self.sync_podcasts_chk.setChecked(True)
        pod_layout.addWidget(self.sync_podcasts_chk)

        pmode_row = QHBoxLayout()
        pmode_row.addWidget(QLabel("Folgen:"))
        self.podcast_mode_combo = QComboBox()
        self.podcast_mode_combo.addItem("Alle ungespielten", "unplayed")
        self.podcast_mode_combo.addItem("10 neueste (alle Podcasts)", "global_last_10")
        self.podcast_mode_combo.addItem("20 neueste (alle Podcasts)", "global_last_20")
        self.podcast_mode_combo.addItem("10 neueste je Podcast", "last_10")
        self.podcast_mode_combo.addItem("5 neueste je Podcast", "last_5")
        self.podcast_mode_combo.addItem("3 neueste je Podcast", "last_3")
        self.podcast_mode_combo.addItem("Neueste Folge je Podcast", "last_1")
        self.podcast_mode_combo.addItem("10 neueste ungespielte je Podcast", "last_unplayed_10")
        self.podcast_mode_combo.addItem("5 neueste ungespielte je Podcast", "last_unplayed_5")
        self.podcast_mode_combo.addItem("Alle geladenen Folgen", "all_downloaded")
        pmode_row.addWidget(self.podcast_mode_combo, 1)
        pod_layout.addLayout(pmode_row)

        self.remove_played_on_sync_chk = QCheckBox("Gespielte Folgen beim Sync entfernen")
        self.remove_played_on_sync_chk.setChecked(True)
        pod_layout.addWidget(self.remove_played_on_sync_chk)

        self.podcasts_list = QListWidget()
        pod_layout.addWidget(self.podcasts_list, 1)
        self.tabs.addTab(pod_tab, "Podcasts")

        # Tab 4: Backups & Fotos
        bak_tab = QWidget()
        bak_layout = QVBoxLayout(bak_tab)
        bak_layout.setContentsMargins(18, 16, 18, 16)
        bak_layout.setSpacing(10)
        bak_btn_row = QHBoxLayout()
        self.bak_create_btn = QPushButton("Backup erstellen…")
        self.bak_create_btn.clicked.connect(self._run_backup)
        self.bak_restore_btn = QPushButton("Wiederherstellen…")
        self.bak_restore_btn.clicked.connect(self._run_restore_backup)
        self.dcim_import_btn = QPushButton("Fotos importieren (DCIM)…")
        self.dcim_import_btn.clicked.connect(self._run_dcim_import)
        bak_btn_row.addWidget(self.bak_create_btn)
        bak_btn_row.addWidget(self.bak_restore_btn)
        bak_btn_row.addWidget(self.dcim_import_btn)
        bak_btn_row.addStretch()
        bak_layout.addLayout(bak_btn_row)

        bak_layout.addWidget(QLabel("Verlauf"))
        self.logs_list = QListWidget()
        bak_layout.addWidget(self.logs_list, 1)
        self.tabs.addTab(bak_tab, "Backups && Fotos")

        # Untere Aktionszeile
        bottom_row = QHBoxLayout()
        self.sync_status_lbl = QLabel("Bereit")
        self.sync_status_lbl.setStyleSheet("color: #6e6e73; font-size: 12px;")
        self.save_profile_btn = QPushButton("Anwenden")
        self.save_profile_btn.clicked.connect(self.save_current_profile)
        bottom_row.addWidget(self.sync_status_lbl, 1)
        bottom_row.addWidget(self.save_profile_btn)
        root.addLayout(bottom_row)

    def load_device(self, device: AppleDevice) -> None:
        self._device = device
        profile = self.db.get_or_create_device_profile(
            device.udid,
            device.name,
            device.device_class,
            device.model_name,
            device.product_version,
        )

        self.dev_icon_lbl.setPixmap(make_device_hero_pixmap(device.device_class, 48))
        self.dev_title_lbl.setText(device.name)
        meta_parts = [p for p in (device.model_name, f"iOS {device.product_version}" if device.product_version else "") if p]
        self.dev_meta_lbl.setText(" · ".join(meta_parts) if meta_parts else device.udid)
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
            free_gb = device.free_bytes / (1024**3)
            tot_gb = device.total_bytes / (1024**3)
            self.capacity_bar.setValue(pct)
            self.capacity_lbl.setText(f"{free_gb:.1f} GB frei von {tot_gb:.1f} GB ({pct}% belegt)")
        else:
            self.capacity_bar.setValue(0)
            self.capacity_lbl.setText("Speicher nicht verfügbar")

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
            tag = " [Smart]" if pl.get("is_smart") else ""
            item = QListWidgetItem(f"{pl['name']}{tag}  ({pl['track_count']})")
            item.setData(Qt.ItemDataRole.UserRole, int(pl["id"]))
            item.setCheckState(Qt.CheckState.Checked if int(pl["id"]) in sel_pls else Qt.CheckState.Unchecked)
            self.playlist_list.addItem(item)

        sel_pods = set(json.loads(profile.get("selected_podcasts_json") or "[]"))
        self.podcasts_list.clear()
        for pod in self.db.list_podcasts():
            item = QListWidgetItem(f"{pod['title']}  ({pod['downloaded_count'] or 0} geladen)")
            item.setData(Qt.ItemDataRole.UserRole, int(pod["id"]))
            item.setCheckState(Qt.CheckState.Checked if int(pod["id"]) in sel_pods else Qt.CheckState.Unchecked)
            self.podcasts_list.addItem(item)

        self._reload_logs()

    def _reload_logs(self) -> None:
        self.logs_list.clear()
        if not self._device:
            return
        for log in self.db.list_sync_logs(self._device.udid):
            status_tag = "OK" if log["status"] == "success" else "Fehler"
            self.logs_list.addItem(f"[{status_tag}] {log['finished_at'][:16]} — {log['summary']}")

    def save_current_profile(self) -> None:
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
        self.sync_status_lbl.setText("Gespeichert")

    def trigger_sync(self) -> None:
        if not self._device:
            return
        self.save_current_profile()
        self.sync_now_btn.setEnabled(False)
        self.sync_status_lbl.setText(f"Synchronisiere {self._device.name}…")
        self._worker = DeviceSyncWorker(self.sync_mgr, self._device)
        self._worker.progress.connect(
            lambda cur, tot, lbl: self.sync_status_lbl.setText(f"{cur}/{tot}: {lbl}")
        )
        self._worker.finished_ok.connect(self._on_sync_done)
        self._worker.failed.connect(self._on_sync_failed)
        self._worker.start()

    def _on_sync_done(self, res: dict[str, Any]) -> None:
        self.sync_now_btn.setEnabled(True)
        self.sync_status_lbl.setText(res["summary"])
        self._reload_logs()
        self.sync_completed.emit(res["summary"])

    def _on_sync_failed(self, err: str) -> None:
        self.sync_now_btn.setEnabled(True)
        self.sync_status_lbl.setText(f"Fehler: {err}")
        self._reload_logs()
        QMessageBox.warning(self, "Synchronisierung fehlgeschlagen", err)

    def _pair_device(self) -> None:
        if not self._device:
            return
        _ok, msg = self.sync_mgr.pair_ios_device(self._device.udid)
        QMessageBox.information(self, "Gerät koppeln", msg)

    def _run_backup(self) -> None:
        if not self._device:
            return
        dest = QFileDialog.getExistingDirectory(self, "Backup-Ordner wählen", str(Path.home()))
        if not dest:
            return
        ok, msg = self.sync_mgr.create_ios_backup(self._device.udid, dest)
        if ok:
            QMessageBox.information(self, "Backup", msg)
        else:
            QMessageBox.warning(self, "Backup fehlgeschlagen", msg)

    def _run_restore_backup(self) -> None:
        if not self._device:
            return
        src = QFileDialog.getExistingDirectory(self, "Backup-Ordner zur Wiederherstellung wählen", str(Path.home()))
        if not src:
            return
        ans = QMessageBox.question(
            self,
            "Backup wiederherstellen",
            f"Backup aus '{src}' auf '{self._device.name}' wiederherstellen?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        ok, msg = self.sync_mgr.restore_ios_backup(self._device.udid, src)
        if ok:
            QMessageBox.information(self, "Wiederherstellung", msg)
        else:
            QMessageBox.warning(self, "Fehler", msg)

    def _run_dcim_import(self) -> None:
        if not self._device:
            return
        dest = QFileDialog.getExistingDirectory(self, "Zielordner für Fotos wählen", str(Path.home() / "Bilder"))
        if not dest:
            return
        ok, _count, msg = self.sync_mgr.import_dcim_photos(self._device, dest)
        if ok:
            self.sync_status_lbl.setText(msg)
            QMessageBox.information(self, "Fotos importiert", msg)
        else:
            QMessageBox.warning(self, "Import fehlgeschlagen", msg)
