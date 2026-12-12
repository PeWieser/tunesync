"""Originale iTunes-Geräteansicht (zweisprachig DE/EN):
- Obere iTunes-Geräteleiste mit kleinem Geräte-Icon, Namen, Akku-Status und 'Fertig / Done'
- Authentischer Summary-Screen mit 3 klassischen iTunes-Sektionen:
  1. Geräte-Karte (große iPhone/iPod-Illustration, Kapazität, iOS-Version, Seriennummer + 'Nach Update suchen' / 'Koppeln')
  2. Backups-Karte (Links: 'Automatisch sichern -> Dieser Computer / Verschlüsseln', Rechts: 'Jetzt sichern' / 'Backup wiederherstellen…' / 'Fotos importieren')
  3. Optionen-Karte (Automatischer USB-Sync, Zwei-Wege-Status, Audio-Transkodierung, Ziel-App)
- Gleichberechtigte Medien-Reiter: Übersicht | Musik | Filme & Videos | Hörbücher | Podcasts | Verlauf
- Untere mehrfarbige iTunes-Kapazitätsleiste (Audio · Filme & TV · Podcasts · Bücher · Fotos · Andere · Frei) + 'Anwenden' & 'Synchronisieren'."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from PyQt6.QtCore import QRectF, QSize, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen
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
    QPushButton,
    QScrollArea,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.apple_sync import KNOWN_IOS_MEDIA_APPS, AppleDevice, AppleDeviceManager
from ..core.database import Database
from ..core.i18n import tr
from .icons import (
    make_device_hero_pixmap,
    make_glyph_icon,
    make_itunes_device_illustration,
)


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
                progress_cb=lambda c, t, lbl: self.progress.emit(c, t, lbl),
            )
            self.finished_ok.emit(res)
        except Exception as exc:
            self.failed.emit(str(exc))


class SegmentedCapacityBar(QWidget):
    """Zeichnet den originalen mehrfarbigen iTunes-Kapazitätsbalken inkl. Legende."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._segments: list[tuple[str, float, str]] = []
        self._total_gb: float = 1.0
        self.setFixedHeight(44)

    def set_breakdown(self, segments: list[tuple[str, float, str]], total_gb: float) -> None:
        self._segments = segments
        self._total_gb = max(1.0, total_gb)
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = float(self.width())
        bar_h = 13.0
        bar_rect = QRectF(0.5, 2.0, max(20.0, w - 1.0), bar_h)

        # Abgerundeter Clip-Pfad für nahtlose Farbsegmente wie in iTunes 12
        clip_path = QPainterPath()
        clip_path.addRoundedRect(bar_rect, 5.5, 5.5)
        p.save()
        p.setClipPath(clip_path)

        p.fillRect(bar_rect, QColor("#e5e5ec"))
        cur_x = bar_rect.left()
        usable_w = bar_rect.width()
        for _label, gb_val, hex_col in self._segments:
            if gb_val <= 0:
                continue
            seg_w = (gb_val / self._total_gb) * usable_w
            if seg_w < 1.5:
                seg_w = 1.5
            p.fillRect(QRectF(cur_x, bar_rect.top(), seg_w + 0.6, bar_h), QColor(hex_col))
            cur_x += seg_w
        p.restore()

        p.setPen(QPen(QColor("#c8c8d4"), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(bar_rect, 5.5, 5.5)

        # Farbige Legenden-Punkte unter dem Balken
        dot_y = 24.0
        lx = 2.0
        font = p.font()
        font.setPointSize(9)
        p.setFont(font)
        fm = p.fontMetrics()

        for label, gb_val, hex_col in self._segments:
            txt = f"{label} ({gb_val:.1f} GB)" if gb_val >= 0.1 else label
            tw = fm.horizontalAdvance(txt)
            if lx + 14 + tw > w:
                break
            p.setPen(QPen(QColor("#b8b8c4"), 0.7))
            p.setBrush(QColor(hex_col))
            p.drawEllipse(QRectF(lx, dot_y + 2.0, 8.5, 8.5))
            p.setPen(QColor("#3a3a3c"))
            p.drawText(QRectF(lx + 12.5, dot_y - 1.0, tw + 6.0, 15.0), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, txt)
            lx += 12.5 + tw + 16.0

        p.end()


class DeviceSummaryPanel(QWidget):
    """Originale iTunes-Gerätekonfiguration (Summary + Medien-Tabs + Kapazitätsleiste unten)."""

    sync_completed = pyqtSignal(str)
    done_requested = pyqtSignal()

    @staticmethod
    def _new_state_badge(parent: QWidget) -> QLabel:
        label = QLabel(parent)
        label.setObjectName("ToggleState")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setMinimumWidth(42)
        return label

    def _set_state_badge(self, label: QLabel, enabled: bool) -> None:
        label.setText(tr("state.on" if enabled else "state.off"))
        label.setProperty("toggleState", "on" if enabled else "off")
        label.style().unpolish(label)
        label.style().polish(label)

    def __init__(self, db: Database, sync_mgr: AppleDeviceManager, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.db = db
        self.sync_mgr = sync_mgr
        self._device: Optional[AppleDevice] = None
        self._worker: Optional[DeviceSyncWorker] = None
        self._loading_device = False
        self._device_warning_active = False

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ================= 1. Obere iTunes-Geräteleiste =================
        sub_bar = QFrame(self)
        sub_bar.setObjectName("ItunesDeviceSubBar")
        sub_lay = QHBoxLayout(sub_bar)
        sub_lay.setContentsMargins(16, 7, 16, 7)
        sub_lay.setSpacing(10)

        self.mini_dev_ico = QLabel(sub_bar)
        self.mini_dev_ico.setFixedSize(24, 24)
        self.mini_dev_ico.setPixmap(make_device_hero_pixmap("ios_modern", 24))
        sub_lay.addWidget(self.mini_dev_ico)

        self.sub_dev_name_lbl = QLabel("iPhone", sub_bar)
        self.sub_dev_name_lbl.setStyleSheet("font-weight: 700; font-size: 13px; color: #1d1d1f;")
        sub_lay.addWidget(self.sub_dev_name_lbl)

        self.battery_badge_lbl = QLabel("—", sub_bar)
        self.battery_badge_lbl.setStyleSheet(
            "background: #e3f2e7; color: #1b5e20; border-radius: 9px; padding: 2px 9px; font-size: 11px; font-weight: 600;"
        )
        sub_lay.addWidget(self.battery_badge_lbl)
        sub_lay.addStretch()

        self.eject_done_btn = QPushButton(sub_bar)
        self.eject_done_btn.setObjectName("PrimaryBtn")
        self.eject_done_btn.clicked.connect(self.done_requested.emit)
        sub_lay.addWidget(self.eject_done_btn)
        root.addWidget(sub_bar)

        # ================= 2. Mittlerer Arbeitsbereich (Tabs) =================
        center_wrap = QWidget(self)
        center_lay = QVBoxLayout(center_wrap)
        center_lay.setContentsMargins(18, 12, 18, 10)
        center_lay.setSpacing(10)

        self.tabs = QTabWidget(center_wrap)
        self.tabs.setIconSize(QSize(16, 16))
        center_lay.addWidget(self.tabs, 1)

        # ---------- Tab 0: Originale iTunes-"Übersicht / Summary"-Seite ----------
        ov_scroll = QScrollArea()
        ov_scroll.setWidgetResizable(True)
        ov_scroll.setFrameShape(QFrame.Shape.NoFrame)
        ov_scroll.setStyleSheet("QScrollArea { background: transparent; border: none; }")

        ov_tab = QWidget()
        ov_tab.setStyleSheet("background: #ffffff;")
        ov_layout = QVBoxLayout(ov_tab)
        ov_layout.setContentsMargins(18, 16, 18, 16)
        ov_layout.setSpacing(12)

        # Sektion A: iPhone / iPod Hero-Box (Links: Gerät + Details | Rechts: Version + Buttons)
        hero_card = QFrame(ov_tab)
        hero_card.setObjectName("Card")
        hero_lay = QHBoxLayout(hero_card)
        hero_lay.setContentsMargins(20, 14, 20, 14)
        hero_lay.setSpacing(18)

        self.dev_icon_lbl = QLabel(hero_card)
        self.dev_icon_lbl.setFixedSize(78, 122)
        self.dev_icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.dev_icon_lbl.setPixmap(make_itunes_device_illustration("ios_modern", 78, 122))
        hero_lay.addWidget(self.dev_icon_lbl)

        left_specs = QVBoxLayout()
        left_specs.setSpacing(4)
        self.dev_title_lbl = QLabel("iPhone", hero_card)
        self.dev_title_lbl.setStyleSheet("font-size: 18px; font-weight: 700; color: #1d1d1f;")
        self.dev_model_lbl = QLabel("", hero_card)
        self.dev_model_lbl.setStyleSheet("color: #3a3a3c; font-size: 12px; font-weight: 600;")
        self.dev_cap_spec_lbl = QLabel("", hero_card)
        self.dev_cap_spec_lbl.setStyleSheet("color: #545458; font-size: 12px;")
        self.dev_serial_lbl = QLabel("", hero_card)
        self.dev_serial_lbl.setStyleSheet("color: #545458; font-size: 12px;")
        left_specs.addStretch()
        left_specs.addWidget(self.dev_title_lbl)
        left_specs.addWidget(self.dev_model_lbl)
        left_specs.addWidget(self.dev_cap_spec_lbl)
        left_specs.addWidget(self.dev_serial_lbl)
        left_specs.addStretch()
        hero_lay.addLayout(left_specs, 1)

        v_div1 = QFrame(hero_card)
        v_div1.setFrameShape(QFrame.Shape.VLine)
        v_div1.setStyleSheet("color: #e4e4ec;")
        hero_lay.addWidget(v_div1)

        right_sw = QVBoxLayout()
        right_sw.setSpacing(8)
        self.dev_meta_lbl = QLabel("", hero_card)
        self.dev_meta_lbl.setWordWrap(True)
        self.dev_meta_lbl.setStyleSheet("color: #3a3a3c; font-size: 12px;")

        sw_btn_row = QHBoxLayout()
        sw_btn_row.setSpacing(8)
        self.check_update_btn = QPushButton(hero_card)
        self.check_update_btn.clicked.connect(self._show_software_status)

        self.pair_btn = QPushButton(hero_card)
        self.pair_btn.setIcon(make_glyph_icon("link", "#3a3a3c", 16))
        self.pair_btn.setIconSize(QSize(16, 16))
        self.pair_btn.clicked.connect(self._pair_device)

        sw_btn_row.addWidget(self.check_update_btn)
        sw_btn_row.addWidget(self.pair_btn)
        sw_btn_row.addStretch()

        right_sw.addStretch()
        right_sw.addWidget(self.dev_meta_lbl)
        right_sw.addLayout(sw_btn_row)
        right_sw.addStretch()
        hero_lay.addLayout(right_sw, 1)
        ov_layout.addWidget(hero_card)

        # Sektion B: Originale iTunes-"Backups"-Box (2 Spalten: Automatisch sichern | Manuell sichern & wiederherstellen)
        backups_card = QFrame(ov_tab)
        backups_card.setObjectName("Card")
        bk_outer = QVBoxLayout(backups_card)
        bk_outer.setContentsMargins(18, 12, 18, 12)
        bk_outer.setSpacing(8)

        self.backups_hdr_lbl = QLabel(backups_card)
        self.backups_hdr_lbl.setStyleSheet("font-weight: 700; font-size: 13px; color: #1d1d1f;")
        bk_outer.addWidget(self.backups_hdr_lbl)

        bk_cols = QHBoxLayout()
        bk_cols.setSpacing(18)

        bk_left = QVBoxLayout()
        bk_left.setSpacing(5)
        self.auto_bak_lbl = QLabel(backups_card)
        self.auto_bak_lbl.setStyleSheet("color: #545458; font-size: 11px; font-weight: 600;")
        self.backup_destination_lbl = QLabel(backups_card)
        self.backup_destination_lbl.setWordWrap(True)
        self.chk_encrypt_backup = QCheckBox(backups_card)
        self.chk_encrypt_backup.setEnabled(False)
        self.chk_encrypt_backup.setToolTip(tr("dev.backup_encrypt_unsupported"))
        bk_left.addWidget(self.auto_bak_lbl)
        bk_left.addWidget(self.backup_destination_lbl)
        bk_left.addWidget(self.chk_encrypt_backup)
        bk_left.addStretch()
        bk_cols.addLayout(bk_left, 1)

        v_div2 = QFrame(backups_card)
        v_div2.setFrameShape(QFrame.Shape.VLine)
        v_div2.setStyleSheet("color: #e4e4ec;")
        bk_cols.addWidget(v_div2)

        bk_right = QVBoxLayout()
        bk_right.setSpacing(7)
        bk_btn_row = QHBoxLayout()
        bk_btn_row.setSpacing(8)
        self.bak_create_btn = QPushButton(backups_card)
        self.bak_create_btn.clicked.connect(self._run_backup)
        self.bak_restore_btn = QPushButton(backups_card)
        self.bak_restore_btn.clicked.connect(self._run_restore_backup)
        self.dcim_import_btn = QPushButton(backups_card)
        self.dcim_import_btn.setObjectName("IconBtn")
        self.dcim_import_btn.setIcon(make_glyph_icon("camera", "#3a3a3c", 16))
        self.dcim_import_btn.setIconSize(QSize(16, 16))
        self.dcim_import_btn.clicked.connect(self._run_dcim_import)

        bk_btn_row.addWidget(self.bak_create_btn)
        bk_btn_row.addWidget(self.bak_restore_btn)
        bk_btn_row.addWidget(self.dcim_import_btn)
        bk_btn_row.addStretch()

        self.latest_backup_lbl = QLabel(backups_card)
        self.latest_backup_lbl.setWordWrap(True)
        self.latest_backup_lbl.setStyleSheet("color: #545458; font-size: 11px;")
        self.backup_access_note_lbl = QLabel(backups_card)
        self.backup_access_note_lbl.setWordWrap(True)
        self.backup_access_note_lbl.setStyleSheet("color: #7a4d00; font-size: 11px;")
        bk_right.addLayout(bk_btn_row)
        bk_right.addWidget(self.latest_backup_lbl)
        bk_right.addWidget(self.backup_access_note_lbl)
        bk_right.addStretch()
        bk_cols.addLayout(bk_right, 1)

        bk_outer.addLayout(bk_cols)
        ov_layout.addWidget(backups_card)

        # Sektion C: Originale iTunes-"Optionen"-Box
        opts_card = QFrame(ov_tab)
        opts_card.setObjectName("Card")
        opt_lay = QVBoxLayout(opts_card)
        opt_lay.setContentsMargins(18, 12, 18, 12)
        opt_lay.setSpacing(7)

        self.options_hdr_lbl = QLabel(opts_card)
        self.options_hdr_lbl.setStyleSheet("font-weight: 700; font-size: 13px; color: #1d1d1f;")
        opt_lay.addWidget(self.options_hdr_lbl)

        auto_sync_row = QHBoxLayout()
        self.auto_sync_chk = QCheckBox(opts_card)
        self.auto_sync_chk.setChecked(True)
        self.auto_sync_state_lbl = self._new_state_badge(opts_card)
        auto_sync_row.addWidget(self.auto_sync_chk, 1)
        auto_sync_row.addWidget(self.auto_sync_state_lbl)
        opt_lay.addLayout(auto_sync_row)

        two_way_row = QHBoxLayout()
        self.two_way_sync_chk = QCheckBox(opts_card)
        self.two_way_sync_chk.setChecked(True)
        self.two_way_state_lbl = self._new_state_badge(opts_card)
        two_way_row.addWidget(self.two_way_sync_chk, 1)
        two_way_row.addWidget(self.two_way_state_lbl)
        opt_lay.addLayout(two_way_row)

        conv_row = QHBoxLayout()
        conv_row.setSpacing(8)
        self.transcode_chk = QCheckBox(opts_card)
        self.transcode_state_lbl = self._new_state_badge(opts_card)
        self.transcode_bitrate_combo = QComboBox(opts_card)
        for br in (128, 192, 256, 320):
            self.transcode_bitrate_combo.addItem(f"{br} kbps AAC/MP3", br)
        self.transcode_bitrate_combo.setCurrentIndex(1)
        conv_row.addWidget(self.transcode_chk, 1)
        conv_row.addWidget(self.transcode_state_lbl)
        conv_row.addWidget(self.transcode_bitrate_combo)
        opt_lay.addLayout(conv_row)

        app_row = QHBoxLayout()
        app_row.setSpacing(8)
        app_ico = QLabel(opts_card)
        app_ico.setPixmap(make_glyph_icon("iphone", "#545458", 15).pixmap(15, 15))
        self.target_app_lbl = QLabel(opts_card)
        self.target_app_lbl.setStyleSheet("color: #3a3a3c; font-size: 12px;")
        self.target_app_combo = QComboBox(opts_card)
        for bid, label in KNOWN_IOS_MEDIA_APPS.items():
            short_lbl = label.split(" (")[0]
            self.target_app_combo.addItem(short_lbl, bid)
        app_row.addWidget(app_ico)
        app_row.addWidget(self.target_app_lbl)
        app_row.addWidget(self.target_app_combo, 1)
        opt_lay.addLayout(app_row)

        ov_layout.addWidget(opts_card)
        ov_layout.addStretch()
        ov_scroll.setWidget(ov_tab)
        self.tabs.addTab(ov_scroll, make_glyph_icon("sliders", "#3a3a3c", 16), tr("dev.tab_overview"))

        # ---------- Tab 1: Musik ----------
        mus_tab = QWidget()
        mus_layout = QVBoxLayout(mus_tab)
        mus_layout.setContentsMargins(18, 14, 18, 14)
        mus_layout.setSpacing(10)
        top_mus = QHBoxLayout()
        self.sync_music_chk = QCheckBox()
        self.sync_music_chk.setChecked(True)
        self.sync_music_state_lbl = self._new_state_badge(mus_tab)
        self.music_mode_combo = QComboBox()
        top_mus.addWidget(self.sync_music_chk, 1)
        top_mus.addWidget(self.sync_music_state_lbl)
        top_mus.addWidget(self.music_mode_combo)
        mus_layout.addLayout(top_mus)
        self.playlist_list = QListWidget()
        self.playlist_list.setAlternatingRowColors(True)
        mus_layout.addWidget(self.playlist_list, 1)
        self.tabs.addTab(mus_tab, make_glyph_icon("music", "#3a3a3c", 16), tr("dev.tab_music"))

        # ---------- Tab 2: Filme & Videos ----------
        vid_tab = QWidget()
        vid_layout = QVBoxLayout(vid_tab)
        vid_layout.setContentsMargins(18, 14, 18, 14)
        vid_layout.setSpacing(10)
        top_vid = QHBoxLayout()
        self.sync_videos_chk = QCheckBox()
        self.sync_videos_chk.setChecked(True)
        self.sync_videos_state_lbl = self._new_state_badge(vid_tab)
        self.videos_mode_combo = QComboBox()
        top_vid.addWidget(self.sync_videos_chk, 1)
        top_vid.addWidget(self.sync_videos_state_lbl)
        top_vid.addWidget(self.videos_mode_combo)
        vid_layout.addLayout(top_vid)
        self.videos_list = QListWidget()
        self.videos_list.setAlternatingRowColors(True)
        self.videos_list.itemChanged.connect(self._on_track_checkbox_changed)
        vid_layout.addWidget(self.videos_list, 1)
        self.tabs.addTab(vid_tab, make_glyph_icon("video", "#3a3a3c", 16), tr("dev.tab_movies"))

        # ---------- Tab 3: Hörbücher ----------
        ab_tab = QWidget()
        ab_layout = QVBoxLayout(ab_tab)
        ab_layout.setContentsMargins(18, 14, 18, 14)
        ab_layout.setSpacing(10)
        top_ab = QHBoxLayout()
        self.sync_audiobooks_chk = QCheckBox()
        self.sync_audiobooks_chk.setChecked(True)
        self.sync_audiobooks_state_lbl = self._new_state_badge(ab_tab)
        self.audiobooks_mode_combo = QComboBox()
        top_ab.addWidget(self.sync_audiobooks_chk, 1)
        top_ab.addWidget(self.sync_audiobooks_state_lbl)
        top_ab.addWidget(self.audiobooks_mode_combo)
        ab_layout.addLayout(top_ab)
        self.audiobooks_list = QListWidget()
        self.audiobooks_list.setAlternatingRowColors(True)
        self.audiobooks_list.itemChanged.connect(self._on_track_checkbox_changed)
        ab_layout.addWidget(self.audiobooks_list, 1)
        self.tabs.addTab(ab_tab, make_glyph_icon("audiobook", "#3a3a3c", 16), tr("dev.tab_audiobooks"))

        # ---------- Tab 4: Podcasts ----------
        pod_tab = QWidget()
        pod_layout = QVBoxLayout(pod_tab)
        pod_layout.setContentsMargins(18, 14, 18, 14)
        pod_layout.setSpacing(10)
        top_pod = QHBoxLayout()
        self.sync_podcasts_chk = QCheckBox()
        self.sync_podcasts_chk.setChecked(True)
        self.sync_podcasts_state_lbl = self._new_state_badge(pod_tab)
        self.podcast_mode_combo = QComboBox()
        self.remove_played_on_sync_chk = QCheckBox()
        self.remove_played_on_sync_chk.setChecked(True)
        self.remove_played_state_lbl = self._new_state_badge(pod_tab)
        top_pod.addWidget(self.sync_podcasts_chk)
        top_pod.addWidget(self.sync_podcasts_state_lbl)
        top_pod.addWidget(self.podcast_mode_combo, 1)
        top_pod.addWidget(self.remove_played_on_sync_chk)
        top_pod.addWidget(self.remove_played_state_lbl)
        pod_layout.addLayout(top_pod)

        pod_selection_row = QHBoxLayout()
        self.all_podcasts_chk = QCheckBox()
        self.all_podcasts_chk.setChecked(True)
        self.all_podcasts_state_lbl = self._new_state_badge(pod_tab)
        self.pod_selection_hint_lbl = QLabel(pod_tab)
        self.pod_selection_hint_lbl.setStyleSheet("color: #545458; font-size: 11px;")
        pod_selection_row.addWidget(self.all_podcasts_chk)
        pod_selection_row.addWidget(self.all_podcasts_state_lbl)
        pod_selection_row.addWidget(self.pod_selection_hint_lbl, 1)
        pod_layout.addLayout(pod_selection_row)

        self.podcasts_list = QListWidget()
        self.podcasts_list.setAlternatingRowColors(True)
        pod_layout.addWidget(self.podcasts_list, 1)
        self.tabs.addTab(pod_tab, make_glyph_icon("podcast", "#3a3a3c", 16), tr("dev.tab_podcasts"))

        # ---------- Tab 5: Sync-Protokoll / System ----------
        log_tab = QWidget()
        log_layout = QVBoxLayout(log_tab)
        log_layout.setContentsMargins(18, 14, 18, 14)
        log_layout.setSpacing(10)
        self.logs_list = QListWidget()
        self.logs_list.setAlternatingRowColors(True)
        log_layout.addWidget(self.logs_list, 1)
        self.tabs.addTab(log_tab, make_glyph_icon("backup", "#3a3a3c", 16), tr("dev.tab_system"))

        root.addWidget(center_wrap, 1)

        # ================= 3. Untere originale iTunes-Kapazitätsleiste + Anwenden / Sync =================
        cap_footer = QFrame(self)
        cap_footer.setObjectName("ItunesCapacityBarFrame")
        cf_lay = QHBoxLayout(cap_footer)
        cf_lay.setContentsMargins(18, 10, 18, 10)
        cf_lay.setSpacing(16)

        cap_left = QVBoxLayout()
        cap_left.setSpacing(1)
        self.capacity_lbl = QLabel("—", cap_footer)
        self.capacity_lbl.setStyleSheet("font-weight: 700; font-size: 12px; color: #1d1d1f;")
        self.sync_status_lbl = QLabel("", cap_footer)
        self.sync_status_lbl.setStyleSheet("color: #545458; font-size: 11px;")
        cap_left.addWidget(self.capacity_lbl)
        cap_left.addWidget(self.sync_status_lbl)
        cf_lay.addLayout(cap_left)

        self.segmented_bar = SegmentedCapacityBar(cap_footer)
        cf_lay.addWidget(self.segmented_bar, 1)

        cf_btns = QHBoxLayout()
        cf_btns.setSpacing(8)
        self.apply_btn = QPushButton(cap_footer)
        self.apply_btn.clicked.connect(lambda: self.save_current_profile(silent=False))

        self.sync_now_btn = QPushButton(cap_footer)
        self.sync_now_btn.setObjectName("PrimaryBtn")
        self.sync_now_btn.setIcon(make_glyph_icon("sync", "#ffffff", 16))
        self.sync_now_btn.setIconSize(QSize(16, 16))
        self.sync_now_btn.clicked.connect(self.trigger_sync)

        cf_btns.addWidget(self.apply_btn)
        cf_btns.addWidget(self.sync_now_btn)
        cf_lay.addLayout(cf_btns)
        root.addWidget(cap_footer)

        self.retranslate_ui()

        for chk in (
            self.auto_sync_chk,
            self.two_way_sync_chk,
            self.transcode_chk,
            self.sync_music_chk,
            self.sync_videos_chk,
            self.sync_audiobooks_chk,
            self.sync_podcasts_chk,
            self.remove_played_on_sync_chk,
        ):
            chk.toggled.connect(self._auto_save_if_ready)
            chk.toggled.connect(self._update_sync_controls)
        self.all_podcasts_chk.toggled.connect(self._on_all_podcasts_toggled)
        for cmb in (
            self.transcode_bitrate_combo,
            self.target_app_combo,
            self.music_mode_combo,
            self.videos_mode_combo,
            self.audiobooks_mode_combo,
            self.podcast_mode_combo,
        ):
            cmb.currentIndexChanged.connect(self._auto_save_if_ready)
        self.playlist_list.itemChanged.connect(lambda _it: self._auto_save_if_ready())
        self.podcasts_list.itemChanged.connect(lambda _it: self._auto_save_if_ready())

    def retranslate_ui(self) -> None:
        self._loading_device = True
        try:
            self.eject_done_btn.setText(tr("dev.done"))
            self.check_update_btn.setText(tr("dev.software_status"))
            self.pair_btn.setText(tr("dev.pair"))
            self.pair_btn.setToolTip(tr("dev.pair"))
            self.apply_btn.setText(tr("dev.apply"))
            self.sync_now_btn.setText(tr("dev.sync"))
            self.sync_now_btn.setToolTip(tr("dev.sync_media_tooltip"))
            self.segmented_bar.setToolTip(tr("dev.capacity_estimate"))
            self.capacity_lbl.setToolTip(tr("dev.capacity_estimate"))

            for idx, key in enumerate(("dev.tab_overview", "dev.tab_music", "dev.tab_movies", "dev.tab_audiobooks", "dev.tab_podcasts", "dev.tab_system")):
                self.tabs.setTabText(idx, tr(key).replace("&", "&&"))
                self.tabs.setTabToolTip(idx, tr(key))

            self.backups_hdr_lbl.setText(tr("dev.backups_title"))
            self.auto_bak_lbl.setText(tr("dev.backup_destination"))
            self.backup_destination_lbl.setText(tr("dev.backup_local"))
            self.chk_encrypt_backup.setText(tr("dev.backup_encrypt_unsupported"))
            self.chk_encrypt_backup.setToolTip(tr("dev.backup_encrypt_unsupported"))
            self.bak_create_btn.setText(tr("dev.backup_create"))
            self.bak_restore_btn.setText(tr("dev.backup_restore"))
            self.dcim_import_btn.setToolTip(tr("dev.import_photos"))
            self.latest_backup_lbl.setText(tr("dev.latest_backup"))
            self.backup_access_note_lbl.setText(tr("dev.backup_access_note"))

            self.options_hdr_lbl.setText(tr("dev.options_title"))
            self.auto_sync_chk.setText(tr("dev.auto_sync"))
            self.two_way_sync_chk.setText(tr("dev.two_way"))
            self.transcode_chk.setText(tr("dev.transcode"))
            self.target_app_lbl.setText(tr("dev.target_app"))
            self.target_app_combo.setToolTip(tr("dev.target_app"))

            self.sync_music_chk.setText(tr("dev.sync_music"))
            self.sync_videos_chk.setText(tr("dev.sync_movies"))
            self.sync_audiobooks_chk.setText(tr("dev.sync_audiobooks"))
            self.sync_podcasts_chk.setText(tr("dev.sync_podcasts"))
            self.remove_played_on_sync_chk.setText(tr("dev.remove_played"))
            self.all_podcasts_chk.setText(tr("dev.pod_all_shows"))
            self.pod_selection_hint_lbl.setText(tr("dev.pod_selected_hint"))

            cur_mm = self.music_mode_combo.currentData() or "all"
            self.music_mode_combo.clear()
            self.music_mode_combo.addItem(tr("dev.mode_all"), "all")
            self.music_mode_combo.addItem(tr("dev.mode_checked"), "checked")
            self.music_mode_combo.addItem(tr("dev.mode_playlists"), "selected_playlists")
            idx = self.music_mode_combo.findData(cur_mm)
            if idx >= 0:
                self.music_mode_combo.setCurrentIndex(idx)

            for cmb in (self.videos_mode_combo, self.audiobooks_mode_combo):
                cur_m = cmb.currentData() or "all"
                cmb.clear()
                cmb.addItem(tr("dev.mode_all"), "all")
                cmb.addItem(tr("dev.mode_checked"), "checked")
                idx_m = cmb.findData(cur_m)
                if idx_m >= 0:
                    cmb.setCurrentIndex(idx_m)

            cur_pm = self.podcast_mode_combo.currentData() or "unplayed"
            self.podcast_mode_combo.clear()
            self.podcast_mode_combo.addItem(tr("dev.pod_unplayed"), "unplayed")
            self.podcast_mode_combo.addItem(tr("dev.pod_global_10"), "global_last_10")
            self.podcast_mode_combo.addItem(tr("dev.pod_global_20"), "global_last_20")
            self.podcast_mode_combo.addItem(tr("dev.pod_last_10"), "last_10")
            self.podcast_mode_combo.addItem(tr("dev.pod_last_5"), "last_5")
            self.podcast_mode_combo.addItem(tr("dev.pod_last_3"), "last_3")
            self.podcast_mode_combo.addItem(tr("dev.pod_last_1"), "last_1")
            self.podcast_mode_combo.addItem(tr("dev.pod_all"), "all_downloaded")
            idx_p = self.podcast_mode_combo.findData(cur_pm)
            if idx_p >= 0:
                self.podcast_mode_combo.setCurrentIndex(idx_p)

            self.remove_played_on_sync_chk.setText(tr("dev.remove_played"))
            for chk in (
                self.auto_sync_chk,
                self.two_way_sync_chk,
                self.transcode_chk,
                self.chk_encrypt_backup,
                self.sync_videos_chk,
            ):
                chk.setText(chk.text().replace("&", "&&"))

            if self._device is not None:
                self._refresh_device_labels_and_bar(self._device)
        finally:
            self._loading_device = False
        self._update_sync_controls()
        self._update_backup_controls(self._device)

    def _update_sync_controls(self) -> None:
        state_controls = (
            (self.auto_sync_chk, self.auto_sync_state_lbl),
            (self.two_way_sync_chk, self.two_way_state_lbl),
            (self.transcode_chk, self.transcode_state_lbl),
            (self.sync_music_chk, self.sync_music_state_lbl),
            (self.sync_videos_chk, self.sync_videos_state_lbl),
            (self.sync_audiobooks_chk, self.sync_audiobooks_state_lbl),
            (self.sync_podcasts_chk, self.sync_podcasts_state_lbl),
            (self.remove_played_on_sync_chk, self.remove_played_state_lbl),
            (self.all_podcasts_chk, self.all_podcasts_state_lbl),
        )
        for checkbox, badge in state_controls:
            self._set_state_badge(badge, checkbox.isChecked())

        music_on = self.sync_music_chk.isChecked()
        self.music_mode_combo.setEnabled(music_on)
        self.playlist_list.setEnabled(music_on)

        videos_on = self.sync_videos_chk.isChecked()
        self.videos_mode_combo.setEnabled(videos_on)
        self.videos_list.setEnabled(videos_on)

        audiobooks_on = self.sync_audiobooks_chk.isChecked()
        self.audiobooks_mode_combo.setEnabled(audiobooks_on)
        self.audiobooks_list.setEnabled(audiobooks_on)

        podcasts_on = self.sync_podcasts_chk.isChecked()
        all_podcasts = self.all_podcasts_chk.isChecked()
        self.podcast_mode_combo.setEnabled(podcasts_on)
        self.remove_played_on_sync_chk.setEnabled(podcasts_on)
        self.all_podcasts_chk.setEnabled(podcasts_on)
        self.podcasts_list.setEnabled(podcasts_on and not all_podcasts)

        self.transcode_bitrate_combo.setEnabled(self.transcode_chk.isChecked())

    def _on_all_podcasts_toggled(self, use_all: bool) -> None:
        was_loading = self._loading_device
        if use_all:
            self._loading_device = True
            try:
                for idx in range(self.podcasts_list.count()):
                    self.podcasts_list.item(idx).setCheckState(Qt.CheckState.Checked)
            finally:
                self._loading_device = was_loading
        self._update_sync_controls()
        if not was_loading:
            self._auto_save_if_ready()

    def _on_track_checkbox_changed(self, item: QListWidgetItem) -> None:
        if self._loading_device:
            return
        track_id = item.data(Qt.ItemDataRole.UserRole)
        if track_id is not None:
            self.db.set_track_checked(int(track_id), item.checkState() == Qt.CheckState.Checked)

    def _auto_save_if_ready(self) -> None:
        if not self._loading_device and self._device is not None:
            self.save_current_profile(silent=True)

    def _refresh_device_identity(self, device: AppleDevice) -> None:
        self.mini_dev_ico.setPixmap(make_device_hero_pixmap(device.device_class, 24, device.model_name))
        self.dev_icon_lbl.setPixmap(
            make_itunes_device_illustration(device.device_class, 78, 122, device.model_name)
        )
        self.sub_dev_name_lbl.setText(device.name)
        self.dev_title_lbl.setText(device.name)

        if device.device_class == "ios_legacy":
            model_str = tr("dev.legacy_model")
        elif device.device_class == "ios_unknown":
            model_str = tr("dev.unknown_model")
        else:
            model_str = device.model_name if device.model_name and device.model_name != "Vorschau" else "iPhone / iOS"
        self.dev_model_lbl.setText(model_str)
        if device.total_bytes > 0:
            total_gb = device.total_bytes / (1024**3)
            capacity_text = f"{total_gb:.0f} GB"
        else:
            capacity_text = tr("dev.capacity_unknown")
        self.dev_cap_spec_lbl.setText(f"{tr('dev.capacity_label')}: {capacity_text}")
        self.capacity_lbl.setText(capacity_text)

        serial_short = device.udid.replace("-", "").upper()[:12]
        self.dev_serial_lbl.setText(f"{tr('dev.serial')}: {serial_short}")
        ver = f"iOS {device.product_version}" if device.product_version else "Firmware"
        self.dev_meta_lbl.setText(f"<b>{ver}</b><br>{tr('dev.software_up_to_date')}")
        self.battery_badge_lbl.setText(device.battery_status_label())

        if device.battery_percent >= 0 and device.battery_percent <= 20 and not device.battery_charging:
            self.battery_badge_lbl.setStyleSheet(
                "background: #ffeceb; color: #b71c1c; border-radius: 9px; padding: 2px 9px; font-size: 11px; font-weight: 600;"
            )
        elif device.battery_charging or device.external_power_connected:
            self.battery_badge_lbl.setStyleSheet(
                "background: #e6f0ff; color: #004ea8; border-radius: 9px; padding: 2px 9px; font-size: 11px; font-weight: 600;"
            )
        else:
            self.battery_badge_lbl.setStyleSheet(
                "background: #e3f2e7; color: #1b5e20; border-radius: 9px; padding: 2px 9px; font-size: 11px; font-weight: 600;"
            )

        is_ios = device.device_class in ("ios_modern", "ios_legacy", "ios_unknown")
        paired = is_ios and device.paired
        self.pair_btn.setText(tr("dev.paired" if paired else "dev.pair"))
        self.pair_btn.setEnabled(device.device_class in ("ios_modern", "ios_unknown") and not paired)
        if device.device_class == "ios_legacy":
            self.pair_btn.setToolTip(tr("dev.legacy_note"))
            self.sync_now_btn.setToolTip(tr("dev.legacy_sync_blocked"))
            self.sync_now_btn.setEnabled(False)
            self.sync_status_lbl.setText(tr("dev.legacy_sync_disabled_short"))
            self.sync_status_lbl.setToolTip(tr("dev.legacy_note") + "\n" + tr("dev.legacy_sync_blocked"))
            self._device_warning_active = True
        elif device.device_class == "ios_unknown":
            self.pair_btn.setToolTip(tr("dev.unknown_sync_blocked"))
            self.sync_now_btn.setToolTip(tr("dev.unknown_sync_blocked"))
            self.sync_now_btn.setEnabled(False)
            self.sync_status_lbl.setText(tr("dev.unknown_sync_disabled_short"))
            self.sync_status_lbl.setToolTip(tr("dev.unknown_sync_blocked"))
            self._device_warning_active = True
        else:
            self.pair_btn.setToolTip(tr("dev.paired" if paired else "dev.pair"))
            self.sync_now_btn.setToolTip(tr("dev.sync_media_tooltip"))
            running = self._worker is not None and self._worker.isRunning()
            self.sync_now_btn.setEnabled(not running)
            if self._device_warning_active:
                self.sync_status_lbl.clear()
                self.sync_status_lbl.setToolTip("")
                self._device_warning_active = False
        dcim_reason = self.sync_mgr.ios_dcim_block_reason(device) or ""
        self.dcim_import_btn.setEnabled(not dcim_reason)
        self.dcim_import_btn.setToolTip(dcim_reason or tr("dev.import_photos"))
        self._update_backup_controls(device)

    def _update_backup_controls(self, device: Optional[AppleDevice]) -> None:
        if device is None:
            reason = tr("dev.backup_no_device")
        else:
            reason = self.sync_mgr.ios_backup2_block_reason(device)
        enabled = not reason
        for button in (self.bak_create_btn, self.bak_restore_btn):
            button.setEnabled(enabled)
            button.setToolTip(reason or tr("dev.backup_supported"))
        self.backup_access_note_lbl.setVisible(enabled)
        self.latest_backup_lbl.setText(reason or tr("dev.latest_backup"))

    def _refresh_capacity_bar(self, device: AppleDevice) -> None:
        if device.total_bytes <= 0:
            self.segmented_bar.set_breakdown(
                [(tr("dev.seg_unknown"), 0.0, "#aeaeb2")], 1.0
            )
            self.segmented_bar.setToolTip(tr("dev.capacity_unknown"))
            self.capacity_lbl.setToolTip(tr("dev.capacity_unknown"))
            return

        total_gb = device.total_bytes / (1024**3)
        if not device.storage_available_known:
            self.segmented_bar.set_breakdown(
                [(tr("dev.capacity_total_only"), 0.0, "#aeaeb2")], total_gb
            )
            self.segmented_bar.setToolTip(tr("dev.capacity_total_only"))
            self.capacity_lbl.setToolTip(tr("dev.capacity_total_only"))
            return

        free_bytes = max(0, min(device.total_bytes, device.free_bytes))
        free_gb = free_bytes / (1024**3)
        used_gb = max(0.0, total_gb - free_gb)

        # Nur bekannte lokale Bibliotheksgrößen zuordnen; unbekannte Gerätebelegung bleibt
        # als "Andere" sichtbar, statt plausible, aber erfundene Prozentwerte vorzugeben.
        library_sizes = self.db.get_library_storage_totals()
        remaining = used_gb
        estimates: list[float] = []
        for key in ("music", "video", "podcasts", "audiobook"):
            amount = min(remaining, max(0, int(library_sizes.get(key, 0))) / (1024**3))
            estimates.append(amount)
            remaining = max(0.0, remaining - amount)
        audio_gb, video_gb, pod_gb, books_gb = estimates
        photos_gb = 0.0
        other_gb = remaining

        segments = [
            (tr("dev.seg_audio"), audio_gb, "#007aff"),
            (tr("dev.seg_video"), video_gb, "#af52de"),
            (tr("dev.seg_podcasts"), pod_gb, "#5856d6"),
            (tr("dev.seg_books"), books_gb, "#ff9500"),
            (tr("dev.seg_photos"), photos_gb, "#ffcc00"),
            (tr("dev.seg_other"), other_gb, "#aeaeb2"),
            (tr("dev.seg_free"), free_gb, "#e5e5ec"),
        ]
        self.segmented_bar.set_breakdown(segments, total_gb)
        self.segmented_bar.setToolTip(tr("dev.capacity_estimate"))
        self.capacity_lbl.setToolTip(tr("dev.capacity_estimate"))

    def _refresh_device_labels_and_bar(self, device: AppleDevice) -> None:
        self._refresh_device_identity(device)
        self._refresh_capacity_bar(device)

    def update_device_status(self, device: AppleDevice) -> None:
        """Aktualisiert Akku/Identität bei der Geräteabfrage ohne erneut die Mediathek zu laden."""
        if self._device is None or self._device.udid != device.udid:
            return
        previous_capacity = (
            self._device.total_bytes,
            self._device.free_bytes,
            self._device.storage_available_known,
        )
        self._device = device
        self._refresh_device_identity(device)
        current_capacity = (device.total_bytes, device.free_bytes, device.storage_available_known)
        if previous_capacity != current_capacity:
            self._refresh_capacity_bar(device)

    def refresh_capacity_bar(self) -> None:
        if self._device is not None:
            self._refresh_capacity_bar(self._device)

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

        self._refresh_device_labels_and_bar(device)

        self.target_app_combo.setEnabled(device.device_class == "ios_modern")
        worker_running = self._worker is not None and self._worker.isRunning()
        self.sync_now_btn.setEnabled(
            device.device_class not in ("ios_legacy", "ios_unknown") and not worker_running
        )
        idx_app = self.target_app_combo.findData(profile.get("target_ios_app"))
        if idx_app >= 0:
            self.target_app_combo.setCurrentIndex(idx_app)

        self.auto_sync_chk.setChecked(bool(profile.get("auto_sync_on_connect", 1)))
        self.sync_music_chk.setChecked(bool(profile.get("sync_music", 1)))
        idx_mm = self.music_mode_combo.findData(profile.get("sync_music_mode", "all"))
        if idx_mm >= 0:
            self.music_mode_combo.setCurrentIndex(idx_mm)

        self.sync_videos_chk.setChecked(bool(profile.get("sync_videos", 1)))
        idx_vm = self.videos_mode_combo.findData(profile.get("sync_videos_mode", "all"))
        if idx_vm >= 0:
            self.videos_mode_combo.setCurrentIndex(idx_vm)

        self.sync_audiobooks_chk.setChecked(bool(profile.get("sync_audiobooks", 1)))
        idx_abm = self.audiobooks_mode_combo.findData(profile.get("sync_audiobooks_mode", "all"))
        if idx_abm >= 0:
            self.audiobooks_mode_combo.setCurrentIndex(idx_abm)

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

        self.videos_list.clear()
        for vt in self.db.list_tracks(media_kind="video"):
            it = QListWidgetItem(f"{vt['title']}" + (f"  ({vt['year']})" if vt.get("year") else ""))
            it.setIcon(make_glyph_icon("video", "#515154", 15))
            it.setData(Qt.ItemDataRole.UserRole, int(vt["id"]))
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if vt.get("checked", 1) else Qt.CheckState.Unchecked)
            self.videos_list.addItem(it)

        self.audiobooks_list.clear()
        for abt in self.db.list_tracks(media_kind="audiobook"):
            it = QListWidgetItem(f"{abt['title']}  ·  {abt.get('artist') or ''}".strip(" ·"))
            it.setIcon(make_glyph_icon("audiobook", "#515154", 15))
            it.setData(Qt.ItemDataRole.UserRole, int(abt["id"]))
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            it.setCheckState(Qt.CheckState.Checked if abt.get("checked", 1) else Qt.CheckState.Unchecked)
            self.audiobooks_list.addItem(it)

        sel_pods = set(json.loads(profile.get("selected_podcasts_json") or "[]"))
        all_pods_mode = str(profile.get("podcast_selection_mode") or "all") != "selected"
        self.all_podcasts_chk.setChecked(all_pods_mode)
        self.podcasts_list.clear()
        for pod in self.db.list_podcasts():
            item = QListWidgetItem(f"{pod['title']}  ({pod['downloaded_count'] or 0})")
            item.setIcon(make_glyph_icon("podcast", "#515154", 15))
            item.setData(Qt.ItemDataRole.UserRole, int(pod["id"]))
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            is_selected = all_pods_mode or int(pod["id"]) in sel_pods
            item.setCheckState(Qt.CheckState.Checked if is_selected else Qt.CheckState.Unchecked)
            self.podcasts_list.addItem(item)

        self._reload_logs()
        self._loading_device = False
        self._update_sync_controls()

    def _show_software_status(self) -> None:
        if not self._device:
            return
        ver = self._device.product_version or "iOS"
        QMessageBox.information(self, self._device.name, f"{ver} — {tr('dev.software_up_to_date')}")

    def _reload_logs(self) -> None:
        self.logs_list.clear()
        if not self._device:
            return
        for log in self.db.list_sync_logs(self._device.udid):
            it = QListWidgetItem(f"{log['finished_at'][:16]}  ·  +{log['files_copied']} / -{log['files_removed']}")
            it.setIcon(
                make_glyph_icon(
                    "check_circle" if log["status"] == "success" else "refresh",
                    "#248a3d" if log["status"] == "success" else "#d70015",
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
                "sync_music_mode": str(self.music_mode_combo.currentData() or "all"),
                "selected_playlists": sel_pls,
                "sync_videos": self.sync_videos_chk.isChecked(),
                "sync_videos_mode": str(self.videos_mode_combo.currentData() or "all"),
                "sync_audiobooks": self.sync_audiobooks_chk.isChecked(),
                "sync_audiobooks_mode": str(self.audiobooks_mode_combo.currentData() or "all"),
                "sync_podcasts": self.sync_podcasts_chk.isChecked(),
                "sync_podcasts_mode": str(self.podcast_mode_combo.currentData() or "unplayed"),
                "selected_podcasts": sel_pods,
                "podcast_selection_mode": "all" if self.all_podcasts_chk.isChecked() else "selected",
                "remove_played_podcasts_on_sync": self.remove_played_on_sync_chk.isChecked(),
                "two_way_status_sync": self.two_way_sync_chk.isChecked(),
                "transcode_for_device": self.transcode_chk.isChecked(),
                "transcode_bitrate_kbps": int(self.transcode_bitrate_combo.currentData() or 192),
            }
        )
        if not silent:
            self.sync_status_lbl.setText(tr("tip.save"))

    def trigger_sync(self) -> None:
        if not self._device:
            return
        if self._device.device_class in ("ios_legacy", "ios_unknown"):
            message_key = (
                "dev.legacy_sync_blocked"
                if self._device.device_class == "ios_legacy"
                else "dev.unknown_sync_blocked"
            )
            self.sync_status_lbl.setToolTip(tr(message_key))
            QMessageBox.warning(self, tr("dev.sync"), tr(message_key))
            return
        self.save_current_profile(silent=True)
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
        self.sync_now_btn.setEnabled(
            bool(self._device and self._device.device_class not in ("ios_legacy", "ios_unknown"))
        )
        self.sync_status_lbl.setText(f"+{res['copied']} / -{res['removed']}")
        self._reload_logs()
        self.sync_completed.emit(res["summary"])

    def _on_sync_failed(self, err: str) -> None:
        self.sync_now_btn.setEnabled(
            bool(self._device and self._device.device_class not in ("ios_legacy", "ios_unknown"))
        )
        self.sync_status_lbl.setText(err)
        self._reload_logs()
        QMessageBox.warning(self, "Sync", err)

    def _pair_device(self) -> None:
        if not self._device:
            return
        ok, msg = self.sync_mgr.pair_ios_device(self._device.udid)
        if ok:
            self._device.paired = True
            self._refresh_device_identity(self._device)
        QMessageBox.information(self, tr("dev.pair"), msg)

    def _run_backup(self) -> None:
        if not self._device:
            return
        reason = self.sync_mgr.ios_backup2_block_reason(self._device)
        if reason:
            QMessageBox.warning(self, tr("dev.backup_create"), reason)
            return
        dest = QFileDialog.getExistingDirectory(self, tr("dev.backup_create"), str(Path.home()))
        if not dest:
            return
        ans = QMessageBox.question(
            self,
            tr("dev.backup_create"),
            tr("dev.backup_confirm_warning").format(device=self._device.name, destination=dest),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        ok, msg = self.sync_mgr.create_ios_backup(self._device, dest)
        if ok:
            QMessageBox.information(self, tr("dev.backup_create"), msg)
        else:
            QMessageBox.warning(self, tr("dev.backup_create"), msg)

    def _run_restore_backup(self) -> None:
        if not self._device:
            return
        reason = self.sync_mgr.ios_backup2_block_reason(self._device)
        if reason:
            QMessageBox.warning(self, tr("dev.backup_restore"), reason)
            return
        src = QFileDialog.getExistingDirectory(self, tr("dev.backup_restore"), str(Path.home()))
        if not src:
            return
        ans = QMessageBox.question(
            self,
            tr("dev.backup_restore"),
            tr("dev.restore_confirm_warning").format(device=self._device.name, backup=src),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        ok, msg = self.sync_mgr.restore_ios_backup(self._device, src)
        if ok:
            QMessageBox.information(self, tr("dev.backup_restore"), msg)
        else:
            QMessageBox.warning(self, tr("dev.backup_restore"), msg)

    def _run_dcim_import(self) -> None:
        if not self._device:
            return
        dest = QFileDialog.getExistingDirectory(self, tr("dev.import_photos"), str(Path.home()))
        if not dest:
            return
        ok, _count, msg = self.sync_mgr.import_dcim_photos(self._device, dest)
        if ok:
            self.sync_status_lbl.setText(msg)
            QMessageBox.information(self, tr("dev.import_photos"), msg)
        else:
            QMessageBox.warning(self, tr("dev.import_photos"), msg)
