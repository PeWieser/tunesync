"""iTunes-inspirierte Geräte-Ansicht für Apple-Geräte (iPhone, iPad & klassische iPods) mit Tabs:
Übersicht, Musik-Sync, Podcasts-Sync und Sync-Protokoll / Backups."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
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
    """Geräte-Konfigurationsseite exakt nach dem Vorbild der iTunes-Geräteübersicht."""

    sync_completed = pyqtSignal(str)

    def __init__(self, db: Database, sync_mgr: AppleDeviceManager, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.db = db
        self.sync_mgr = sync_mgr
        self._device: Optional[AppleDevice] = None
        self._worker: Optional[DeviceSyncWorker] = None

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(12)

        # --- Obere Geräte-Header-Karte ---
        header_card = QFrame()
        header_card.setObjectName("Card")
        hc_layout = QHBoxLayout(header_card)
        hc_layout.setContentsMargins(18, 14, 18, 14)

        icon_lbl = QLabel("📱")
        icon_lbl.setStyleSheet("font-size: 40px;")
        hc_layout.addWidget(icon_lbl)

        info_col = QVBoxLayout()
        title_row = QHBoxLayout()
        self.dev_title_lbl = QLabel("Kein Apple-Gerät ausgewählt")
        self.dev_title_lbl.setStyleSheet("font-size: 18px; font-weight: 700; color: #1d1d1f;")
        self.battery_badge_lbl = QLabel("Akku: n/v")
        self.battery_badge_lbl.setStyleSheet(
            "background: #e8f5e9; color: #1b5e20; border: 1px solid #a5d6a7; "
            "border-radius: 11px; padding: 3px 10px; font-size: 12px; font-weight: 600;"
        )
        title_row.addWidget(self.dev_title_lbl)
        title_row.addSpacing(8)
        title_row.addWidget(self.battery_badge_lbl)
        title_row.addStretch()

        self.dev_meta_lbl = QLabel("Bitte iPhone/iPad per USB anschließen oder klassischen iPod einstecken.")
        self.dev_meta_lbl.setStyleSheet("color: #6e6e73; font-size: 12px;")
        info_col.addLayout(title_row)
        info_col.addWidget(self.dev_meta_lbl)

        bars_row = QHBoxLayout()
        self.capacity_bar = QProgressBar()
        self.capacity_bar.setMaximumHeight(10)
        self.capacity_bar.setRange(0, 100)
        self.capacity_bar.setValue(0)
        self.capacity_bar.setTextVisible(False)

        self.battery_bar = QProgressBar()
        self.battery_bar.setMaximumHeight(10)
        self.battery_bar.setFixedWidth(160)
        self.battery_bar.setRange(0, 100)
        self.battery_bar.setValue(0)
        self.battery_bar.setTextVisible(False)
        self.battery_bar.setStyleSheet(
            "QProgressBar { background: #e5e5ea; border-radius: 5px; } "
            "QProgressBar::chunk { background: #34c759; border-radius: 5px; }"
        )
        bars_row.addWidget(self.capacity_bar, 1)
        bars_row.addSpacing(10)
        bars_row.addWidget(self.battery_bar)

        self.capacity_lbl = QLabel("Kapazität wird nach USB-Freigabe angezeigt")
        self.capacity_lbl.setStyleSheet("color: #515154; font-size: 11px;")
        info_col.addLayout(bars_row)
        info_col.addWidget(self.capacity_lbl)
        hc_layout.addLayout(info_col, 1)

        btn_col = QVBoxLayout()
        self.sync_now_btn = QPushButton("Jetzt synchronisieren")
        self.sync_now_btn.setObjectName("PrimaryBtn")
        self.sync_now_btn.clicked.connect(self.trigger_sync)
        self.pair_btn = QPushButton("Koppeln (Trust)")
        self.pair_btn.clicked.connect(self._pair_device)
        btn_col.addWidget(self.sync_now_btn)
        btn_col.addWidget(self.pair_btn)
        hc_layout.addLayout(btn_col)
        root.addWidget(header_card)

        # --- iTunes-typische Einstellungs-Tabs: Übersicht | Musik | Podcasts | Backups & Diagnose ---
        self.tabs = QTabWidget()
        root.addWidget(self.tabs, 1)

        # Tab 1: Übersicht
        ov_tab = QWidget()
        ov_layout = QVBoxLayout(ov_tab)
        ov_layout.setSpacing(10)
        self.auto_sync_chk = QCheckBox("Automatisch synchronisieren, wenn dieses Apple-Gerät verbunden ist (wie in iTunes)")
        self.auto_sync_chk.setChecked(True)
        ov_layout.addWidget(self.auto_sync_chk)

        self.two_way_sync_chk = QCheckBox(
            "🔄 Zwei-Wege-Status-Sync aktivieren: Gehört-Status, Fortschritt, Zähler && Wertungen vom Gerät zurück nach TuneSync übernehmen"
        )
        self.two_way_sync_chk.setChecked(True)
        self.two_way_sync_chk.setStyleSheet("font-weight: 600; color: #0055b3;")
        ov_layout.addWidget(self.two_way_sync_chk)

        conv_row = QHBoxLayout()
        self.transcode_chk = QCheckBox(
            "On-the-fly Audio-Konvertierung (FLAC / OGG / WAV → MP3 via FFmpeg für maximale iPod/iOS-Kompatibilität)"
        )
        self.transcode_bitrate_combo = QComboBox()
        self.transcode_bitrate_combo.addItem("128 kbps", 128)
        self.transcode_bitrate_combo.addItem("192 kbps (Standard)", 192)
        self.transcode_bitrate_combo.addItem("256 kbps (Hoch)", 256)
        self.transcode_bitrate_combo.addItem("320 kbps (Maximal)", 320)
        self.transcode_bitrate_combo.setCurrentIndex(1)
        conv_row.addWidget(self.transcode_chk, 1)
        conv_row.addWidget(self.transcode_bitrate_combo)
        ov_layout.addLayout(conv_row)

        app_row = QHBoxLayout()
        app_row.addWidget(QLabel("<b>Ziel-App auf iPhone/iPad (AFC Dateifreigabe ohne Jailbreak):</b>"))
        self.target_app_combo = QComboBox()
        for bid, label in KNOWN_IOS_MEDIA_APPS.items():
            self.target_app_combo.addItem(f"{label} [{bid}]", bid)
        app_row.addWidget(self.target_app_combo, 1)
        ov_layout.addLayout(app_row)

        explain = QLabel(
            "Hinweis zur Apple-Architektur & Zwei-Wege-Sync unter Linux:\n"
            "• Klassische iPods (Classic, Nano, Mini) lesen/schreiben Zähler, Sterne & Podcast-Positionen direkt über libgpod.\n"
            "• Moderne iPhones & iPads synchronisieren über VLC / foobar2000 / BookPlayer. Beim Zwei-Wege-Sync wertet TuneSync "
            "die App-Datenbank (z. B. VLC MediaLibrary.sqlite / .tunesync_state.json) aus UND markiert auf dem iPhone gelöschte "
            "Podcast-Folgen automatisch in TuneSync als 'Gespielt'."
        )
        explain.setWordWrap(True)
        explain.setStyleSheet("background: #f2f4f8; padding: 10px; border-radius: 6px; color: #3a3a3c;")
        ov_layout.addWidget(explain)

        deps = self.sync_mgr.check_system_dependencies()
        dep_parts = [f"{'✅' if ok else '⚪'} {name}" for name, ok in deps.items()]
        self.deps_lbl = QLabel("Erkannte Linux-Treiberwerkzeuge:  " + "   ".join(dep_parts))
        self.deps_lbl.setWordWrap(True)
        ov_layout.addWidget(self.deps_lbl)
        ov_layout.addStretch()
        self.tabs.addTab(ov_tab, "Übersicht")

        # Tab 2: Musik-Synchronisierung
        mus_tab = QWidget()
        mus_layout = QVBoxLayout(mus_tab)
        self.sync_music_chk = QCheckBox("Musik auf dieses Gerät synchronisieren")
        self.sync_music_chk.setChecked(True)
        mus_layout.addWidget(self.sync_music_chk)

        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Umfang:"))
        self.music_mode_combo = QComboBox()
        self.music_mode_combo.addItem("Die ganze Musikmediathek (inkl. aller Wiedergabelisten)", "all")
        self.music_mode_combo.addItem("Nur markierte Titel (Häkchen in der Mediathek)", "checked")
        self.music_mode_combo.addItem("Ausgewählte Wiedergabelisten", "selected_playlists")
        mode_row.addWidget(self.music_mode_combo, 1)
        mus_layout.addLayout(mode_row)

        mus_layout.addWidget(QLabel("Wiedergabelisten auswählen (bei Modus 'Ausgewählte Wiedergabelisten'):"))
        self.playlist_list = QListWidget()
        mus_layout.addWidget(self.playlist_list, 1)
        self.tabs.addTab(mus_tab, "Musik")

        # Tab 3: Podcasts-Synchronisierung (wie iTunes!)
        pod_tab = QWidget()
        pod_layout = QVBoxLayout(pod_tab)
        self.sync_podcasts_chk = QCheckBox("Podcasts automatisch synchronisieren")
        self.sync_podcasts_chk.setChecked(True)
        pod_layout.addWidget(self.sync_podcasts_chk)

        pmode_row = QHBoxLayout()
        pmode_row.addWidget(QLabel("Automatisch einbeziehen:"))
        self.podcast_mode_combo = QComboBox()
        self.podcast_mode_combo.addItem("Alle ungespielten Folgen", "unplayed")
        self.podcast_mode_combo.addItem("Die 10 neuesten Folgen (über alle Podcasts)", "global_last_10")
        self.podcast_mode_combo.addItem("Die 20 neuesten Folgen (über alle Podcasts)", "global_last_20")
        self.podcast_mode_combo.addItem("Die 10 neuesten Folgen pro Podcast", "last_10")
        self.podcast_mode_combo.addItem("Die 5 neuesten Folgen pro Podcast", "last_5")
        self.podcast_mode_combo.addItem("Die 3 neuesten Folgen pro Podcast", "last_3")
        self.podcast_mode_combo.addItem("Die neuesten Folgen pro Podcast (1 je Podcast)", "last_1")
        self.podcast_mode_combo.addItem("Die 10 neuesten ungespielten Folgen pro Podcast", "last_unplayed_10")
        self.podcast_mode_combo.addItem("Die 5 neuesten ungespielten Folgen pro Podcast", "last_unplayed_5")
        self.podcast_mode_combo.addItem("Alle heruntergeladenen Folgen (Alles synchronisieren)", "all_downloaded")
        pmode_row.addWidget(self.podcast_mode_combo, 1)
        pod_layout.addLayout(pmode_row)

        self.remove_played_on_sync_chk = QCheckBox(
            "Bereits gehörte Podcast-Folgen beim nächsten Sync automatisch vom Apple-Gerät entfernen"
        )
        self.remove_played_on_sync_chk.setChecked(True)
        pod_layout.addWidget(self.remove_played_on_sync_chk)

        pod_layout.addWidget(QLabel("Podcasts für die Synchronisierung (leer gelassen = alle abonnierten Podcasts):"))
        self.podcasts_list = QListWidget()
        pod_layout.addWidget(self.podcasts_list, 1)
        self.tabs.addTab(pod_tab, "Podcasts")

        # Tab 4: Lokale Backups, Wiederherstellung, DCIM-Fotos & Sync-Historie
        bak_tab = QWidget()
        bak_layout = QVBoxLayout(bak_tab)
        bak_btn_row = QHBoxLayout()
        self.bak_create_btn = QPushButton("💾 Backup erstellen (idevicebackup2)…")
        self.bak_create_btn.clicked.connect(self._run_backup)
        self.bak_restore_btn = QPushButton("♻️ Backup wiederherstellen…")
        self.bak_restore_btn.clicked.connect(self._run_restore_backup)
        self.dcim_import_btn = QPushButton("📷 Kamera-Fotos && Videos importieren (DCIM)…")
        self.dcim_import_btn.clicked.connect(self._run_dcim_import)
        bak_btn_row.addWidget(self.bak_create_btn)
        bak_btn_row.addWidget(self.bak_restore_btn)
        bak_btn_row.addWidget(self.dcim_import_btn)
        bak_btn_row.addStretch()
        bak_layout.addLayout(bak_btn_row)
        bak_layout.addWidget(QLabel("Letzte Synchronisierungen (inkl. Zwei-Wege-Status-Rückmeldungen):"))
        self.logs_list = QListWidget()
        bak_layout.addWidget(self.logs_list, 1)
        self.tabs.addTab(bak_tab, "Backups, Fotos && Verlauf")

        # Untere Aktionszeile ("Anwenden" wie in iTunes rechts unten)
        bottom_row = QHBoxLayout()
        self.sync_status_lbl = QLabel("Bereit.")
        self.save_profile_btn = QPushButton("Einstellungen anwenden")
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

        ver_txt = f" • iOS {device.product_version}" if device.product_version else ""
        self.dev_title_lbl.setText(f"{device.name}  ({device.model_name})")
        self.dev_meta_lbl.setText(f"Kennung: {device.udid}{ver_txt}")
        self.battery_badge_lbl.setText(device.battery_status_label())

        if device.battery_percent >= 0:
            self.battery_bar.setVisible(True)
            self.battery_bar.setValue(device.battery_percent)
            if device.battery_percent <= 20 and not device.battery_charging:
                self.battery_badge_lbl.setStyleSheet(
                    "background: #ffebee; color: #b71c1c; border: 1px solid #ef9a9a; "
                    "border-radius: 11px; padding: 3px 10px; font-size: 12px; font-weight: 600;"
                )
            elif device.battery_charging or device.external_power_connected:
                self.battery_badge_lbl.setStyleSheet(
                    "background: #e3f2fd; color: #0d47a1; border: 1px solid #90caf9; "
                    "border-radius: 11px; padding: 3px 10px; font-size: 12px; font-weight: 600;"
                )
            else:
                self.battery_badge_lbl.setStyleSheet(
                    "background: #e8f5e9; color: #1b5e20; border: 1px solid #a5d6a7; "
                    "border-radius: 11px; padding: 3px 10px; font-size: 12px; font-weight: 600;"
                )
        else:
            self.battery_bar.setVisible(False)
            self.battery_badge_lbl.setStyleSheet(
                "background: #f2f2f7; color: #636366; border: 1px solid #d1d1d6; "
                "border-radius: 11px; padding: 3px 10px; font-size: 12px;"
            )

        if device.total_bytes > 0:
            used = max(0, device.total_bytes - device.free_bytes)
            pct = int(round((used / device.total_bytes) * 100))
            free_gb = device.free_bytes / (1024**3)
            tot_gb = device.total_bytes / (1024**3)
            self.capacity_bar.setValue(pct)
            batt_extra = f"   |   {device.battery_status_label()}" if device.battery_percent >= 0 else ""
            self.capacity_lbl.setText(f"Speicher belegt: {pct}%  •  {free_gb:.1f} GB frei von {tot_gb:.1f} GB{batt_extra}")
        else:
            self.capacity_bar.setValue(0)
            self.capacity_lbl.setText("Kapazität wird nach USB-Freigabe angezeigt")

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

        # Playlists laden (inkl. Intelligenter Wiedergabelisten ⚡)
        sel_pls = set(json.loads(profile.get("selected_playlists_json") or "[]"))
        self.playlist_list.clear()
        for pl in self.db.list_playlists():
            prefix = "⚙️ " if pl.get("is_smart") else "🎵 "
            item = QListWidgetItem(f"{prefix}{pl['name']} ({pl['track_count']} Titel)")
            item.setData(Qt.ItemDataRole.UserRole, int(pl["id"]))
            item.setCheckState(Qt.CheckState.Checked if int(pl["id"]) in sel_pls else Qt.CheckState.Unchecked)
            self.playlist_list.addItem(item)

        # Podcasts laden
        sel_pods = set(json.loads(profile.get("selected_podcasts_json") or "[]"))
        self.podcasts_list.clear()
        for pod in self.db.list_podcasts():
            item = QListWidgetItem(f"{pod['title']} ({pod['downloaded_count'] or 0} lokal geladen)")
            item.setData(Qt.ItemDataRole.UserRole, int(pod["id"]))
            item.setCheckState(Qt.CheckState.Checked if int(pod["id"]) in sel_pods else Qt.CheckState.Unchecked)
            self.podcasts_list.addItem(item)

        self._reload_logs()

    def _reload_logs(self) -> None:
        self.logs_list.clear()
        if not self._device:
            return
        for log in self.db.list_sync_logs(self._device.udid):
            icon = "✅" if log["status"] == "success" else "⚠️"
            self.logs_list.addItem(f"{icon} [{log['finished_at']}] {log['summary']}")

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
        self.sync_status_lbl.setText("Sync-Einstellungen gespeichert.")

    def trigger_sync(self) -> None:
        if not self._device:
            return
        self.save_current_profile()
        self.sync_now_btn.setEnabled(False)
        self.sync_status_lbl.setText(f"Synchronisiere mit {self._device.name}...")
        self._worker = DeviceSyncWorker(self.sync_mgr, self._device)
        self._worker.progress.connect(
            lambda cur, tot, lbl: self.sync_status_lbl.setText(f"Synchronisiere ({cur}/{tot}): {lbl}")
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
        self.sync_status_lbl.setText(f"Sync fehlgeschlagen: {err}")
        self._reload_logs()
        QMessageBox.warning(self, "Synchronisierungs-Fehler", err)

    def _pair_device(self) -> None:
        if not self._device:
            return
        ok, msg = self.sync_mgr.pair_ios_device(self._device.udid)
        QMessageBox.information(self, "Apple-Gerät koppeln", msg)

    def _run_backup(self) -> None:
        if not self._device:
            return
        dest = QFileDialog.getExistingDirectory(self, "Zielordner für iOS-Backup auswählen", str(Path.home()))
        if not dest:
            return
        ok, msg = self.sync_mgr.create_ios_backup(self._device.udid, dest)
        if ok:
            QMessageBox.information(self, "Backup abgeschlossen", msg)
        else:
            QMessageBox.warning(self, "Backup fehlgeschlagen", msg)

    def _run_restore_backup(self) -> None:
        if not self._device:
            return
        src = QFileDialog.getExistingDirectory(self, "Vorhandenen iOS-Backup-Ordner zur Wiederherstellung auswählen", str(Path.home()))
        if not src:
            return
        ans = QMessageBox.question(
            self,
            "Backup wiederherstellen",
            f"Möchtest du das Backup aus '{src}' wirklich auf '{self._device.name}' wiederherstellen?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        ok, msg = self.sync_mgr.restore_ios_backup(self._device.udid, src)
        if ok:
            QMessageBox.information(self, "Backup wiederhergestellt", msg)
        else:
            QMessageBox.warning(self, "Wiederherstellung fehlgeschlagen", msg)

    def _run_dcim_import(self) -> None:
        if not self._device:
            return
        dest = QFileDialog.getExistingDirectory(self, "Zielordner für Kamera-Fotos & Videos (DCIM) auswählen", str(Path.home() / "Bilder"))
        if not dest:
            return
        ok, count, msg = self.sync_mgr.import_dcim_photos(self._device, dest)
        if ok:
            self.sync_status_lbl.setText(msg)
            QMessageBox.information(self, "DCIM Foto-/Video-Import", msg)
        else:
            QMessageBox.warning(self, "DCIM-Import fehlgeschlagen", msg)
