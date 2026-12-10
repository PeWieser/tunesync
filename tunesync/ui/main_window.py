"""Hauptfenster von TuneSync 2.0 (Human Interface Design, selbsterklärend, icon-first, minimaler Text)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

from PyQt6.QtCore import QSize, Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QCloseEvent
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListView,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSlider,
    QSplitter,
    QStackedWidget,
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.apple_sync import AppleDevice, AppleDeviceManager
from ..core.database import Database
from ..core.download_manager import BackgroundDownloadManager
from ..core.i18n import set_language, tr
from ..core.library import MediaLibraryManager
from ..core.player import AudioPlayerBackend
from ..core.podcasts import PodcastEngine
from .artwork import make_cover_icon, make_cover_pixmap
from .device_panel import DeviceSummaryPanel
from .downloads_dialog import DownloadsActivityDialog
from .equalizer_dialog import EqualizerDialog
from .icons import make_glyph_icon, make_rating_icon
from .mini_player import MiniPlayerWindow
from .podcast_dialog import PodcastDirectoryDialog
from .settings_dialog import SettingsDialog
from .smart_playlist_dialog import SmartPlaylistDialog
from .styles import ITUNES_QSS
from .track_info_dialog import TrackInfoDialog


def _fmt_duration(seconds: float) -> str:
    sec = max(0, int(round(seconds or 0)))
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h > 0 else f"{m}:{s:02d}"


def _fmt_size(num_bytes: int) -> str:
    if not num_bytes or num_bytes <= 0:
        return ""
    mb = num_bytes / (1024 * 1024)
    return f"{mb:.1f} MB"


class PodcastRefreshWorker(QThread):
    progress = pyqtSignal(int, int, str)
    episodes_to_enqueue = pyqtSignal(list)
    finished_all = pyqtSignal(list)

    def __init__(self, engine: PodcastEngine, single_podcast_id: Optional[int] = None) -> None:
        super().__init__()
        self.engine = engine
        self.single_podcast_id = single_podcast_id

    def run(self) -> None:
        queued_collector: list[int] = []

        def _collect(ids: list[int]) -> None:
            queued_collector.extend(ids)

        if self.single_podcast_id is not None:
            try:
                res = self.engine.refresh_podcast(self.single_podcast_id, enqueue_downloads_cb=_collect)
                if queued_collector:
                    self.episodes_to_enqueue.emit(queued_collector)
                self.finished_all.emit([res])
            except Exception as exc:
                self.finished_all.emit([{"title": "Podcast", "error": str(exc), "new_episodes": 0, "auto_downloaded": 0}])
        else:
            res_list = self.engine.refresh_all_podcasts(
                progress_cb=lambda cur, tot, title: self.progress.emit(cur, tot, title),
                enqueue_downloads_cb=_collect,
            )
            if queued_collector:
                self.episodes_to_enqueue.emit(queued_collector)
            self.finished_all.emit(res_list)


class TuneSyncMainWindow(QMainWindow):
    """Selbsterklärendes Desktop-Hauptfenster mit minimalem Text und klarer Symbolsprache."""

    def __init__(
        self,
        db: Optional[Database] = None,
        enable_demo_device: bool = False,
    ) -> None:
        super().__init__()
        self.db = db or Database()
        set_language(self.db.get_setting("ui_language", "de") or "de")
        self.library_mgr = MediaLibraryManager(self.db)
        self.podcast_engine = PodcastEngine(self.db)
        self.sync_mgr = AppleDeviceManager(self.db)
        self.player = AudioPlayerBackend(self)
        self.download_mgr = BackgroundDownloadManager(self.db, self.podcast_engine, max_concurrent=2, parent=self)
        self.enable_demo_device = enable_demo_device
        self._force_quit = False

        self._devices_by_udid: dict[str, AppleDevice] = {}
        self._known_connected_udids: set[str] = set()
        self._current_view_mode: str = "music"
        self._music_display_style: str = "list"
        self._podcast_display_style: str = "shows_list"
        self._album_filter: Optional[tuple[str, str]] = None
        self._column_browser_visible: bool = False
        self._col_genre_filter: Optional[str] = None
        self._col_artist_filter: Optional[str] = None
        self._col_album_filter: Optional[str] = None
        self._updating_column_browser: bool = False
        self._current_playlist_id: Optional[int] = None
        self._current_podcast_id: Optional[int] = None
        self._displayed_tracks: list[dict[str, Any]] = []
        self._displayed_episodes: list[dict[str, Any]] = []
        self._playing_episode_id: Optional[int] = None
        self._refresh_worker: Optional[PodcastRefreshWorker] = None
        self._downloads_dlg: Optional[DownloadsActivityDialog] = None
        self._eq_dlg: Optional[EqualizerDialog] = None

        try:
            saved_eq_preset = self.db.get_setting("eq_preset", "Flat (Neutral)") or "Flat (Neutral)"
            saved_eq_bands = json.loads(self.db.get_setting("eq_bands_json", "[]") or "[]")
            saved_cf = int(self.db.get_setting("crossfade_sec", "0") or 0)
            if len(saved_eq_bands) == 10:
                self.player.set_equalizer(saved_eq_preset, saved_eq_bands, crossfade_sec=saved_cf)
        except Exception:
            pass

        self.mini_player = MiniPlayerWindow(self.player)
        self.mini_player.restore_main_requested.connect(self.exit_mini_player)
        self.mini_player.prev_requested.connect(self._play_prev)
        self.mini_player.next_requested.connect(self._play_next)

        self.setWindowTitle("TuneSync")
        self.resize(1260, 800)
        self.setStyleSheet(ITUNES_QSS)

        self._build_menubar()
        self._build_ui()
        self._setup_system_tray()
        self._connect_player_signals()
        self._connect_download_signals()
        self._setup_background_timers()

        self.reload_sidebar()
        self.show_media_view("music")
        self._poll_connected_devices(initial=True)

    # ---------------- Menüleiste (iTunes-Hierarchie, kein eigenes Podcast-Topmenü) ----------------
    def _build_menubar(self) -> None:
        mb = self.menuBar()
        mb.clear()

        file_menu = mb.addMenu(tr("menu.file"))
        act_add_files = QAction(tr("menu.add_files"), self)
        act_add_files.setShortcut("Ctrl+O")
        act_add_files.triggered.connect(self._import_files_dialog)
        file_menu.addAction(act_add_files)

        act_add_dir = QAction(tr("menu.add_folder"), self)
        act_add_dir.setShortcut("Ctrl+Shift+O")
        act_add_dir.triggered.connect(self._import_folder_dialog)
        file_menu.addAction(act_add_dir)

        file_menu.addSeparator()
        act_new_pl = QAction(tr("menu.new_playlist"), self)
        act_new_pl.setShortcut("Ctrl+N")
        act_new_pl.triggered.connect(self._create_playlist_dialog)
        file_menu.addAction(act_new_pl)

        act_new_smart_pl = QAction(tr("menu.new_smart"), self)
        act_new_smart_pl.setShortcut("Ctrl+Alt+N")
        act_new_smart_pl.triggered.connect(lambda: self.open_smart_playlist_dialog(None))
        file_menu.addAction(act_new_smart_pl)

        act_sub_dir = QAction(tr("menu.subscribe_podcast"), self)
        act_sub_dir.setShortcut("Ctrl+U")
        act_sub_dir.triggered.connect(self.open_podcast_directory)
        file_menu.addAction(act_sub_dir)

        act_refresh_all = QAction(tr("menu.refresh_podcasts"), self)
        act_refresh_all.setShortcut("Ctrl+R")
        act_refresh_all.triggered.connect(lambda: self.trigger_podcast_refresh(None))
        file_menu.addAction(act_refresh_all)

        act_export_opml = QAction(tr("menu.export_opml"), self)
        act_export_opml.triggered.connect(self._export_opml_dialog)
        file_menu.addAction(act_export_opml)

        file_menu.addSeparator()
        act_track_info = QAction(tr("menu.get_info"), self)
        act_track_info.setShortcut("Ctrl+I")
        act_track_info.triggered.connect(self.open_selected_track_info)
        file_menu.addAction(act_track_info)

        act_rip_cd = QAction(tr("menu.rip_cd"), self)
        act_rip_cd.triggered.connect(self.open_cd_rip_dialog)
        file_menu.addAction(act_rip_cd)

        file_menu.addSeparator()
        act_prefs = QAction(tr("menu.settings"), self)
        act_prefs.setShortcut("Ctrl+,")
        act_prefs.triggered.connect(self.open_settings_dialog)
        file_menu.addAction(act_prefs)

        file_menu.addSeparator()
        act_quit = QAction(tr("menu.quit"), self)
        act_quit.setShortcut("Ctrl+Q")
        act_quit.triggered.connect(self._quit_completely)
        file_menu.addAction(act_quit)

        view_menu = mb.addMenu(tr("menu.view"))
        act_as_list = QAction(tr("menu.as_list"), self)
        act_as_list.setShortcut("Ctrl+1")
        act_as_list.triggered.connect(lambda: self._switch_active_display_style("list"))
        view_menu.addAction(act_as_list)

        act_as_grid = QAction(tr("menu.as_grid"), self)
        act_as_grid.setShortcut("Ctrl+2")
        act_as_grid.triggered.connect(lambda: self._switch_active_display_style("grid"))
        view_menu.addAction(act_as_grid)

        self.act_col_browser = QAction(tr("menu.columns"), self)
        self.act_col_browser.setShortcut("Ctrl+B")
        self.act_col_browser.setCheckable(True)
        self.act_col_browser.setChecked(self._column_browser_visible)
        self.act_col_browser.toggled.connect(self.toggle_column_browser)
        view_menu.addAction(self.act_col_browser)

        view_menu.addSeparator()
        act_eq = QAction(tr("menu.equalizer"), self)
        act_eq.setShortcut("Ctrl+Alt+E")
        act_eq.triggered.connect(self.open_equalizer_dialog)
        view_menu.addAction(act_eq)

        act_mini = QAction(tr("menu.miniplayer"), self)
        act_mini.setShortcut("Ctrl+Shift+M")
        act_mini.triggered.connect(self.enter_mini_player)
        view_menu.addAction(act_mini)

        act_dl_win = QAction(tr("menu.downloads"), self)
        act_dl_win.setShortcut("Ctrl+J")
        act_dl_win.triggered.connect(self.open_downloads_dialog)
        view_menu.addAction(act_dl_win)

        ctrl_menu = mb.addMenu(tr("menu.controls"))
        act_pp = QAction(tr("tip.play_pause"), self)
        act_pp.setShortcut("Space")
        act_pp.triggered.connect(self.player.toggle_play_pause)
        ctrl_menu.addAction(act_pp)

        act_prev = QAction(tr("tip.prev"), self)
        act_prev.triggered.connect(self._play_prev)
        ctrl_menu.addAction(act_prev)

        act_next = QAction(tr("tip.next"), self)
        act_next.triggered.connect(self._play_next)
        ctrl_menu.addAction(act_next)

        dev_menu = mb.addMenu(tr("menu.devices"))
        act_scan_dev = QAction(tr("menu.scan_devices"), self)
        act_scan_dev.triggered.connect(lambda: self._poll_connected_devices(initial=False))
        dev_menu.addAction(act_scan_dev)

        act_toggle_sim = QAction("Demo", self)
        act_toggle_sim.setCheckable(True)
        act_toggle_sim.setChecked(self.enable_demo_device)
        act_toggle_sim.toggled.connect(self._toggle_demo_device)
        dev_menu.addAction(act_toggle_sim)

    # ---------------- System-Tray ----------------
    def _setup_system_tray(self) -> None:
        self.tray_icon: Optional[QSystemTrayIcon] = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray_icon = QSystemTrayIcon(make_cover_icon("TS", "", "", size=64), self)
        self.tray_icon.setToolTip("TuneSync")
        tray_menu = QMenu(self)
        tray_menu.addAction("Öffnen", self.exit_mini_player)
        tray_menu.addAction("MiniPlayer", self.enter_mini_player)
        tray_menu.addAction("Wiedergabe / Pause", self.player.toggle_play_pause)
        tray_menu.addAction("Aktualisieren", lambda: self.trigger_podcast_refresh(None))
        tray_menu.addSeparator()
        tray_menu.addAction("Beenden", self._quit_completely)
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.show()

    # ---------------- Haupt-Layout (Icon-First) ----------------
    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        main_v = QVBoxLayout(central)
        main_v.setContentsMargins(0, 0, 0, 0)
        main_v.setSpacing(0)

        # 1. Obere Symbolleiste (reine Vektor-Piktogramme + zentrales Cover/Scrubber + Suchfeld)
        top_bar = QFrame()
        top_bar.setObjectName("TopToolbar")
        top_bar.setFixedHeight(64)
        tb_layout = QHBoxLayout(top_bar)
        tb_layout.setContentsMargins(14, 6, 14, 6)
        tb_layout.setSpacing(6)

        self.prev_btn = QPushButton()
        self.prev_btn.setIcon(make_glyph_icon("prev", "#1d1d1f", 15))
        self.prev_btn.setObjectName("TransportBtn")
        self.prev_btn.setToolTip("Vorheriger Titel")
        self.prev_btn.clicked.connect(self._play_prev)

        self.play_btn = QPushButton()
        self.play_btn.setIcon(make_glyph_icon("play", "#ffffff", 17))
        self.play_btn.setObjectName("PlayPauseBtn")
        self.play_btn.setToolTip("Wiedergabe / Pause")
        self.play_btn.clicked.connect(self.player.toggle_play_pause)

        self.next_btn = QPushButton()
        self.next_btn.setIcon(make_glyph_icon("next", "#1d1d1f", 15))
        self.next_btn.setObjectName("TransportBtn")
        self.next_btn.setToolTip("Nächster Titel")
        self.next_btn.clicked.connect(self._play_next)

        tb_layout.addWidget(self.prev_btn)
        tb_layout.addWidget(self.play_btn)
        tb_layout.addWidget(self.next_btn)

        self.skip_back_btn = QPushButton()
        self.skip_back_btn.setObjectName("TransportBtn")
        self.skip_back_btn.setIcon(make_glyph_icon("skip_back", "#3a3a3c", 16))
        self.skip_back_btn.setToolTip("15 s zurück")
        self.skip_back_btn.clicked.connect(lambda: self.player.skip_relative(-15.0))

        self.skip_fwd_btn = QPushButton()
        self.skip_fwd_btn.setObjectName("TransportBtn")
        self.skip_fwd_btn.setIcon(make_glyph_icon("skip_fwd", "#3a3a3c", 16))
        self.skip_fwd_btn.setToolTip("30 s vor")
        self.skip_fwd_btn.clicked.connect(lambda: self.player.skip_relative(30.0))

        self.speed_btn = QPushButton("1×")
        self.speed_btn.setObjectName("SkipBtn")
        self.speed_btn.setToolTip("Wiedergabetempo")
        self.speed_btn.clicked.connect(self._on_cycle_speed)

        tb_layout.addWidget(self.skip_back_btn)
        tb_layout.addWidget(self.skip_fwd_btn)
        tb_layout.addWidget(self.speed_btn)
        tb_layout.addSpacing(4)

        vol_lbl = QLabel()
        vol_lbl.setPixmap(make_glyph_icon("volume", "#6e6e73", 15).pixmap(15, 15))
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(75)
        self.vol_slider.setFixedWidth(64)
        self.vol_slider.setToolTip("Lautstärke")
        self.vol_slider.valueChanged.connect(self.player.set_volume)
        tb_layout.addWidget(vol_lbl)
        tb_layout.addWidget(self.vol_slider)
        tb_layout.addSpacing(8)

        # Zentrales Wiedergabefeld
        lcd = QFrame()
        lcd.setObjectName("LcdDisplay")
        lcd_h = QHBoxLayout(lcd)
        lcd_h.setContentsMargins(8, 4, 12, 4)
        lcd_h.setSpacing(10)

        self.lcd_cover_lbl = QLabel()
        self.lcd_cover_lbl.setFixedSize(38, 38)
        self.lcd_cover_lbl.setPixmap(make_cover_pixmap("TS", "", "", size=38, radius=6))
        lcd_h.addWidget(self.lcd_cover_lbl)

        lcd_v = QVBoxLayout()
        lcd_v.setSpacing(1)
        self.lcd_title = QLabel("—")
        self.lcd_title.setObjectName("LcdTitle")
        self.lcd_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lcd_sub = QLabel("")
        self.lcd_sub.setObjectName("LcdSub")
        self.lcd_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)

        scrub_row = QHBoxLayout()
        self.time_cur_lbl = QLabel("0:00")
        self.time_cur_lbl.setObjectName("LcdSub")
        self.seek_slider = QSlider(Qt.Orientation.Horizontal)
        self.seek_slider.setRange(0, 1000)
        self.seek_slider.sliderMoved.connect(self._on_user_seek)
        self.time_tot_lbl = QLabel("0:00")
        self.time_tot_lbl.setObjectName("LcdSub")
        scrub_row.addWidget(self.time_cur_lbl)
        scrub_row.addWidget(self.seek_slider, 1)
        scrub_row.addWidget(self.time_tot_lbl)

        lcd_v.addWidget(self.lcd_title)
        lcd_v.addWidget(self.lcd_sub)
        lcd_v.addLayout(scrub_row)
        lcd_h.addLayout(lcd_v, 1)
        tb_layout.addWidget(lcd, 1)
        tb_layout.addSpacing(8)

        # Reine Icon-Werkzeuge rechts (EQ, MiniPlayer, Downloads, Einstellungen)
        self.eq_btn = QPushButton()
        self.eq_btn.setObjectName("IconBtn")
        self.eq_btn.setIcon(make_glyph_icon("sliders", "#3a3a3c", 16))
        self.eq_btn.setIconSize(QSize(16, 16))
        self.eq_btn.setToolTip(tr("tip.equalizer"))
        self.eq_btn.clicked.connect(self.open_equalizer_dialog)
        tb_layout.addWidget(self.eq_btn)

        self.mini_btn = QPushButton()
        self.mini_btn.setObjectName("IconBtn")
        self.mini_btn.setIcon(make_glyph_icon("mini_player", "#3a3a3c", 16))
        self.mini_btn.setIconSize(QSize(16, 16))
        self.mini_btn.setToolTip(tr("tip.miniplayer"))
        self.mini_btn.clicked.connect(self.enter_mini_player)
        tb_layout.addWidget(self.mini_btn)

        self.dl_activity_btn = QPushButton()
        self.dl_activity_btn.setObjectName("IconBtn")
        self.dl_activity_btn.setIcon(make_glyph_icon("download", "#3a3a3c", 16))
        self.dl_activity_btn.setIconSize(QSize(16, 16))
        self.dl_activity_btn.setToolTip(tr("tip.downloads"))
        self.dl_activity_btn.clicked.connect(self.open_downloads_dialog)
        tb_layout.addWidget(self.dl_activity_btn)
        self.dl_activity_btn.setVisible(False)

        self.settings_btn = QPushButton()
        self.settings_btn.setObjectName("IconBtn")
        self.settings_btn.setIcon(make_glyph_icon("settings", "#3a3a3c", 16))
        self.settings_btn.setIconSize(QSize(16, 16))
        self.settings_btn.setToolTip(tr("tip.settings"))
        self.settings_btn.clicked.connect(self.open_settings_dialog)
        tb_layout.addWidget(self.settings_btn)

        self.search_box = QLineEdit()
        self.search_box.setObjectName("SearchBox")
        self.search_box.addAction(make_glyph_icon("search", "#86868b", 14), QLineEdit.ActionPosition.LeadingPosition)
        self.search_box.setClearButtonEnabled(True)
        self.search_box.setPlaceholderText("")
        self.search_box.setToolTip("Suchen")
        self.search_box.setFixedWidth(165)
        self.search_box.textChanged.connect(self._on_search_changed)
        tb_layout.addWidget(self.search_box)

        main_v.addWidget(top_bar)

        # 2. Mittlerer Splitter: Source-List Sidebar + Inhalt
        body_splitter = QSplitter(Qt.Orientation.Horizontal)
        body_splitter.setHandleWidth(1)

        left_container = QWidget()
        left_v = QVBoxLayout(left_container)
        left_v.setContentsMargins(0, 0, 0, 0)
        left_v.setSpacing(0)

        self.sidebar = QTreeWidget()
        self.sidebar.setObjectName("SourceSidebar")
        self.sidebar.setHeaderHidden(True)
        self.sidebar.setRootIsDecorated(False)
        self.sidebar.setIndentation(8)
        self.sidebar.setIconSize(QSize(16, 16))
        self.sidebar.itemClicked.connect(self._on_sidebar_clicked)
        left_v.addWidget(self.sidebar, 1)

        # Ein einziger "+"-Button mit Kontextmenü unten links (wie Apple Music / Finder)
        sidebar_footer = QFrame()
        sidebar_footer.setObjectName("SidebarFooter")
        sf_layout = QHBoxLayout(sidebar_footer)
        sf_layout.setContentsMargins(10, 6, 10, 6)
        sf_layout.setSpacing(6)

        self.add_source_btn = QPushButton()
        self.add_source_btn.setObjectName("TransportBtn")
        self.add_source_btn.setIcon(make_glyph_icon("plus", "#3a3a3c", 16))
        self.add_source_btn.setIconSize(QSize(16, 16))
        self.add_source_btn.setToolTip("Neu…")
        self.add_source_btn.clicked.connect(self._show_sidebar_add_menu)
        sf_layout.addWidget(self.add_source_btn)
        sf_layout.addStretch()
        left_v.addWidget(sidebar_footer)

        left_container.setMinimumWidth(195)
        left_container.setMaximumWidth(250)
        body_splitter.addWidget(left_container)

        self.stack = QStackedWidget()
        self.music_page = self._create_music_page()
        self.podcast_page = self._create_podcast_page()
        self.device_page = DeviceSummaryPanel(self.db, self.sync_mgr, self)
        self.device_page.sync_completed.connect(self._on_device_sync_completed)
        self.device_page.done_requested.connect(lambda: self.show_media_view("music"))

        self.stack.addWidget(self.music_page)
        self.stack.addWidget(self.podcast_page)
        self.stack.addWidget(self.device_page)
        body_splitter.addWidget(self.stack)
        body_splitter.setStretchFactor(1, 1)

        main_v.addWidget(body_splitter, 1)

        # 3. Dezente Statusleiste
        bottom_bar = QFrame()
        bottom_bar.setObjectName("BottomStatusBar")
        bottom_bar.setFixedHeight(26)
        bb_layout = QHBoxLayout(bottom_bar)
        bb_layout.setContentsMargins(16, 0, 16, 0)
        self.status_lbl = QLabel("")
        self.status_lbl.setStyleSheet("color: #545458; font-size: 11px;")

        self.bg_dl_bar = QProgressBar()
        self.bg_dl_bar.setFixedWidth(140)
        self.bg_dl_bar.setMaximumHeight(5)
        self.bg_dl_bar.setRange(0, 100)
        self.bg_dl_bar.setTextVisible(False)
        self.bg_dl_bar.setVisible(False)

        self.summary_stats_lbl = QLabel("")
        self.summary_stats_lbl.setStyleSheet("color: #545458; font-size: 11px;")

        bb_layout.addWidget(self.status_lbl, 1)
        bb_layout.addWidget(self.bg_dl_bar)
        bb_layout.addSpacing(10)
        bb_layout.addWidget(self.summary_stats_lbl)
        main_v.addWidget(bottom_bar)

    def _show_sidebar_add_menu(self) -> None:
        menu = QMenu(self)
        a_files = menu.addAction(make_glyph_icon("plus", "#3a3a3c", 15), tr("menu.add_files"))
        a_files.triggered.connect(self._import_files_dialog)
        a_dir = menu.addAction(make_glyph_icon("folder", "#3a3a3c", 15), tr("menu.add_folder"))
        a_dir.triggered.connect(self._import_folder_dialog)
        menu.addSeparator()
        a_pl = menu.addAction(make_glyph_icon("playlist", "#3a3a3c", 15), tr("menu.new_playlist"))
        a_pl.triggered.connect(self._create_playlist_dialog)
        a_sm = menu.addAction(make_glyph_icon("smart_playlist", "#3a3a3c", 15), tr("menu.new_smart"))
        a_sm.triggered.connect(lambda: self.open_smart_playlist_dialog(None))
        menu.addSeparator()
        a_pod = menu.addAction(make_glyph_icon("podcast", "#3a3a3c", 15), tr("menu.subscribe_podcast"))
        a_pod.triggered.connect(self.open_podcast_directory)
        menu.exec(self.add_source_btn.mapToGlobal(self.add_source_btn.rect().topLeft()))

    # ---------------- Musik- & Medien-Seite (Icon-First) ----------------
    def _create_music_page(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        header = QFrame()
        header.setObjectName("HeaderBar")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(18, 10, 18, 10)
        hl.setSpacing(6)

        self.clear_album_btn = QPushButton()
        self.clear_album_btn.setObjectName("IconBtn")
        self.clear_album_btn.setIcon(make_glyph_icon("back", "#3a3a3c", 15))
        self.clear_album_btn.setToolTip("Zurück zu Alben")
        self.clear_album_btn.setVisible(False)
        self.clear_album_btn.clicked.connect(self._clear_album_filter)
        hl.addWidget(self.clear_album_btn)

        self.media_header_lbl = QLabel("Musik")
        self.media_header_lbl.setStyleSheet("font-size: 18px; font-weight: 700; color: #1d1d1f;")
        hl.addWidget(self.media_header_lbl)

        self.edit_smart_pl_btn = QPushButton()
        self.edit_smart_pl_btn.setObjectName("IconBtn")
        self.edit_smart_pl_btn.setIcon(make_glyph_icon("sliders", "#3a3a3c", 15))
        self.edit_smart_pl_btn.setToolTip("Regeln bearbeiten")
        self.edit_smart_pl_btn.setVisible(False)
        self.edit_smart_pl_btn.clicked.connect(lambda: self.open_smart_playlist_dialog(self._current_playlist_id))
        hl.addWidget(self.edit_smart_pl_btn)

        hl.addStretch()

        # Reine Icon-Darstellungsschalter: Spalten | Liste | Alben
        self.btn_col_browser = QPushButton()
        self.btn_col_browser.setObjectName("SegBtn")
        self.btn_col_browser.setIcon(make_glyph_icon("columns", "#3a3a3c", 16))
        self.btn_col_browser.setIconSize(QSize(16, 16))
        self.btn_col_browser.setCheckable(True)
        self.btn_col_browser.setToolTip("Spaltenbrowser (Strg+B)")
        self.btn_col_browser.toggled.connect(self.toggle_column_browser)
        hl.addWidget(self.btn_col_browser)

        self.btn_music_list = QPushButton()
        self.btn_music_list.setObjectName("SegBtn")
        self.btn_music_list.setIcon(make_glyph_icon("list_view", "#3a3a3c", 16))
        self.btn_music_list.setIconSize(QSize(16, 16))
        self.btn_music_list.setCheckable(True)
        self.btn_music_list.setChecked(True)
        self.btn_music_list.setToolTip("Als Liste (Strg+1)")

        self.btn_music_grid = QPushButton()
        self.btn_music_grid.setObjectName("SegBtn")
        self.btn_music_grid.setIcon(make_glyph_icon("grid_view", "#3a3a3c", 16))
        self.btn_music_grid.setIconSize(QSize(16, 16))
        self.btn_music_grid.setCheckable(True)
        self.btn_music_grid.setToolTip("Als Alben (Strg+2)")

        grp = QButtonGroup(self)
        grp.setExclusive(True)
        grp.addButton(self.btn_music_list)
        grp.addButton(self.btn_music_grid)
        self.btn_music_list.clicked.connect(lambda: self.set_music_display_style("list"))
        self.btn_music_grid.clicked.connect(lambda: self.set_music_display_style("grid"))

        hl.addWidget(self.btn_music_list)
        hl.addWidget(self.btn_music_grid)
        hl.addSpacing(8)

        # Reine Icon-Aktionsbuttons: CD | Ordner | Dateien hinzufügen (+)
        btn_cd_rip = QPushButton()
        btn_cd_rip.setObjectName("IconBtn")
        btn_cd_rip.setIcon(make_glyph_icon("disc", "#3a3a3c", 16))
        btn_cd_rip.setIconSize(QSize(16, 16))
        btn_cd_rip.setToolTip("Audio-CD importieren")
        btn_cd_rip.clicked.connect(self.open_cd_rip_dialog)
        hl.addWidget(btn_cd_rip)

        btn_add_folder = QPushButton()
        btn_add_folder.setObjectName("IconBtn")
        btn_add_folder.setIcon(make_glyph_icon("folder", "#3a3a3c", 16))
        btn_add_folder.setIconSize(QSize(16, 16))
        btn_add_folder.setToolTip("Ordner importieren (Strg+Umschalt+O)")
        btn_add_folder.clicked.connect(self._import_folder_dialog)

        btn_add_files = QPushButton()
        btn_add_files.setObjectName("IconPrimaryBtn")
        btn_add_files.setIcon(make_glyph_icon("plus", "#ffffff", 16))
        btn_add_files.setIconSize(QSize(16, 16))
        btn_add_files.setToolTip("Dateien importieren (Strg+O)")
        btn_add_files.clicked.connect(self._import_files_dialog)

        hl.addWidget(btn_add_folder)
        hl.addWidget(btn_add_files)
        v.addWidget(header)

        # 3-Spalten-Browser (selbsterklärend durch den Inhalt selbst, ohne zusätzliche Überschriften)
        self.column_browser_frame = QFrame(page)
        self.column_browser_frame.setObjectName("ColumnBrowser")
        self.column_browser_frame.setFixedHeight(156)
        cb_lay = QHBoxLayout(self.column_browser_frame)
        cb_lay.setContentsMargins(16, 8, 16, 8)
        cb_lay.setSpacing(10)

        self.col_genres_list = QListWidget(self.column_browser_frame)
        self.col_artists_list = QListWidget(self.column_browser_frame)
        self.col_albums_list = QListWidget(self.column_browser_frame)
        self.col_genres_list.currentRowChanged.connect(self._on_col_genre_changed)
        self.col_artists_list.currentRowChanged.connect(self._on_col_artist_changed)
        self.col_albums_list.currentRowChanged.connect(self._on_col_album_changed)

        cb_lay.addWidget(self.col_genres_list, 1)
        cb_lay.addWidget(self.col_artists_list, 1)
        cb_lay.addWidget(self.col_albums_list, 1)

        self.column_browser_frame.setVisible(False)
        v.addWidget(self.column_browser_frame)

        self.music_view_stack = QStackedWidget()

        self.tracks_table = QTableWidget(0, 8)
        self.tracks_table.setHorizontalHeaderLabels(
            ["", tr("col.title"), tr("col.time"), tr("col.artist"), tr("col.album"), tr("col.genre"), tr("col.plays"), ""]
        )
        self.tracks_table.setAlternatingRowColors(True)
        self.tracks_table.setShowGrid(False)
        self.tracks_table.setIconSize(QSize(56, 12))
        self.tracks_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tracks_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tracks_table.verticalHeader().setVisible(False)
        self.tracks_table.verticalHeader().setDefaultSectionSize(32)
        self.tracks_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tracks_table.customContextMenuRequested.connect(self._tracks_context_menu)
        self.tracks_table.cellDoubleClicked.connect(self._on_track_double_clicked)
        self.tracks_table.itemChanged.connect(self._on_track_item_changed)

        hdr = self.tracks_table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(6, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(7, QHeaderView.ResizeMode.ResizeToContents)
        self.music_view_stack.addWidget(self.tracks_table)

        self.album_grid = QListWidget()
        self.album_grid.setObjectName("CoverGrid")
        self.album_grid.setViewMode(QListView.ViewMode.IconMode)
        self.album_grid.setIconSize(QSize(152, 152))
        self.album_grid.setGridSize(QSize(184, 210))
        self.album_grid.setResizeMode(QListView.ResizeMode.Adjust)
        self.album_grid.setMovement(QListView.Movement.Static)
        self.album_grid.setWordWrap(True)
        self.album_grid.itemDoubleClicked.connect(self._on_album_grid_double_clicked)
        self.music_view_stack.addWidget(self.album_grid)

        v.addWidget(self.music_view_stack, 1)
        return page

    # ---------------- Podcast-Seite (Icon-First) ----------------
    def _create_podcast_page(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        header = QFrame()
        header.setObjectName("HeaderBar")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(18, 10, 18, 10)
        hl.setSpacing(6)

        self.clear_pod_show_btn = QPushButton()
        self.clear_pod_show_btn.setObjectName("IconBtn")
        self.clear_pod_show_btn.setIcon(make_glyph_icon("back", "#3a3a3c", 15))
        self.clear_pod_show_btn.setToolTip(tr("tip.back_albums"))
        self.clear_pod_show_btn.setVisible(False)
        self.clear_pod_show_btn.clicked.connect(self._back_to_podcast_shows_list)
        hl.addWidget(self.clear_pod_show_btn)

        self.pod_header_lbl = QLabel("Podcasts")
        self.pod_header_lbl.setStyleSheet("font-size: 18px; font-weight: 700; color: #1d1d1f;")
        hl.addWidget(self.pod_header_lbl)
        hl.addStretch()

        self.only_unplayed_chk = QPushButton()
        self.only_unplayed_chk.setObjectName("SegBtn")
        self.only_unplayed_chk.setIcon(make_glyph_icon("dot_unread", "#0066d6", 14))
        self.only_unplayed_chk.setIconSize(QSize(14, 14))
        self.only_unplayed_chk.setCheckable(True)
        self.only_unplayed_chk.setToolTip(tr("tip.only_unplayed"))
        self.only_unplayed_chk.toggled.connect(lambda _: self.reload_podcast_view())
        hl.addWidget(self.only_unplayed_chk)
        hl.addSpacing(4)

        self.btn_pod_shows = QPushButton()
        self.btn_pod_shows.setObjectName("SegBtn")
        self.btn_pod_shows.setIcon(make_glyph_icon("podcast_shows_list", "#3a3a3c", 16))
        self.btn_pod_shows.setIconSize(QSize(16, 16))
        self.btn_pod_shows.setCheckable(True)
        self.btn_pod_shows.setChecked(True)
        self.btn_pod_shows.setToolTip(tr("tip.pod_shows_list"))

        self.btn_pod_list = QPushButton()
        self.btn_pod_list.setObjectName("SegBtn")
        self.btn_pod_list.setIcon(make_glyph_icon("list_view", "#3a3a3c", 16))
        self.btn_pod_list.setIconSize(QSize(16, 16))
        self.btn_pod_list.setCheckable(True)
        self.btn_pod_list.setToolTip(tr("tip.pod_ep_table"))

        self.btn_pod_grid = QPushButton()
        self.btn_pod_grid.setObjectName("SegBtn")
        self.btn_pod_grid.setIcon(make_glyph_icon("grid_view", "#3a3a3c", 16))
        self.btn_pod_grid.setIconSize(QSize(16, 16))
        self.btn_pod_grid.setCheckable(True)
        self.btn_pod_grid.setToolTip(tr("tip.pod_grid"))

        pgrp = QButtonGroup(self)
        pgrp.setExclusive(True)
        pgrp.addButton(self.btn_pod_shows)
        pgrp.addButton(self.btn_pod_list)
        pgrp.addButton(self.btn_pod_grid)
        self.btn_pod_shows.clicked.connect(lambda: self.set_podcast_display_style("shows_list"))
        self.btn_pod_list.clicked.connect(lambda: self.set_podcast_display_style("list"))
        self.btn_pod_grid.clicked.connect(lambda: self.set_podcast_display_style("grid"))
        hl.addWidget(self.btn_pod_shows)
        hl.addWidget(self.btn_pod_list)
        hl.addWidget(self.btn_pod_grid)
        hl.addSpacing(6)

        btn_refresh = QPushButton()
        btn_refresh.setObjectName("IconBtn")
        btn_refresh.setIcon(make_glyph_icon("refresh", "#3a3a3c", 16))
        btn_refresh.setIconSize(QSize(16, 16))
        btn_refresh.setToolTip("Feeds aktualisieren (Strg+R)")
        btn_refresh.clicked.connect(lambda: self.trigger_podcast_refresh(self._current_podcast_id))
        hl.addWidget(btn_refresh)

        btn_catalog = QPushButton()
        btn_catalog.setObjectName("IconPrimaryBtn")
        btn_catalog.setIcon(make_glyph_icon("plus", "#ffffff", 16))
        btn_catalog.setIconSize(QSize(16, 16))
        btn_catalog.setToolTip("Podcast abonnieren (Strg+U)")
        btn_catalog.clicked.connect(self.open_podcast_directory)
        hl.addWidget(btn_catalog)
        v.addWidget(header)

        self.pod_settings_bar = QFrame()
        self.pod_settings_bar.setObjectName("PodSettingsBar")
        ps_layout = QHBoxLayout(self.pod_settings_bar)
        ps_layout.setContentsMargins(18, 7, 18, 7)

        self.pod_auto_dl_chk = QCheckBox("Auto-Download")
        self.pod_delete_played_chk = QCheckBox("Gespielte löschen")
        self.pod_keep_combo = QComboBox()
        self.pod_keep_combo.addItem("Ungespielte", "unplayed")
        self.pod_keep_combo.addItem("Letzte 3", "last_3")
        self.pod_keep_combo.addItem("Letzte 5", "last_5")
        self.pod_keep_combo.addItem("Letzte 10", "last_10")
        self.pod_keep_combo.addItem("Alle", "all")

        btn_save_pod_cfg = QPushButton()
        btn_save_pod_cfg.setObjectName("IconBtn")
        btn_save_pod_cfg.setIcon(make_glyph_icon("check_circle", "#3a3a3c", 15))
        btn_save_pod_cfg.setToolTip("Regeln sichern")
        btn_save_pod_cfg.clicked.connect(self._save_selected_podcast_rules)

        btn_unsub = QPushButton()
        btn_unsub.setObjectName("IconBtn")
        btn_unsub.setIcon(make_glyph_icon("trash", "#3a3a3c", 15))
        btn_unsub.setToolTip("Deabonnieren")
        btn_unsub.clicked.connect(self._unsubscribe_current_podcast)

        ps_layout.addWidget(self.pod_auto_dl_chk)
        ps_layout.addWidget(self.pod_delete_played_chk)
        ps_layout.addWidget(self.pod_keep_combo)
        ps_layout.addStretch()
        ps_layout.addWidget(btn_save_pod_cfg)
        ps_layout.addWidget(btn_unsub)
        self.pod_settings_bar.setVisible(False)
        v.addWidget(self.pod_settings_bar)

        self.podcast_view_stack = QStackedWidget()

        v_split = QSplitter(Qt.Orientation.Vertical)
        self.episodes_table = QTableWidget(0, 6)
        self.episodes_table.setHorizontalHeaderLabels(
            ["", tr("col.episode"), tr("col.podcast"), tr("col.date"), tr("col.time"), ""]
        )
        self.episodes_table.setAlternatingRowColors(True)
        self.episodes_table.setShowGrid(False)
        self.episodes_table.setIconSize(QSize(15, 15))
        self.episodes_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.episodes_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.episodes_table.verticalHeader().setVisible(False)
        self.episodes_table.verticalHeader().setDefaultSectionSize(32)
        self.episodes_table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.episodes_table.customContextMenuRequested.connect(self._episodes_context_menu)
        self.episodes_table.itemSelectionChanged.connect(self._on_episode_selected)
        self.episodes_table.cellDoubleClicked.connect(self._on_episode_double_clicked)

        ehdr = self.episodes_table.horizontalHeader()
        ehdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        ehdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        ehdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        ehdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        ehdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        ehdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        v_split.addWidget(self.episodes_table)

        notes_frame = QFrame()
        nf_layout = QVBoxLayout(notes_frame)
        nf_layout.setContentsMargins(18, 10, 18, 10)
        top_ep_bar = QHBoxLayout()
        self.ep_detail_title = QLabel("")
        self.ep_detail_title.setStyleSheet("font-weight: 600; color: #1d1d1f;")

        self.btn_dl_ep = QPushButton()
        self.btn_dl_ep.setObjectName("IconBtn")
        self.btn_dl_ep.setIcon(make_glyph_icon("download", "#3a3a3c", 15))
        self.btn_dl_ep.setIconSize(QSize(15, 15))
        self.btn_dl_ep.setToolTip("Folge herunterladen")
        self.btn_dl_ep.clicked.connect(self._download_selected_episode)

        self.btn_toggle_played = QPushButton()
        self.btn_toggle_played.setObjectName("IconBtn")
        self.btn_toggle_played.setIcon(make_glyph_icon("check_circle", "#3a3a3c", 15))
        self.btn_toggle_played.setIconSize(QSize(15, 15))
        self.btn_toggle_played.setToolTip("Gespielt / Ungespielt")
        self.btn_toggle_played.clicked.connect(self._toggle_selected_episode_played)

        top_ep_bar.addWidget(self.ep_detail_title, 1)
        top_ep_bar.addWidget(self.btn_dl_ep)
        top_ep_bar.addWidget(self.btn_toggle_played)
        nf_layout.addLayout(top_ep_bar)

        self.shownotes_browser = QTextBrowser()
        self.shownotes_browser.setOpenExternalLinks(True)
        self.shownotes_browser.setStyleSheet(
            "border: 1px solid #e5e5ea; border-radius: 6px; background: #fafafa; padding: 8px;"
        )
        nf_layout.addWidget(self.shownotes_browser, 1)
        v_split.addWidget(notes_frame)
        v_split.setSizes([470, 170])
        self.podcast_view_stack.addWidget(v_split)

        self.podcast_grid = QListWidget()
        self.podcast_grid.setObjectName("CoverGrid")
        self.podcast_grid.setViewMode(QListView.ViewMode.IconMode)
        self.podcast_grid.setIconSize(QSize(152, 152))
        self.podcast_grid.setGridSize(QSize(184, 210))
        self.podcast_grid.setResizeMode(QListView.ResizeMode.Adjust)
        self.podcast_grid.setMovement(QListView.Movement.Static)
        self.podcast_grid.setWordWrap(True)
        self.podcast_grid.itemDoubleClicked.connect(self._on_podcast_grid_double_clicked)
        self.podcast_view_stack.addWidget(self.podcast_grid)

        # Seite 2 im Podcast-Stack: Originale iTunes-Podcast-Sendungsliste (Cover + Neueste Folge + Beschreibung)
        self.podcast_shows_list = QListWidget()
        self.podcast_shows_list.setObjectName("PodcastShowsList")
        self.podcast_shows_list.setAlternatingRowColors(True)
        self.podcast_shows_list.setSelectionMode(QListWidget.SelectionMode.SingleSelection)
        self.podcast_shows_list.setSpacing(0)
        self.podcast_shows_list.setStyleSheet(
            "QListWidget#PodcastShowsList { background: #ffffff; alternate-background-color: #f4f6fa; border: none; outline: 0; }"
            "QListWidget#PodcastShowsList::item { border-bottom: 1px solid #e6e6ee; padding: 0px; }"
            "QListWidget#PodcastShowsList::item:selected { background-color: #e8f1ff; }"
        )
        self.podcast_shows_list.itemDoubleClicked.connect(self._on_podcast_show_row_double_clicked)
        self.podcast_view_stack.addWidget(self.podcast_shows_list)

        v.addWidget(self.podcast_view_stack, 1)
        return page

    # ---------------- Klassische iTunes-Seitenleiste: MEDIATHEK (gleichberechtigt) -> GERÄTE -> LISTEN ----------------
    def reload_sidebar(self) -> None:
        self.sidebar.clear()

        lib_root = QTreeWidgetItem(self.sidebar, [tr("sidebar.library")])
        lib_root.setFlags(Qt.ItemFlag.ItemIsEnabled)
        pods = self.db.list_podcasts()
        total_unplayed_pods = sum(int(p.get("unplayed_count") or 0) for p in pods)

        for label, kind, glyph, count_badge in [
            (tr("sidebar.music"), "music", "music", 0),
            (tr("sidebar.movies"), "video", "video", 0),
            (tr("sidebar.audiobooks"), "audiobook", "audiobook", 0),
            (tr("sidebar.podcasts"), "podcasts", "podcast", total_unplayed_pods),
        ]:
            txt = f"{label}  {count_badge}" if count_badge > 0 else label
            it = QTreeWidgetItem(lib_root, [txt])
            it.setIcon(0, make_glyph_icon(glyph, "#515154", 16))
            it.setData(0, Qt.ItemDataRole.UserRole, ("media", kind))
            if kind == "podcasts" and pods:
                for p in pods:
                    unp = int(p.get("unplayed_count") or 0)
                    title = p["title"]
                    if len(title) > 17:
                        title = title[:16] + "…"
                    sub_it = QTreeWidgetItem(it, [f"{title}  {unp}" if unp > 0 else title])
                    sub_it.setIcon(0, make_glyph_icon("podcast", "#7c7c82", 14))
                    sub_it.setData(0, Qt.ItemDataRole.UserRole, ("podcast_sub", int(p["id"])))

        if self._devices_by_udid:
            dev_root = QTreeWidgetItem(self.sidebar, [tr("sidebar.devices")])
            dev_root.setFlags(Qt.ItemFlag.ItemIsEnabled)
            for udid, dev in self._devices_by_udid.items():
                glyph = "iphone" if dev.device_class == "ios_modern" else "ipod"
                batt_short = dev.battery_badge_short()
                short_name = dev.name.replace(" (Simulations-Vorschau)", "").replace(" (Vorschau)", "")
                if len(short_name) > 14:
                    short_name = short_name[:13] + "…"
                batt_suffix = f"  {batt_short}" if batt_short else ""
                it = QTreeWidgetItem(dev_root, [f"{short_name}{batt_suffix}"])
                it.setIcon(0, make_glyph_icon(glyph, "#515154", 16))
                it.setToolTip(0, f"{dev.name} · {dev.battery_status_label()}")
                it.setData(0, Qt.ItemDataRole.UserRole, ("device", udid))

        pls = self.db.list_playlists()
        if pls:
            pl_root = QTreeWidgetItem(self.sidebar, [tr("sidebar.playlists")])
            pl_root.setFlags(Qt.ItemFlag.ItemIsEnabled)
            for pl in pls:
                glyph = "smart_playlist" if pl.get("is_smart") else "playlist"
                it = QTreeWidgetItem(pl_root, [f"{pl['name']}  {pl['track_count']}"])
                it.setIcon(0, make_glyph_icon(glyph, "#515154", 16))
                it.setData(0, Qt.ItemDataRole.UserRole, ("playlist", int(pl["id"])))

        # Hauptsektionen ausklappen, Podcasts aber standardmäßig kompakt halten (kein übermäßiger Podcast-Fokus)
        for i in range(self.sidebar.topLevelItemCount()):
            top_it = self.sidebar.topLevelItem(i)
            top_it.setExpanded(True)
            for c in range(top_it.childCount()):
                ch_it = top_it.child(c)
                if self._current_view_mode == "podcasts" and self._current_podcast_id is not None:
                    ch_it.setExpanded(True)

    def _on_sidebar_clicked(self, item: QTreeWidgetItem, _col: int) -> None:
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        if not payload:
            return
        cat, val = payload
        if cat == "media":
            if val == "podcasts":
                self._current_podcast_id = None
                if self._podcast_display_style == "list":
                    self.set_podcast_display_style("shows_list")
                self.show_podcast_view(None)
            else:
                self._current_playlist_id = None
                self._album_filter = None
                self.show_media_view(str(val))
        elif cat == "podcast_sub":
            self.set_podcast_display_style("list")
            self.show_podcast_view(int(val))
        elif cat == "playlist":
            self._album_filter = None
            self.show_playlist_view(int(val))
        elif cat == "device":
            dev = self._devices_by_udid.get(str(val))
            if dev:
                self.device_page.load_device(dev)
                self.stack.setCurrentWidget(self.device_page)

    # ---------------- Ansichts-Umschaltung ----------------
    def _switch_active_display_style(self, style: str) -> None:
        if self.stack.currentWidget() == self.podcast_page:
            self.set_podcast_display_style(style)
        else:
            self.set_music_display_style(style)

    def set_music_display_style(self, style: str) -> None:
        self._music_display_style = style
        self.btn_music_list.setChecked(style == "list")
        self.btn_music_grid.setChecked(style == "grid")
        self.music_view_stack.setCurrentIndex(1 if style == "grid" else 0)
        self._populate_music_views()

    def set_podcast_display_style(self, style: str) -> None:
        self._podcast_display_style = style
        self.btn_pod_shows.setChecked(style == "shows_list")
        self.btn_pod_list.setChecked(style == "list")
        self.btn_pod_grid.setChecked(style == "grid")
        idx_map = {"list": 0, "grid": 1, "shows_list": 2}
        self.podcast_view_stack.setCurrentIndex(idx_map.get(style, 2))
        self.reload_podcast_view()

    def _back_to_podcast_shows_list(self) -> None:
        self._current_podcast_id = None
        self.clear_pod_show_btn.setVisible(False)
        self.set_podcast_display_style("shows_list")

    def _clear_album_filter(self) -> None:
        self._album_filter = None
        self.clear_album_btn.setVisible(False)
        self.set_music_display_style("grid")

    # ---------------- Musik-Ansichten ----------------
    def _update_media_table_headers(self) -> None:
        if self._current_view_mode == "video":
            headers = ["", tr("col.title"), tr("col.time"), tr("col.studio"), tr("col.show_season"), tr("col.genre"), tr("col.plays"), ""]
        elif self._current_view_mode == "audiobook":
            headers = ["", tr("col.title"), tr("col.time"), tr("col.author"), tr("col.series"), tr("col.genre"), tr("col.plays"), ""]
        else:
            headers = ["", tr("col.title"), tr("col.time"), tr("col.artist"), tr("col.album"), tr("col.genre"), tr("col.plays"), ""]
        self.tracks_table.setHorizontalHeaderLabels(headers)

    def show_media_view(self, media_kind: str) -> None:
        self._current_view_mode = media_kind
        self._current_playlist_id = None
        self.edit_smart_pl_btn.setVisible(False)
        titles = {
            "music": tr("sidebar.music"),
            "audiobook": tr("sidebar.audiobooks"),
            "video": tr("sidebar.movies"),
        }
        self.media_header_lbl.setText(titles.get(media_kind, tr("sidebar.library")))
        self._update_media_table_headers()
        self.stack.setCurrentWidget(self.music_page)
        self._populate_music_views()

    def show_playlist_view(self, playlist_id: int) -> None:
        self._current_view_mode = "playlist"
        self._current_playlist_id = playlist_id
        pl = self.db.get_playlist(playlist_id)
        is_smart = bool(pl and pl.get("is_smart"))
        self.edit_smart_pl_btn.setVisible(is_smart)
        self.media_header_lbl.setText(pl.get("name", "Liste") if pl else "Liste")
        self.stack.setCurrentWidget(self.music_page)
        self.set_music_display_style("list")

    # ---------------- 3-Spalten-Browser ----------------
    def toggle_column_browser(self, visible: bool) -> None:
        self._column_browser_visible = bool(visible)
        self.btn_col_browser.blockSignals(True)
        self.btn_col_browser.setChecked(self._column_browser_visible)
        self.btn_col_browser.blockSignals(False)
        self.act_col_browser.blockSignals(True)
        self.act_col_browser.setChecked(self._column_browser_visible)
        self.act_col_browser.blockSignals(False)

        if not self._column_browser_visible:
            self._col_genre_filter = None
            self._col_artist_filter = None
            self._col_album_filter = None
        else:
            if self._music_display_style != "list":
                self.set_music_display_style("list")
        self.column_browser_frame.setVisible(self._column_browser_visible and self._music_display_style == "list")
        self._populate_music_views()

    def _base_tracks_for_current_context(self) -> list[dict[str, Any]]:
        search = self.search_box.text()
        if self._current_playlist_id is not None:
            return self.db.list_tracks(playlist_id=self._current_playlist_id, search=search)
        return self.db.list_tracks(media_kind=self._current_view_mode, search=search)

    def _refresh_column_browser_lists(self, base_tracks: list[dict[str, Any]]) -> None:
        if not self._column_browser_visible:
            return
        self._updating_column_browser = True
        try:
            genres = sorted({(t.get("genre") or "").strip() for t in base_tracks if (t.get("genre") or "").strip()})
            self.col_genres_list.clear()
            all_g_item = QListWidgetItem(f"{tr('col.all_genres')} ({len(genres)})")
            all_g_item.setData(Qt.ItemDataRole.UserRole, None)
            self.col_genres_list.addItem(all_g_item)
            sel_g_row = 0
            for idx, g in enumerate(genres, start=1):
                it = QListWidgetItem(g)
                it.setData(Qt.ItemDataRole.UserRole, g)
                self.col_genres_list.addItem(it)
                if self._col_genre_filter == g:
                    sel_g_row = idx
            if sel_g_row == 0:
                self._col_genre_filter = None
            self.col_genres_list.setCurrentRow(sel_g_row)

            after_genre = [
                t for t in base_tracks if not self._col_genre_filter or (t.get("genre") or "").strip() == self._col_genre_filter
            ]
            artists = sorted({(t.get("artist") or "").strip() for t in after_genre if (t.get("artist") or "").strip()})
            self.col_artists_list.clear()
            all_ar_item = QListWidgetItem(f"{tr('col.all_artists')} ({len(artists)})")
            all_ar_item.setData(Qt.ItemDataRole.UserRole, None)
            self.col_artists_list.addItem(all_ar_item)
            sel_ar_row = 0
            for idx, ar in enumerate(artists, start=1):
                it = QListWidgetItem(ar)
                it.setData(Qt.ItemDataRole.UserRole, ar)
                self.col_artists_list.addItem(it)
                if self._col_artist_filter == ar:
                    sel_ar_row = idx
            if sel_ar_row == 0:
                self._col_artist_filter = None
            self.col_artists_list.setCurrentRow(sel_ar_row)

            after_artist = [
                t for t in after_genre if not self._col_artist_filter or (t.get("artist") or "").strip() == self._col_artist_filter
            ]
            albums = sorted({(t.get("album") or "").strip() for t in after_artist if (t.get("album") or "").strip()})
            self.col_albums_list.clear()
            all_al_item = QListWidgetItem(f"{tr('col.all_albums')} ({len(albums)})")
            all_al_item.setData(Qt.ItemDataRole.UserRole, None)
            self.col_albums_list.addItem(all_al_item)
            sel_al_row = 0
            for idx, al in enumerate(albums, start=1):
                it = QListWidgetItem(al)
                it.setData(Qt.ItemDataRole.UserRole, al)
                self.col_albums_list.addItem(it)
                if self._col_album_filter == al:
                    sel_al_row = idx
            if sel_al_row == 0:
                self._col_album_filter = None
            self.col_albums_list.setCurrentRow(sel_al_row)
        finally:
            self._updating_column_browser = False

    def _on_col_genre_changed(self, row: int) -> None:
        if self._updating_column_browser or row < 0:
            return
        it = self.col_genres_list.item(row)
        self._col_genre_filter = it.data(Qt.ItemDataRole.UserRole) if it else None
        self._col_artist_filter = None
        self._col_album_filter = None
        self._populate_tracks_table()

    def _on_col_artist_changed(self, row: int) -> None:
        if self._updating_column_browser or row < 0:
            return
        it = self.col_artists_list.item(row)
        self._col_artist_filter = it.data(Qt.ItemDataRole.UserRole) if it else None
        self._col_album_filter = None
        self._populate_tracks_table()

    def _on_col_album_changed(self, row: int) -> None:
        if self._updating_column_browser or row < 0:
            return
        it = self.col_albums_list.item(row)
        self._col_album_filter = it.data(Qt.ItemDataRole.UserRole) if it else None
        self._populate_tracks_table()

    def _populate_music_views(self) -> None:
        self.column_browser_frame.setVisible(self._column_browser_visible and self._music_display_style == "list")
        if self._music_display_style == "grid" and self._current_playlist_id is None:
            self._populate_album_grid()
        else:
            self._populate_tracks_table()

    def _populate_album_grid(self) -> None:
        self.clear_album_btn.setVisible(False)
        kind = self._current_view_mode if self._current_view_mode in ("music", "audiobook", "video") else "music"
        albums = self.db.list_albums(media_kind=kind, search=self.search_box.text())
        self.album_grid.clear()
        for alb in albums:
            album_title = alb["album"] or "Album"
            artist = alb["artist"] or ""
            cnt = int(alb.get("track_count") or 0)
            icon = make_cover_icon(
                album_title,
                artist,
                alb.get("artwork_path") or "",
                size=152,
                badge_text=str(cnt) if cnt > 1 else "",
            )
            label = f"{album_title}\n{artist}" if artist else album_title
            it = QListWidgetItem(icon, label)
            it.setData(Qt.ItemDataRole.UserRole, (album_title, artist))
            it.setToolTip(f"{album_title} · {artist}")
            self.album_grid.addItem(it)

        self.summary_stats_lbl.setText(f"{len(albums)}" if albums else "")

    def _on_album_grid_double_clicked(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.ItemDataRole.UserRole)
        if not data:
            return
        album_title, artist = data
        self._album_filter = (album_title, artist)
        self.media_header_lbl.setText(album_title)
        self.clear_album_btn.setVisible(True)
        self.set_music_display_style("list")

    def _populate_tracks_table(self) -> None:
        base_tracks = self._base_tracks_for_current_context()
        if self._column_browser_visible:
            self._refresh_column_browser_lists(base_tracks)

        tracks = base_tracks
        if self._album_filter is not None:
            alb_name, _art = self._album_filter
            tracks = [t for t in tracks if (t.get("album") or "") == alb_name]

        if self._column_browser_visible:
            if self._col_genre_filter:
                tracks = [t for t in tracks if (t.get("genre") or "").strip() == self._col_genre_filter]
            if self._col_artist_filter:
                tracks = [t for t in tracks if (t.get("artist") or "").strip() == self._col_artist_filter]
            if self._col_album_filter:
                tracks = [t for t in tracks if (t.get("album") or "").strip() == self._col_album_filter]

        self._displayed_tracks = tracks
        self.tracks_table.blockSignals(True)
        self.tracks_table.setRowCount(len(tracks))
        total_sec = 0.0
        rating_cache = {i: make_rating_icon(i) for i in range(6)}

        for r, t in enumerate(tracks):
            total_sec += float(t.get("duration_sec") or 0)

            chk_item = QTableWidgetItem()
            chk_item.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            chk_item.setCheckState(Qt.CheckState.Checked if t.get("checked", 1) else Qt.CheckState.Unchecked)
            chk_item.setData(Qt.ItemDataRole.UserRole, int(t["id"]))
            self.tracks_table.setItem(r, 0, chk_item)

            self.tracks_table.setItem(r, 1, QTableWidgetItem(t["title"]))
            dur_it = QTableWidgetItem(_fmt_duration(float(t.get("duration_sec") or 0)))
            dur_it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tracks_table.setItem(r, 2, dur_it)
            self.tracks_table.setItem(r, 3, QTableWidgetItem(t.get("artist") or ""))
            self.tracks_table.setItem(r, 4, QTableWidgetItem(t.get("album") or ""))
            self.tracks_table.setItem(r, 5, QTableWidgetItem(t.get("genre") or ""))

            plays = int(t.get("play_count") or 0)
            pc_it = QTableWidgetItem(str(plays) if plays > 0 else "")
            pc_it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tracks_table.setItem(r, 6, pc_it)

            rating_val = max(0, min(5, int(t.get("rating") or 0)))
            rate_it = QTableWidgetItem("")
            if rating_val > 0:
                rate_it.setIcon(rating_cache[rating_val])
            self.tracks_table.setItem(r, 7, rate_it)

        self.tracks_table.blockSignals(False)
        self.summary_stats_lbl.setText(
            f"{len(tracks)} · {_fmt_duration(total_sec)}" if tracks else ""
        )

    # ---------------- Podcast-Ansicht ----------------
    def show_podcast_view(self, podcast_id: Optional[int]) -> None:
        self._current_view_mode = "podcasts"
        self._current_podcast_id = podcast_id
        self.stack.setCurrentWidget(self.podcast_page)
        self.reload_podcast_view()

    def reload_podcast_view(self) -> None:
        self.clear_pod_show_btn.setVisible(self._current_podcast_id is not None and self._podcast_display_style == "list")

        if self._podcast_display_style == "shows_list":
            self.pod_header_lbl.setText(tr("sidebar.podcasts"))
            self.pod_settings_bar.setVisible(False)
            self.podcast_view_stack.setCurrentIndex(2)
            self._populate_podcast_shows_rich_list()
            return

        if self._podcast_display_style == "grid":
            self.pod_header_lbl.setText(tr("sidebar.podcasts"))
            self.pod_settings_bar.setVisible(False)
            self.podcast_view_stack.setCurrentIndex(1)
            pods = self.db.list_podcasts()
            q = self.search_box.text().strip().lower()
            if q:
                pods = [p for p in pods if q in p["title"].lower() or q in (p.get("author") or "").lower()]
            self.podcast_grid.clear()
            for p in pods:
                unp = int(p.get("unplayed_count") or 0)
                badge = str(unp) if unp > 0 else ""
                icon = make_cover_icon(
                    p["title"],
                    p.get("author") or "",
                    p.get("artwork_local") or "",
                    size=152,
                    badge_text=badge,
                )
                it = QListWidgetItem(icon, p["title"])
                it.setData(Qt.ItemDataRole.UserRole, int(p["id"]))
                self.podcast_grid.addItem(it)
            self.summary_stats_lbl.setText(f"{len(pods)}" if pods else "")
            return

        pid = self._current_podcast_id
        if pid is not None:
            pod = self.db.get_podcast(pid)
            if pod:
                self.pod_header_lbl.setText(pod["title"])
                self.pod_settings_bar.setVisible(True)
                self.pod_auto_dl_chk.setChecked(bool(pod["auto_download"]))
                self.pod_delete_played_chk.setChecked(bool(pod["delete_played"]))
                idx = self.pod_keep_combo.findData(pod["keep_rule"])
                if idx >= 0:
                    self.pod_keep_combo.setCurrentIndex(idx)
            else:
                self._current_podcast_id = None
                self.pod_settings_bar.setVisible(False)
        else:
            self.pod_header_lbl.setText(tr("sidebar.podcasts"))
            self.pod_settings_bar.setVisible(False)

        eps = self.db.list_episodes(
            podcast_id=self._current_podcast_id,
            only_unplayed=self.only_unplayed_chk.isChecked(),
            search=self.search_box.text(),
        )
        self._displayed_episodes = eps
        active_job_map = {j.episode_id: j for j in self.download_mgr.list_jobs()}
        self.episodes_table.setRowCount(len(eps))

        unread_icon = make_glyph_icon("dot_unread", "#007aff", 12)
        ico_local = make_glyph_icon("check_circle", "#34c759", 15)
        ico_dl = make_glyph_icon("download", "#007aff", 15)
        ico_cloud = make_glyph_icon("cloud", "#86868b", 15)

        for r, ep in enumerate(eps):
            eid = int(ep["id"])
            dot_it = QTableWidgetItem("")
            if not ep.get("played"):
                dot_it.setIcon(unread_icon)
            self.episodes_table.setItem(r, 0, dot_it)
            self.episodes_table.setItem(r, 1, QTableWidgetItem(ep["title"]))
            self.episodes_table.setItem(r, 2, QTableWidgetItem(ep.get("podcast_title") or ""))
            self.episodes_table.setItem(r, 3, QTableWidgetItem((ep.get("pub_date") or "")[:10]))
            dur_it = QTableWidgetItem(_fmt_duration(float(ep.get("duration_sec") or 0)))
            dur_it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.episodes_table.setItem(r, 4, dur_it)

            # Reine Symbol-Statusspalte (Lokal vs. Cloud/Stream vs. Lädt)
            job = active_job_map.get(eid)
            sz = _fmt_size(int(ep.get("file_size") or 0))
            st_it = QTableWidgetItem("")
            if ep.get("downloaded") and ep.get("local_path"):
                st_it.setIcon(ico_local)
                st_it.setToolTip(f"Lokal ({sz})" if sz else "Lokal")
            elif job and job.status in ("downloading", "queued"):
                pct = int(min(100, round((job.bytes_done / max(1, job.bytes_total)) * 100))) if job.bytes_total > 0 else 0
                st_it.setIcon(ico_dl)
                if pct > 0:
                    st_it.setText(f"{pct}%")
                st_it.setToolTip("Lädt…")
            else:
                st_it.setIcon(ico_cloud)
                st_it.setToolTip(f"Stream ({sz})" if sz else "Stream")
            self.episodes_table.setItem(r, 5, st_it)

        dl_cnt = sum(1 for e in eps if e.get("downloaded"))
        self.summary_stats_lbl.setText(f"{dl_cnt} / {len(eps)}" if eps else "")

    def _on_podcast_grid_double_clicked(self, item: QListWidgetItem) -> None:
        pid = item.data(Qt.ItemDataRole.UserRole)
        if pid is not None:
            self._current_podcast_id = int(pid)
            self.set_podcast_display_style("list")

    def _on_podcast_show_row_double_clicked(self, item: QListWidgetItem) -> None:
        pid = item.data(Qt.ItemDataRole.UserRole)
        if pid is not None:
            self._current_podcast_id = int(pid)
            self.set_podcast_display_style("list")

    def _play_podcast_episode_by_dict(self, ep: dict[str, Any], artwork_local: str = "") -> None:
        src = (
            ep["local_path"]
            if (ep.get("downloaded") and ep.get("local_path") and Path(ep["local_path"]).exists())
            else ep["audio_url"]
        )
        self._playing_episode_id = int(ep["id"])
        self._set_now_playing_ui(ep["title"], ep.get("podcast_title") or "", artwork_local)
        self.player.play_source(src, float(ep.get("duration_sec") or 0), float(ep.get("playback_position_sec") or 0))

    def _populate_podcast_shows_rich_list(self) -> None:
        """Baut die klassische iTunes-Podcast-Listenansicht auf:
        Großes Cover links · Sendungstitel, Autor & Ungespielt-Badge · Neueste Folge (Datum + Dauer) · Beschreibung + Direkt-Play."""
        pods = self.db.list_podcasts()
        q = self.search_box.text().strip().lower()
        if q:
            pods = [
                p
                for p in pods
                if q in p["title"].lower()
                or q in (p.get("author") or "").lower()
                or q in (p.get("description") or "").lower()
            ]
        if self.only_unplayed_chk.isChecked():
            pods = [p for p in pods if int(p.get("unplayed_count") or 0) > 0]

        self.podcast_shows_list.clear()
        for pod in pods:
            pid = int(pod["id"])
            eps = self.db.list_episodes(podcast_id=pid, only_unplayed=self.only_unplayed_chk.isChecked())
            if not eps:
                eps = self.db.list_episodes(podcast_id=pid)
            latest_ep = eps[0] if eps else None

            row_widget = QWidget()
            row_widget.setStyleSheet("background: transparent;")
            h = QHBoxLayout(row_widget)
            h.setContentsMargins(18, 13, 18, 13)
            h.setSpacing(16)

            # 1. Großes Podcast-Cover links (88x88 px, abgerundet wie in iTunes)
            art_path = pod.get("artwork_local") or ""
            cov_lbl = QLabel(row_widget)
            cov_lbl.setFixedSize(88, 88)
            cov_lbl.setPixmap(
                make_cover_pixmap(pod["title"], pod.get("author") or "", art_path, size=88, radius=10)
            )
            h.addWidget(cov_lbl, 0, Qt.AlignmentFlag.AlignTop)

            # 2. Mittlere Spalte: Sendung + Autor + Neueste Folge + Beschreibung
            mid_v = QVBoxLayout()
            mid_v.setContentsMargins(0, 0, 0, 0)
            mid_v.setSpacing(4)

            top_line = QHBoxLayout()
            top_line.setSpacing(8)
            show_title_lbl = QLabel(pod["title"], row_widget)
            show_title_lbl.setStyleSheet("font-size: 15px; font-weight: 700; color: #1d1d1f;")
            top_line.addWidget(show_title_lbl)

            if pod.get("author"):
                auth_lbl = QLabel(f"·  {pod['author']}", row_widget)
                auth_lbl.setStyleSheet("font-size: 12px; color: #545458; font-weight: 500;")
                top_line.addWidget(auth_lbl)

            unp = int(pod.get("unplayed_count") or 0)
            if unp > 0:
                badge_lbl = QLabel(f"{unp} {tr('pod.unplayed_badge')}", row_widget)
                badge_lbl.setStyleSheet(
                    "background: #e6f0ff; color: #004ea8; border-radius: 9px; padding: 2px 8px; font-size: 11px; font-weight: 600;"
                )
                top_line.addWidget(badge_lbl)

            if pod.get("category"):
                cat_lbl = QLabel(str(pod["category"]), row_widget)
                cat_lbl.setStyleSheet(
                    "background: #efeff4; color: #545458; border-radius: 8px; padding: 2px 8px; font-size: 11px;"
                )
                top_line.addWidget(cat_lbl)

            top_line.addStretch()
            mid_v.addLayout(top_line)

            if latest_ep:
                ep_row = QHBoxLayout()
                ep_row.setSpacing(6)
                if not latest_ep.get("played"):
                    dot = QLabel(row_widget)
                    dot.setFixedSize(10, 10)
                    dot.setPixmap(make_glyph_icon("dot_unread", "#0066d6", 10).pixmap(10, 10))
                    ep_row.addWidget(dot)

                pub_short = (latest_ep.get("pub_date") or "")[:10]
                dur_str = _fmt_duration(float(latest_ep.get("duration_sec") or 0))
                meta_bits = " · ".join(x for x in (pub_short, dur_str) if x and x != "0:00")
                ep_txt = f"{tr('pod.latest_ep')}: {latest_ep['title']}"
                if meta_bits:
                    ep_txt += f"  ({meta_bits})"
                ep_lbl = QLabel(ep_txt, row_widget)
                ep_lbl.setStyleSheet("font-size: 12.5px; font-weight: 600; color: #004ea8;")
                ep_row.addWidget(ep_lbl, 1)
                mid_v.addLayout(ep_row)

                raw_desc = (
                    (latest_ep.get("description") or latest_ep.get("subtitle") or pod.get("description") or "")
                    .replace("\n", " ")
                    .strip()
                )
            else:
                raw_desc = (pod.get("description") or "").replace("\n", " ").strip()

            if len(raw_desc) > 235:
                raw_desc = raw_desc[:232].rstrip() + "…"
            desc_lbl = QLabel(raw_desc, row_widget)
            desc_lbl.setWordWrap(True)
            desc_lbl.setStyleSheet("font-size: 12px; color: #48484a;")
            mid_v.addWidget(desc_lbl)
            mid_v.addStretch()
            h.addLayout(mid_v, 1)

            # 3. Rechte Aktions-Spalte: Neueste Folge direkt abspielen + Alle Folgen öffnen
            act_col = QVBoxLayout()
            act_col.setContentsMargins(0, 4, 0, 4)
            act_col.setSpacing(6)

            if latest_ep is not None:
                play_ep_btn = QPushButton(row_widget)
                play_ep_btn.setObjectName("PrimaryBtn")
                play_ep_btn.setFixedSize(34, 30)
                play_ep_btn.setStyleSheet(
                    "QPushButton { background-color: #0066d6; border: 1px solid #0058ba; border-radius: 7px; padding: 0px; min-height: 28px; min-width: 32px; }"
                    "QPushButton:hover { background-color: #0055b8; }"
                )
                play_ep_btn.setIcon(make_glyph_icon("play", "#ffffff", 15))
                play_ep_btn.setIconSize(QSize(15, 15))
                play_ep_btn.setToolTip(tr("pod.play_latest"))
                play_ep_btn.clicked.connect(
                    lambda _chk=False, e=latest_ep, a=art_path: self._play_podcast_episode_by_dict(e, a)
                )
                act_col.addWidget(play_ep_btn)

            open_eps_btn = QPushButton(row_widget)
            open_eps_btn.setObjectName("IconBtn")
            open_eps_btn.setFixedSize(34, 30)
            open_eps_btn.setStyleSheet(
                "QPushButton { background-color: #efeff4; border: 1px solid #d6d6df; border-radius: 7px; padding: 0px; min-height: 28px; min-width: 32px; }"
                "QPushButton:hover { background-color: #e2e2ec; }"
            )
            open_eps_btn.setIcon(make_glyph_icon("list_view", "#3a3a3c", 15))
            open_eps_btn.setIconSize(QSize(15, 15))
            open_eps_btn.setToolTip(tr("pod.open_episodes"))
            open_eps_btn.clicked.connect(
                lambda _chk=False, p_id=pid: (setattr(self, "_current_podcast_id", p_id), self.set_podcast_display_style("list"))
            )
            act_col.addWidget(open_eps_btn)
            act_col.addStretch()
            h.addLayout(act_col)

            item = QListWidgetItem(self.podcast_shows_list)
            item.setData(Qt.ItemDataRole.UserRole, pid)
            item.setSizeHint(QSize(560, 124))
            self.podcast_shows_list.setItemWidget(item, row_widget)

        self.summary_stats_lbl.setText(f"{len(pods)}" if pods else "")

    # ---------------- MiniPlayer ----------------
    def enter_mini_player(self) -> None:
        self.mini_player.show()
        self.mini_player.raise_()
        self.hide()

    def exit_mini_player(self) -> None:
        self.mini_player.hide()
        self.show()
        self.raise_()
        self.activateWindow()

    def _quit_completely(self) -> None:
        self._force_quit = True
        self.mini_player.close()
        if self.tray_icon:
            self.tray_icon.hide()
        QApplication.quit()

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self._force_quit and self.download_mgr.active_count > 0 and self.tray_icon is not None:
            event.ignore()
            self.hide()
            self.tray_icon.showMessage(
                "TuneSync",
                f"{self.download_mgr.active_count} Downloads aktiv.",
            )
            return
        self.mini_player.hide()
        super().closeEvent(event)

    # ---------------- Hintergrund-Downloads ----------------
    def _connect_download_signals(self) -> None:
        self.download_mgr.queue_changed.connect(self._update_download_indicators)
        self.download_mgr.job_progress.connect(self._on_bg_download_progress)
        self.download_mgr.job_finished.connect(self._on_bg_download_finished)
        self.download_mgr.job_failed.connect(self._on_bg_download_failed)

    def _update_download_indicators(self) -> None:
        active = self.download_mgr.active_count
        has_jobs = len(self.download_mgr.list_jobs()) > 0
        self.dl_activity_btn.setVisible(active > 0 or has_jobs)
        self.dl_activity_btn.setIcon(
            make_glyph_icon("download", "#007aff" if active > 0 else "#3a3a3c", 16)
        )
        self.dl_activity_btn.setToolTip(f"{tr('dl.title')} ({active})" if active > 0 else tr("tip.downloads"))
        self.bg_dl_bar.setVisible(active > 0)
        if active > 0:
            self.bg_dl_bar.setValue(self.download_mgr.overall_progress_percent())

    def _on_bg_download_progress(self, _eid: int, _done: int, _tot: int) -> None:
        self.bg_dl_bar.setVisible(True)
        self.bg_dl_bar.setValue(self.download_mgr.overall_progress_percent())
        if self.stack.currentWidget() == self.podcast_page and self._podcast_display_style == "list":
            self.reload_podcast_view()

    def _on_bg_download_finished(self, _eid: int, title: str, _path: str) -> None:
        self.status_lbl.setText(title)
        self._update_download_indicators()
        self.reload_sidebar()
        if self.stack.currentWidget() == self.podcast_page:
            self.reload_podcast_view()

    def _on_bg_download_failed(self, _eid: int, title: str, err: str) -> None:
        self.status_lbl.setText(f"{title}: {err}")
        self._update_download_indicators()
        if self.stack.currentWidget() == self.podcast_page:
            self.reload_podcast_view()

    def open_downloads_dialog(self) -> None:
        if self._downloads_dlg is None:
            self._downloads_dlg = DownloadsActivityDialog(self.download_mgr, self)
        self._downloads_dlg.refresh()
        self._downloads_dlg.show()
        self._downloads_dlg.raise_()

    # ---------------- Interaktionen & Kontextmenüs ----------------
    def _on_search_changed(self, _txt: str) -> None:
        if self.stack.currentWidget() == self.podcast_page:
            self.reload_podcast_view()
        elif self.stack.currentWidget() == self.music_page:
            self._populate_music_views()

    def _on_track_item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() == 0:
            tid = item.data(Qt.ItemDataRole.UserRole)
            if tid is not None:
                self.db.set_track_checked(int(tid), item.checkState() == Qt.CheckState.Checked)

    def _set_now_playing_ui(self, title: str, subtitle: str, artwork_path: str = "") -> None:
        self.lcd_title.setText(title)
        self.lcd_sub.setText(subtitle)
        self.lcd_cover_lbl.setPixmap(make_cover_pixmap(title, subtitle, artwork_path, size=38, radius=6))
        self.mini_player.update_now_playing(title, subtitle, artwork_path)

    def _on_track_double_clicked(self, row: int, _col: int) -> None:
        if 0 <= row < len(self._displayed_tracks):
            t = self._displayed_tracks[row]
            self._playing_episode_id = None
            sub = " · ".join(p for p in (t.get("artist") or "", t.get("album") or "") if p)
            self._set_now_playing_ui(t["title"], sub, t.get("artwork_path") or "")
            self.player.play_source(t["file_path"], float(t.get("duration_sec") or 0))
            self.db.increment_play_count(int(t["id"]))
            self._populate_tracks_table()

    def _tracks_context_menu(self, pos) -> None:
        row = self.tracks_table.rowAt(pos.y())
        if row < 0 or row >= len(self._displayed_tracks):
            return
        track = self._displayed_tracks[row]
        menu = QMenu(self)

        play_act = menu.addAction(tr("ctx.play"))
        play_act.triggered.connect(lambda: self._on_track_double_clicked(row, 0))

        info_act = menu.addAction(tr("ctx.info"))
        info_act.triggered.connect(lambda: self._open_track_info(int(track["id"])))

        pl_menu = menu.addMenu(tr("ctx.add_to_playlist"))
        for pl in self.db.list_playlists():
            if pl.get("is_smart"):
                continue
            pid = int(pl["id"])
            act = pl_menu.addAction(pl["name"])
            act.triggered.connect(lambda _chk=False, p_id=pid, t_id=int(track["id"]): self._add_to_playlist(p_id, t_id))

        rate_menu = menu.addMenu(tr("ctx.rating"))
        for stars in range(0, 6):
            lbl = f"{stars} / 5" if stars else "—"
            act = rate_menu.addAction(lbl)
            act.triggered.connect(lambda _chk=False, s=stars, t_id=int(track["id"]): self._rate_track(t_id, s))

        menu.addSeparator()
        del_act = menu.addAction(tr("ctx.delete"))
        del_act.triggered.connect(lambda: self._remove_track(int(track["id"])))
        menu.exec(self.tracks_table.viewport().mapToGlobal(pos))

    def _add_to_playlist(self, playlist_id: int, track_id: int) -> None:
        self.db.add_track_to_playlist(playlist_id, track_id)
        self.reload_sidebar()

    def _rate_track(self, track_id: int, stars: int) -> None:
        self.db.set_track_rating(track_id, stars)
        self._populate_tracks_table()

    def _remove_track(self, track_id: int) -> None:
        self.db.delete_track(track_id)
        self._populate_music_views()

    # ---------------- Podcast-Aktionen ----------------
    def open_podcast_directory(self) -> None:
        dlg = PodcastDirectoryDialog(self.podcast_engine, self)
        dlg.podcast_subscribed.connect(self._on_podcast_added)
        dlg.exec()

    def _on_podcast_added(self, info: dict[str, Any]) -> None:
        queued_ids = info.get("queued_episode_ids") or []
        if queued_ids:
            self.download_mgr.enqueue_many([int(x) for x in queued_ids])
        self.reload_sidebar()
        self.show_podcast_view(None)

    def _on_episode_selected(self) -> None:
        row = self.episodes_table.currentRow()
        if 0 <= row < len(self._displayed_episodes):
            ep = self._displayed_episodes[row]
            self.ep_detail_title.setText(ep["title"])
            self.shownotes_browser.setPlainText(ep.get("description") or ep.get("subtitle") or "")

    def _on_episode_double_clicked(self, row: int, _col: int) -> None:
        if 0 <= row < len(self._displayed_episodes):
            ep = self._displayed_episodes[row]
            src = ep["local_path"] if (ep.get("downloaded") and ep.get("local_path") and Path(ep["local_path"]).exists()) else ep["audio_url"]
            self._playing_episode_id = int(ep["id"])
            pod = self.db.get_podcast(int(ep["podcast_id"])) if ep.get("podcast_id") else None
            art = (pod.get("artwork_local") or "") if pod else ""
            self._set_now_playing_ui(ep["title"], ep.get("podcast_title") or "", art)
            self.player.play_source(src, float(ep.get("duration_sec") or 0), float(ep.get("playback_position_sec") or 0))

    def _episodes_context_menu(self, pos) -> None:
        row = self.episodes_table.rowAt(pos.y())
        if row < 0 or row >= len(self._displayed_episodes):
            return
        self.episodes_table.selectRow(row)
        ep = self._displayed_episodes[row]
        menu = QMenu(self)
        menu.addAction("Abspielen", lambda: self._on_episode_double_clicked(row, 0))
        menu.addAction("Laden", self._download_selected_episode)
        menu.addAction("Gespielt / Ungespielt", self._toggle_selected_episode_played)
        if ep.get("downloaded"):
            menu.addSeparator()
            menu.addAction("Download löschen", lambda: self._remove_episode_download(int(ep["id"])))
        menu.exec(self.episodes_table.viewport().mapToGlobal(pos))

    def _download_selected_episode(self) -> None:
        row = self.episodes_table.currentRow()
        if row < 0 or row >= len(self._displayed_episodes):
            return
        ep = self._displayed_episodes[row]
        if self.download_mgr.enqueue(int(ep["id"])):
            self.reload_podcast_view()

    def _remove_episode_download(self, ep_id: int) -> None:
        self.podcast_engine.delete_episode_download(ep_id)
        self.reload_podcast_view()

    def _toggle_selected_episode_played(self) -> None:
        row = self.episodes_table.currentRow()
        if row < 0 or row >= len(self._displayed_episodes):
            return
        ep = self._displayed_episodes[row]
        new_played = not bool(ep.get("played"))
        self.db.mark_episode_played(int(ep["id"]), new_played, 0.0)
        if ep.get("podcast_id"):
            self.podcast_engine.apply_retention_policy(int(ep["podcast_id"]))
        self.reload_podcast_view()
        self.reload_sidebar()

    def _save_selected_podcast_rules(self) -> None:
        if self._current_podcast_id is None:
            return
        self.db.update_podcast_settings(
            self._current_podcast_id,
            self.pod_auto_dl_chk.isChecked(),
            str(self.pod_keep_combo.currentData()),
            self.pod_delete_played_chk.isChecked(),
        )
        self.podcast_engine.apply_retention_policy(self._current_podcast_id)
        self.reload_podcast_view()

    def _unsubscribe_current_podcast(self) -> None:
        if self._current_podcast_id is None:
            return
        ans = QMessageBox.question(
            self,
            "Deabonnieren",
            "Sendung entfernen?",
        )
        if ans != QMessageBox.StandardButton.Yes:
            return
        paths = self.db.delete_podcast(self._current_podcast_id)
        for p in paths:
            Path(p).unlink(missing_ok=True)
        self._current_podcast_id = None
        self.reload_sidebar()
        self.show_podcast_view(None)

    def trigger_podcast_refresh(self, podcast_id: Optional[int] = None) -> None:
        if self._refresh_worker and self._refresh_worker.isRunning():
            return
        self.status_lbl.setText("Aktualisiere…")
        self._refresh_worker = PodcastRefreshWorker(self.podcast_engine, podcast_id)
        self._refresh_worker.progress.connect(
            lambda c, t, title: self.status_lbl.setText(f"{c}/{t} · {title}")
        )
        self._refresh_worker.episodes_to_enqueue.connect(
            lambda ids: self.download_mgr.enqueue_many([int(x) for x in ids])
        )
        self._refresh_worker.finished_all.connect(self._on_podcasts_refreshed)
        self._refresh_worker.start()

    def _on_podcasts_refreshed(self, summaries: list[dict[str, Any]]) -> None:
        new_cnt = sum(int(s.get("new_episodes") or 0) for s in summaries)
        self.status_lbl.setText(f"+{new_cnt}" if new_cnt else "")
        self.reload_sidebar()
        if self.stack.currentWidget() == self.podcast_page:
            self.reload_podcast_view()

    # ---------------- Datei- & Playlist-Dialoge ----------------
    def _import_files_dialog(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            tr("menu.add_files"),
            str(Path.home()),
            "Media (*.mp3 *.m4a *.aac *.flac *.ogg *.opus *.wav *.m4b *.mp4 *.m4v *.mov *.mkv *.avi *.webm)",
        )
        count = 0
        for f in files:
            if self.library_mgr.import_file(f) is not None:
                count += 1
        if count:
            self._populate_music_views()

    def _import_folder_dialog(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Ordner", str(Path.home()))
        if not folder:
            return
        self.library_mgr.scan_directory(
            folder,
            progress_cb=lambda c, t, fn: self.status_lbl.setText(f"{c}/{t} · {fn}"),
        )
        self.status_lbl.setText("")
        self._populate_music_views()

    def _create_playlist_dialog(self) -> None:
        name, ok = QInputDialog.getText(self, "Neue Liste", "Name:")
        if ok and name.strip():
            pid = self.db.create_playlist(name.strip())
            self.reload_sidebar()
            self.show_playlist_view(pid)

    def open_smart_playlist_dialog(self, playlist_id: Optional[int] = None) -> None:
        dlg = SmartPlaylistDialog(self.db, playlist_id=playlist_id, parent=self)
        if dlg.exec() and dlg.created_or_updated_id is not None:
            self.reload_sidebar()
            self.show_playlist_view(dlg.created_or_updated_id)

    def open_selected_track_info(self) -> None:
        row = self.tracks_table.currentRow()
        if 0 <= row < len(self._displayed_tracks):
            self._open_track_info(int(self._displayed_tracks[row]["id"]))
        elif self._displayed_tracks:
            self._open_track_info(int(self._displayed_tracks[0]["id"]))

    def _open_track_info(self, track_id: int) -> None:
        dlg = TrackInfoDialog(self.db, self.library_mgr, track_id, parent=self)
        if dlg.exec():
            self.reload_sidebar()
            self._populate_music_views()

    def open_equalizer_dialog(self) -> None:
        dlg = EqualizerDialog(self.db, self.player, parent=self)
        dlg.exec()

    def open_settings_dialog(self) -> None:
        dlg = SettingsDialog(self.db, parent=self)
        dlg.language_changed.connect(self.retranslate_ui)
        dlg.exec()

    def retranslate_ui(self, _lang: Optional[str] = None) -> None:
        """Aktualisiert sämtliche Menüs, Seitenleisten, Tabellenköpfe, Tooltips und Unterpanels live auf DE oder EN."""
        self._build_menubar()
        self.prev_btn.setToolTip(tr("tip.prev"))
        self.play_btn.setToolTip(tr("tip.play_pause"))
        self.next_btn.setToolTip(tr("tip.next"))
        self.skip_back_btn.setToolTip(tr("tip.skip_back"))
        self.skip_fwd_btn.setToolTip(tr("tip.skip_fwd"))
        self.speed_btn.setToolTip(tr("tip.speed"))
        self.vol_slider.setToolTip(tr("tip.volume"))
        self.eq_btn.setToolTip(tr("tip.equalizer"))
        self.mini_btn.setToolTip(tr("tip.miniplayer"))
        self.dl_activity_btn.setToolTip(tr("tip.downloads"))
        self.settings_btn.setToolTip(tr("tip.settings"))
        self.search_box.setToolTip(tr("tip.search"))
        self.add_source_btn.setToolTip(tr("sidebar.new"))
        self.btn_col_browser.setToolTip(tr("tip.columns"))
        self.btn_music_list.setToolTip(tr("tip.list_view"))
        self.btn_music_grid.setToolTip(tr("tip.grid_view"))
        self.clear_album_btn.setToolTip(tr("tip.back_albums"))
        self.edit_smart_pl_btn.setToolTip(tr("tip.edit_rules"))
        self.only_unplayed_chk.setToolTip(tr("tip.only_unplayed"))
        self.btn_pod_shows.setToolTip(tr("tip.pod_shows_list"))
        self.btn_pod_list.setToolTip(tr("tip.pod_ep_table"))
        self.btn_pod_grid.setToolTip(tr("tip.pod_grid"))
        self.clear_pod_show_btn.setToolTip(tr("tip.back_albums"))
        self.btn_dl_ep.setToolTip(tr("tip.download_ep"))
        self.btn_toggle_played.setToolTip(tr("tip.toggle_played"))

        self.episodes_table.setHorizontalHeaderLabels(
            ["", tr("col.episode"), tr("col.podcast"), tr("col.date"), tr("col.time"), ""]
        )
        self._update_media_table_headers()
        self.device_page.retranslate_ui()
        if self.device_page._device is not None:
            self.device_page.load_device(self.device_page._device)

        self.reload_sidebar()
        if self._current_view_mode == "podcasts":
            self.reload_podcast_view()
        elif self._current_view_mode == "playlist" and self._current_playlist_id is not None:
            self.show_playlist_view(self._current_playlist_id)
        else:
            self.show_media_view(self._current_view_mode)

    def open_cd_rip_dialog(self) -> None:
        detected_cd = self.library_mgr.detect_audio_cd_device() or "/dev/cdrom"
        src, ok = QInputDialog.getText(self, "CD-Import", "Laufwerk:", text=detected_cd)
        if not ok or not src.strip():
            return
        album_title, ok2 = QInputDialog.getText(self, "Album", "Name:", text="Audio-CD")
        if not ok2:
            return
        dest_dir = QFileDialog.getExistingDirectory(self, "Zielordner", str(Path.home() / "Musik"))
        if not dest_dir:
            return
        imported, msg = self.library_mgr.rip_audio_cd(
            output_dir=dest_dir,
            album_artist="Audio-CD",
            album_title=album_title.strip() or "Audio-CD",
            bitrate_kbps=256,
            device_path=src.strip(),
            progress_cb=lambda st: self.status_lbl.setText(st),
        )
        self.status_lbl.setText("")
        if imported > 0:
            self._populate_music_views()
        else:
            QMessageBox.warning(self, "CD-Import", msg)

    def _on_cycle_speed(self) -> None:
        new_rate = self.player.cycle_playback_rate()
        self.speed_btn.setText(f"{new_rate:g}×")

    def _export_opml_dialog(self) -> None:
        dest, _ = QFileDialog.getSaveFileName(self, "OPML", "podcasts.opml", "OPML (*.opml)")
        if dest:
            self.podcast_engine.export_opml(dest)

    def _on_device_sync_completed(self, _msg: str) -> None:
        self.reload_sidebar()
        if self.stack.currentWidget() == self.podcast_page:
            self.reload_podcast_view()
        elif self.stack.currentWidget() == self.music_page:
            self._populate_music_views()

    # ---------------- Player-Anbindung ----------------
    def _connect_player_signals(self) -> None:
        self._cur_duration = 0.0
        self.player.state_changed.connect(
            lambda st: self.play_btn.setIcon(
                make_glyph_icon("pause" if st == "playing" else "play", "#ffffff", 17)
            )
        )
        self.player.duration_changed.connect(self._on_player_duration)
        self.player.position_changed.connect(self._on_player_pos)
        self.player.track_finished.connect(self._on_track_finished)

    def _on_player_duration(self, dur: float) -> None:
        self._cur_duration = max(0.0, dur)
        self.time_tot_lbl.setText(_fmt_duration(self._cur_duration))

    def _on_player_pos(self, pos: float) -> None:
        self.time_cur_lbl.setText(_fmt_duration(pos))
        if self._cur_duration > 0 and not self.seek_slider.isSliderDown():
            val = int(min(1000, round((pos / self._cur_duration) * 1000)))
            self.seek_slider.setValue(val)

    def _on_user_seek(self, slider_val: int) -> None:
        if self._cur_duration > 0:
            self.player.seek((slider_val / 1000.0) * self._cur_duration)

    def _on_track_finished(self) -> None:
        if self._playing_episode_id is not None:
            ep = self.db.get_episode(self._playing_episode_id)
            self.db.mark_episode_played(self._playing_episode_id, True, 0.0)
            if ep and ep.get("podcast_id"):
                self.podcast_engine.apply_retention_policy(int(ep["podcast_id"]))
            self._playing_episode_id = None
            self.reload_sidebar()
            if self.stack.currentWidget() == self.podcast_page:
                self.reload_podcast_view()
        else:
            self._play_next()

    def _play_next(self) -> None:
        if self._displayed_tracks:
            nxt = (self.tracks_table.currentRow() + 1) % len(self._displayed_tracks)
            self.tracks_table.selectRow(nxt)
            self._on_track_double_clicked(nxt, 0)

    def _play_prev(self) -> None:
        if self._displayed_tracks:
            prv = (self.tracks_table.currentRow() - 1) % len(self._displayed_tracks)
            self.tracks_table.selectRow(prv)
            self._on_track_double_clicked(prv, 0)

    # ---------------- Hintergrund-Scheduler ----------------
    def _setup_background_timers(self) -> None:
        self._usb_timer = QTimer(self)
        self._usb_timer.setInterval(6000)
        self._usb_timer.timeout.connect(lambda: self._poll_connected_devices(initial=False))
        self._usb_timer.start()

        interval_min = max(5, int(self.db.get_setting("podcast_check_interval_min", "30") or "30"))
        self._podcast_timer = QTimer(self)
        self._podcast_timer.setInterval(interval_min * 60 * 1000)
        self._podcast_timer.timeout.connect(lambda: self.trigger_podcast_refresh(None))
        self._podcast_timer.start()

    def _toggle_demo_device(self, enabled: bool) -> None:
        self.enable_demo_device = enabled
        self._poll_connected_devices(initial=False)

    def _poll_connected_devices(self, initial: bool = False) -> None:
        detected = self.sync_mgr.detect_devices(include_demo_if_empty=self.enable_demo_device)
        new_map = {d.udid: d for d in detected}
        new_udids = set(new_map.keys())

        added = new_udids - self._known_connected_udids
        old_sig = {
            u: (d.battery_percent, d.battery_charging, d.external_power_connected)
            for u, d in self._devices_by_udid.items()
        }
        new_sig = {
            u: (d.battery_percent, d.battery_charging, d.external_power_connected)
            for u, d in new_map.items()
        }

        self._devices_by_udid = new_map
        self._known_connected_udids = new_udids

        if old_sig != new_sig:
            self.reload_sidebar()
            if self.stack.currentWidget() == self.device_page and self.device_page._device:
                cur_udid = self.device_page._device.udid
                if cur_udid in new_map:
                    self.device_page.load_device(new_map[cur_udid])

        if not initial:
            for udid in added:
                dev = new_map[udid]
                prof = self.db.get_or_create_device_profile(
                    dev.udid, dev.name, dev.device_class, dev.model_name, dev.product_version
                )
                if prof.get("auto_sync_on_connect", 1) and dev.paired:
                    self.device_page.load_device(dev)
                    self.device_page.trigger_sync()
