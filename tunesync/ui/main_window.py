"""Hauptfenster von TuneSync Linux v1.1 im klassischen iTunes-Layout:
- Obere Leiste: Transportsteuerung (Zurück, Play/Pause, Vor), Lautstärke, zentrales iTunes-LCD-Display (Cover, Titel, Fortschritt),
  MiniPlayer-Button, Hintergrund-Download-Aktivitätsbutton & globale Suche
- Linke Seitenleiste: Mediathek (Musik, Podcasts, Hörbücher, Videos), Abonnierte Podcasts, Apple-Geräte (inkl. Live-Akku- & Ladezustand!), Wiedergabelisten
- Hauptbereich (QStackedWidget):
  1. Musik-/Medien-Ansicht: Umschaltbar zwischen klassischer iTunes-Listenansicht und iTunes Cover-Grid-Ansicht (Album-Kacheln)
  2. Podcast-Ansicht: Umschaltbar zwischen Episoden-Split-Ansicht und Podcast-Cover-Grid-Ansicht (inkl. Ungespielt-Badges)
  3. Apple-Geräte-Konfigurations- & Sync-Panel (iPhone/iPad & klassische iPods, Akku-/Ladeanzeige, granulare Podcast-Sync-Modi)
- Schwebender MiniPlayer (Always-on-Top) & System-Tray-Integration für nahtlose Hintergrunddownloads.
"""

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
from ..core.library import MediaLibraryManager
from ..core.player import AudioPlayerBackend
from ..core.podcasts import PodcastEngine
from .artwork import make_cover_icon, make_cover_pixmap
from .device_panel import DeviceSummaryPanel
from .downloads_dialog import DownloadsActivityDialog
from .equalizer_dialog import EqualizerDialog
from .mini_player import MiniPlayerWindow
from .podcast_dialog import PodcastDirectoryDialog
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
        return "—"
    mb = num_bytes / (1024 * 1024)
    return f"{mb:.1f} MB"


class PodcastRefreshWorker(QThread):
    """Prüft RSS-Feeds im Hintergrund; übergibt neue Episoden-IDs an den BackgroundDownloadManager."""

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
    """iTunes-inspirierte Hauptanwendung für Linux mit Cover-Grid, MiniPlayer & Hintergrund-Downloads."""

    def __init__(
        self,
        db: Optional[Database] = None,
        enable_demo_device: bool = False,
    ) -> None:
        super().__init__()
        self.db = db or Database()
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
        self._music_display_style: str = "list"      # "list" oder "grid"
        self._podcast_display_style: str = "list"    # "list" oder "grid"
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

        # Gespeicherten Equalizer & Crossfade aus DB wiederherstellen
        try:
            saved_eq_preset = self.db.get_setting("eq_preset", "Flat (Neutral)") or "Flat (Neutral)"
            saved_eq_bands = json.loads(self.db.get_setting("eq_bands_json", "[]") or "[]")
            saved_cf = int(self.db.get_setting("crossfade_sec", "0") or 0)
            if len(saved_eq_bands) == 10:
                self.player.set_equalizer(saved_eq_preset, saved_eq_bands, crossfade_sec=saved_cf)
        except Exception:
            pass

        # Schwebender iTunes-MiniPlayer
        self.mini_player = MiniPlayerWindow(self.player)
        self.mini_player.restore_main_requested.connect(self.exit_mini_player)
        self.mini_player.prev_requested.connect(self._play_prev)
        self.mini_player.next_requested.connect(self._play_next)

        self.setWindowTitle("TuneSync — Medien, Podcasts & Apple-Geräte-Sync für Linux")
        self.resize(1300, 820)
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

    # ---------------- Menüleiste (wie iTunes) ----------------
    def _build_menubar(self) -> None:
        mb = self.menuBar()

        file_menu = mb.addMenu("Ablage")
        act_add_files = QAction("Datei zur Mediathek hinzufügen...", self)
        act_add_files.setShortcut("Ctrl+O")
        act_add_files.triggered.connect(self._import_files_dialog)
        file_menu.addAction(act_add_files)

        act_add_dir = QAction("Ordner zur Mediathek hinzufügen...", self)
        act_add_dir.setShortcut("Ctrl+Shift+O")
        act_add_dir.triggered.connect(self._import_folder_dialog)
        file_menu.addAction(act_add_dir)

        file_menu.addSeparator()
        act_new_pl = QAction("Neue Wiedergabeliste...", self)
        act_new_pl.setShortcut("Ctrl+N")
        act_new_pl.triggered.connect(self._create_playlist_dialog)
        file_menu.addAction(act_new_pl)

        act_new_smart_pl = QAction("Neue intelligente Wiedergabeliste...", self)
        act_new_smart_pl.setShortcut("Ctrl+Alt+N")
        act_new_smart_pl.triggered.connect(lambda: self.open_smart_playlist_dialog(None))
        file_menu.addAction(act_new_smart_pl)

        act_track_info = QAction("Titel-Informationen & Cover bearbeiten...", self)
        act_track_info.setShortcut("Ctrl+I")
        act_track_info.triggered.connect(self.open_selected_track_info)
        file_menu.addAction(act_track_info)

        act_rip_cd = QAction("Audio-CD importieren (Rippen via cdparanoia/FFmpeg)...", self)
        act_rip_cd.triggered.connect(self.open_cd_rip_dialog)
        file_menu.addAction(act_rip_cd)

        file_menu.addSeparator()
        act_export_opml = QAction("Podcast-Abos als OPML exportieren...", self)
        act_export_opml.triggered.connect(self._export_opml_dialog)
        file_menu.addAction(act_export_opml)

        file_menu.addSeparator()
        act_quit = QAction("TuneSync komplett beenden", self)
        act_quit.setShortcut("Ctrl+Q")
        act_quit.triggered.connect(self._quit_completely)
        file_menu.addAction(act_quit)

        view_menu = mb.addMenu("Darstellung")
        act_as_list = QAction("Als Liste darstellen", self)
        act_as_list.setShortcut("Ctrl+1")
        act_as_list.triggered.connect(lambda: self._switch_active_display_style("list"))
        view_menu.addAction(act_as_list)

        act_as_grid = QAction("Als Cover-Raster (Grid) darstellen", self)
        act_as_grid.setShortcut("Ctrl+2")
        act_as_grid.triggered.connect(lambda: self._switch_active_display_style("grid"))
        view_menu.addAction(act_as_grid)

        self.act_col_browser = QAction("3-Spalten-Browser ein-/ausblenden (Genres | Künstler | Alben)", self)
        self.act_col_browser.setShortcut("Ctrl+B")
        self.act_col_browser.setCheckable(True)
        self.act_col_browser.toggled.connect(self.toggle_column_browser)
        view_menu.addAction(self.act_col_browser)

        view_menu.addSeparator()
        act_eq = QAction("10-Band-Equalizer & Crossfade...", self)
        act_eq.setShortcut("Ctrl+Alt+E")
        act_eq.triggered.connect(self.open_equalizer_dialog)
        view_menu.addAction(act_eq)

        act_mini = QAction("Zum schwebenden MiniPlayer wechseln", self)
        act_mini.setShortcut("Ctrl+Shift+M")
        act_mini.triggered.connect(self.enter_mini_player)
        view_menu.addAction(act_mini)

        act_dl_win = QAction("Hintergrund-Downloads anzeigen...", self)
        act_dl_win.setShortcut("Ctrl+J")
        act_dl_win.triggered.connect(self.open_downloads_dialog)
        view_menu.addAction(act_dl_win)

        pod_menu = mb.addMenu("Podcasts")
        act_sub_dir = QAction("Apple Podcast Katalog & RSS abonnieren...", self)
        act_sub_dir.setShortcut("Ctrl+U")
        act_sub_dir.triggered.connect(self.open_podcast_directory)
        pod_menu.addAction(act_sub_dir)

        act_refresh_all = QAction("Alle Podcasts im Hintergrund aktualisieren & laden", self)
        act_refresh_all.setShortcut("Ctrl+R")
        act_refresh_all.triggered.connect(lambda: self.trigger_podcast_refresh(None))
        pod_menu.addAction(act_refresh_all)

        dev_menu = mb.addMenu("Geräte")
        act_scan_dev = QAction("Nach Apple-Geräten (USB) & Akkustand suchen", self)
        act_scan_dev.triggered.connect(lambda: self._poll_connected_devices(initial=False))
        dev_menu.addAction(act_scan_dev)

        act_toggle_sim = QAction("Simuliertes iPhone zum Testen ein-/ausblenden", self)
        act_toggle_sim.setCheckable(True)
        act_toggle_sim.setChecked(self.enable_demo_device)
        act_toggle_sim.toggled.connect(self._toggle_demo_device)
        dev_menu.addAction(act_toggle_sim)

    # ---------------- System-Tray für Hintergrunddownloads ----------------
    def _setup_system_tray(self) -> None:
        self.tray_icon: Optional[QSystemTrayIcon] = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return
        self.tray_icon = QSystemTrayIcon(make_cover_icon("TS", "", "", size=64), self)
        self.tray_icon.setToolTip("TuneSync — Medien, Podcasts & Hintergrund-Sync")
        tray_menu = QMenu(self)
        tray_menu.addAction("Hauptfenster öffnen", self.exit_mini_player)
        tray_menu.addAction("MiniPlayer öffnen", self.enter_mini_player)
        tray_menu.addAction("Play / Pause", self.player.toggle_play_pause)
        tray_menu.addAction("Podcasts jetzt im Hintergrund prüfen", lambda: self.trigger_podcast_refresh(None))
        tray_menu.addSeparator()
        tray_menu.addAction("Beenden", self._quit_completely)
        self.tray_icon.setContextMenu(tray_menu)
        self.tray_icon.show()

    # ---------------- Haupt-Layout im iTunes-Stil ----------------
    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        main_v = QVBoxLayout(central)
        main_v.setContentsMargins(0, 0, 0, 0)
        main_v.setSpacing(0)

        # 1. Obere iTunes-Leiste (Transport + LCD m. Mini-Cover + MiniPlayer/Downloads/Suche)
        top_bar = QFrame()
        top_bar.setObjectName("TopToolbar")
        top_bar.setFixedHeight(66)
        tb_layout = QHBoxLayout(top_bar)
        tb_layout.setContentsMargins(14, 7, 14, 7)
        tb_layout.setSpacing(10)

        self.prev_btn = QPushButton("⏮")
        self.prev_btn.setObjectName("TransportBtn")
        self.prev_btn.clicked.connect(self._play_prev)
        self.play_btn = QPushButton("▶")
        self.play_btn.setObjectName("PlayPauseBtn")
        self.play_btn.clicked.connect(self.player.toggle_play_pause)
        self.next_btn = QPushButton("⏭")
        self.next_btn.setObjectName("TransportBtn")
        self.next_btn.clicked.connect(self._play_next)

        tb_layout.addWidget(self.prev_btn)
        tb_layout.addWidget(self.play_btn)
        tb_layout.addWidget(self.next_btn)

        # Podcast-/Hörbuch-Sprungtasten (-15s / +30s) & Wiedergabetempo (0,75x – 2,0x)
        self.skip_back_btn = QPushButton("↺ 15s")
        self.skip_back_btn.setObjectName("SkipBtn")
        self.skip_back_btn.setToolTip("15 Sekunden zurückspringen")
        self.skip_back_btn.clicked.connect(lambda: self.player.skip_relative(-15.0))

        self.skip_fwd_btn = QPushButton("30s ↻")
        self.skip_fwd_btn.setObjectName("SkipBtn")
        self.skip_fwd_btn.setToolTip("30 Sekunden vorspringen")
        self.skip_fwd_btn.clicked.connect(lambda: self.player.skip_relative(30.0))

        self.speed_btn = QPushButton("1.0×")
        self.speed_btn.setObjectName("SkipBtn")
        self.speed_btn.setToolTip("Wiedergabetempo umschalten (0,75× bis 2,0× für Podcasts & Hörbücher)")
        self.speed_btn.clicked.connect(self._on_cycle_speed)

        tb_layout.addWidget(self.skip_back_btn)
        tb_layout.addWidget(self.skip_fwd_btn)
        tb_layout.addWidget(self.speed_btn)

        vol_lbl = QLabel("🔊")
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(75)
        self.vol_slider.setFixedWidth(72)
        self.vol_slider.valueChanged.connect(self.player.set_volume)
        tb_layout.addWidget(vol_lbl)
        tb_layout.addWidget(self.vol_slider)

        # Zentrales iTunes LCD-Display inkl. Album-Cover-Thumbnail
        lcd = QFrame()
        lcd.setObjectName("LcdDisplay")
        lcd_h = QHBoxLayout(lcd)
        lcd_h.setContentsMargins(8, 4, 12, 4)
        lcd_h.setSpacing(10)

        self.lcd_cover_lbl = QLabel()
        self.lcd_cover_lbl.setFixedSize(44, 44)
        self.lcd_cover_lbl.setPixmap(make_cover_pixmap("♪", "", "", size=44, radius=6))
        lcd_h.addWidget(self.lcd_cover_lbl)

        lcd_v = QVBoxLayout()
        lcd_v.setSpacing(1)
        self.lcd_title = QLabel("TuneSync Bereit")
        self.lcd_title.setObjectName("LcdTitle")
        self.lcd_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lcd_sub = QLabel("Wähle einen Song, ein Album oder eine Podcast-Folge")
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

        # Equalizer-, MiniPlayer- & Hintergrund-Downloads-Buttons oben rechts vor dem Suchfeld
        self.eq_btn = QPushButton("🎚 EQ")
        self.eq_btn.setToolTip("10-Band-Equalizer & Titel-Überblenden (Strg+Alt+E)")
        self.eq_btn.clicked.connect(self.open_equalizer_dialog)
        tb_layout.addWidget(self.eq_btn)

        self.mini_btn = QPushButton("❐ MiniPlayer")
        self.mini_btn.setToolTip("Zum kompakten, schwebenden MiniPlayer wechseln (Strg+Umschalt+M)")
        self.mini_btn.clicked.connect(self.enter_mini_player)
        tb_layout.addWidget(self.mini_btn)

        self.dl_activity_btn = QPushButton("⬇ Downloads (0)")
        self.dl_activity_btn.setToolTip("Hintergrund-Downloads & Warteschlange öffnen (Strg+J)")
        self.dl_activity_btn.clicked.connect(self.open_downloads_dialog)
        tb_layout.addWidget(self.dl_activity_btn)

        self.search_box = QLineEdit()
        self.search_box.setObjectName("SearchBox")
        self.search_box.setPlaceholderText("🔍 Mediathek & Podcasts...")
        self.search_box.setFixedWidth(195)
        self.search_box.textChanged.connect(self._on_search_changed)
        tb_layout.addWidget(self.search_box)

        main_v.addWidget(top_bar)

        # 2. Mittlerer Splitter: Linke Seitenleiste + Rechter Hauptbereich
        body_splitter = QSplitter(Qt.Orientation.Horizontal)
        body_splitter.setHandleWidth(1)

        left_container = QWidget()
        left_v = QVBoxLayout(left_container)
        left_v.setContentsMargins(0, 0, 0, 0)
        left_v.setSpacing(0)

        self.sidebar = QTreeWidget()
        self.sidebar.setObjectName("SourceSidebar")
        self.sidebar.setHeaderHidden(True)
        self.sidebar.setIndentation(14)
        self.sidebar.itemClicked.connect(self._on_sidebar_clicked)
        left_v.addWidget(self.sidebar, 1)

        sidebar_footer = QFrame()
        sidebar_footer.setObjectName("SidebarFooter")
        sf_layout = QHBoxLayout(sidebar_footer)
        sf_layout.setContentsMargins(6, 6, 6, 6)
        sf_layout.setSpacing(5)
        btn_new_pl = QPushButton("+ Liste")
        btn_new_pl.setToolTip("Neue Wiedergabeliste (Strg+N)")
        btn_new_pl.clicked.connect(self._create_playlist_dialog)
        btn_new_smart = QPushButton("⚙ Smart")
        btn_new_smart.setToolTip("Neue intelligente Wiedergabeliste (Strg+Alt+N)")
        btn_new_smart.clicked.connect(lambda: self.open_smart_playlist_dialog(None))
        btn_new_pod = QPushButton("+ Podcast")
        btn_new_pod.clicked.connect(self.open_podcast_directory)
        sf_layout.addWidget(btn_new_pl)
        sf_layout.addWidget(btn_new_smart)
        sf_layout.addWidget(btn_new_pod)
        left_v.addWidget(sidebar_footer)

        left_container.setMinimumWidth(250)
        left_container.setMaximumWidth(330)
        body_splitter.addWidget(left_container)

        # Rechter Hauptbereich
        self.stack = QStackedWidget()
        self.music_page = self._create_music_page()
        self.podcast_page = self._create_podcast_page()
        self.device_page = DeviceSummaryPanel(self.db, self.sync_mgr, self)
        self.device_page.sync_completed.connect(self._on_device_sync_completed)

        self.stack.addWidget(self.music_page)    # Index 0
        self.stack.addWidget(self.podcast_page)  # Index 1
        self.stack.addWidget(self.device_page)   # Index 2
        body_splitter.addWidget(self.stack)
        body_splitter.setStretchFactor(1, 1)

        main_v.addWidget(body_splitter, 1)

        # 3. Untere iTunes-Statusleiste inkl. kompakter Hintergrund-Download-Progressbar
        bottom_bar = QFrame()
        bottom_bar.setObjectName("BottomStatusBar")
        bottom_bar.setFixedHeight(32)
        bb_layout = QHBoxLayout(bottom_bar)
        bb_layout.setContentsMargins(14, 0, 14, 0)
        self.status_lbl = QLabel("Bereit.")
        self.status_lbl.setStyleSheet("color: #515154; font-size: 12px;")

        self.bg_dl_bar = QProgressBar()
        self.bg_dl_bar.setFixedWidth(180)
        self.bg_dl_bar.setMaximumHeight(12)
        self.bg_dl_bar.setRange(0, 100)
        self.bg_dl_bar.setVisible(False)

        self.summary_stats_lbl = QLabel("")
        self.summary_stats_lbl.setStyleSheet("color: #6e6e73; font-size: 12px;")

        bb_layout.addWidget(self.status_lbl, 1)
        bb_layout.addWidget(self.bg_dl_bar)
        bb_layout.addSpacing(10)
        bb_layout.addWidget(self.summary_stats_lbl)
        main_v.addWidget(bottom_bar)

    # ---------------- Musik- & Medien-Seite (Liste + Cover-Grid) ----------------
    def _create_music_page(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        header = QFrame()
        header.setObjectName("HeaderBar")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(16, 10, 16, 10)
        self.media_header_lbl = QLabel("Musik")
        self.media_header_lbl.setStyleSheet("font-size: 18px; font-weight: 700;")
        hl.addWidget(self.media_header_lbl)

        self.clear_album_btn = QPushButton("← Alle Alben")
        self.clear_album_btn.setVisible(False)
        self.clear_album_btn.clicked.connect(self._clear_album_filter)
        hl.addWidget(self.clear_album_btn)

        self.edit_smart_pl_btn = QPushButton("⚙ Regeln bearbeiten…")
        self.edit_smart_pl_btn.setVisible(False)
        self.edit_smart_pl_btn.clicked.connect(lambda: self.open_smart_playlist_dialog(self._current_playlist_id))
        hl.addWidget(self.edit_smart_pl_btn)

        hl.addStretch()

        # Klassischer 3-Spalten-Browser Toggle (Strg+B)
        self.btn_col_browser = QPushButton("Spalten")
        self.btn_col_browser.setObjectName("SegBtn")
        self.btn_col_browser.setCheckable(True)
        self.btn_col_browser.setToolTip("Klassischen iTunes 3-Spalten-Browser ein-/ausblenden (Strg+B)")
        self.btn_col_browser.toggled.connect(self.toggle_column_browser)
        hl.addWidget(self.btn_col_browser)
        hl.addSpacing(4)

        # Segment-Umschalter: Liste vs. Cover-Grid (wie in iTunes!)
        self.btn_music_list = QPushButton("☰ Liste")
        self.btn_music_list.setObjectName("SegBtn")
        self.btn_music_list.setCheckable(True)
        self.btn_music_list.setChecked(True)

        self.btn_music_grid = QPushButton("⊞ Cover-Grid")
        self.btn_music_grid.setObjectName("SegBtn")
        self.btn_music_grid.setCheckable(True)

        grp = QButtonGroup(self)
        grp.setExclusive(True)
        grp.addButton(self.btn_music_list)
        grp.addButton(self.btn_music_grid)
        self.btn_music_list.clicked.connect(lambda: self.set_music_display_style("list"))
        self.btn_music_grid.clicked.connect(lambda: self.set_music_display_style("grid"))

        hl.addWidget(self.btn_music_list)
        hl.addWidget(self.btn_music_grid)
        hl.addSpacing(8)

        btn_cd_rip = QPushButton("💿 CD importieren")
        btn_cd_rip.setToolTip("Audio-CD auslesen & als MP3 in die Mediathek importieren")
        btn_cd_rip.clicked.connect(self.open_cd_rip_dialog)
        hl.addWidget(btn_cd_rip)

        btn_add_folder = QPushButton("Ordner importieren...")
        btn_add_folder.clicked.connect(self._import_folder_dialog)
        btn_add_files = QPushButton("+ Dateien hinzufügen")
        btn_add_files.setObjectName("PrimaryBtn")
        btn_add_files.clicked.connect(self._import_files_dialog)
        hl.addWidget(btn_add_folder)
        hl.addWidget(btn_add_files)
        v.addWidget(header)

        # Klassischer iTunes 3-Spalten-Browser: Genres | Künstler | Alben
        self.column_browser_frame = QFrame(page)
        self.column_browser_frame.setObjectName("ColumnBrowser")
        self.column_browser_frame.setFixedHeight(175)
        cb_lay = QHBoxLayout(self.column_browser_frame)
        cb_lay.setContentsMargins(12, 8, 12, 8)
        cb_lay.setSpacing(10)

        self.col_genres_list = QListWidget(self.column_browser_frame)
        self.col_artists_list = QListWidget(self.column_browser_frame)
        self.col_albums_list = QListWidget(self.column_browser_frame)
        self.col_genres_list.currentRowChanged.connect(self._on_col_genre_changed)
        self.col_artists_list.currentRowChanged.connect(self._on_col_artist_changed)
        self.col_albums_list.currentRowChanged.connect(self._on_col_album_changed)

        for title_txt, lw in (
            ("GENRES", self.col_genres_list),
            ("KÜNSTLER", self.col_artists_list),
            ("ALBEN", self.col_albums_list),
        ):
            col_box = QVBoxLayout()
            col_box.setSpacing(3)
            lbl = QLabel(title_txt, self.column_browser_frame)
            lbl.setStyleSheet("font-size: 11px; font-weight: 700; color: #515154; padding-left: 4px; padding-top: 2px;")
            lbl.setMinimumHeight(18)
            col_box.addWidget(lbl)
            col_box.addWidget(lw, 1)
            cb_lay.addLayout(col_box, 1)

        self.column_browser_frame.setVisible(False)
        v.addWidget(self.column_browser_frame)

        self.music_view_stack = QStackedWidget()

        # 0: Klassische iTunes-Tabelle
        self.tracks_table = QTableWidget(0, 8)
        self.tracks_table.setHorizontalHeaderLabels(
            ["✓", "Titel", "Dauer", "Künstler", "Album", "Genre", "Wiedergaben", "Wertung"]
        )
        self.tracks_table.setAlternatingRowColors(True)
        self.tracks_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.tracks_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.tracks_table.verticalHeader().setVisible(False)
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

        # 1: iTunes Album Cover-Grid-Ansicht
        self.album_grid = QListWidget()
        self.album_grid.setObjectName("CoverGrid")
        self.album_grid.setViewMode(QListView.ViewMode.IconMode)
        self.album_grid.setIconSize(QSize(154, 154))
        self.album_grid.setGridSize(QSize(186, 214))
        self.album_grid.setResizeMode(QListView.ResizeMode.Adjust)
        self.album_grid.setMovement(QListView.Movement.Static)
        self.album_grid.setWordWrap(True)
        self.album_grid.itemDoubleClicked.connect(self._on_album_grid_double_clicked)
        self.music_view_stack.addWidget(self.album_grid)

        v.addWidget(self.music_view_stack, 1)
        return page

    # ---------------- Podcast-Seite (Episoden-Liste + Cover-Grid) ----------------
    def _create_podcast_page(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        header = QFrame()
        header.setObjectName("HeaderBar")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(16, 10, 16, 10)

        self.pod_header_lbl = QLabel("Podcasts — Alle Abonnements")
        self.pod_header_lbl.setStyleSheet("font-size: 18px; font-weight: 700;")
        hl.addWidget(self.pod_header_lbl)
        hl.addStretch()

        self.btn_pod_list = QPushButton("☰ Episoden")
        self.btn_pod_list.setObjectName("SegBtn")
        self.btn_pod_list.setCheckable(True)
        self.btn_pod_list.setChecked(True)

        self.btn_pod_grid = QPushButton("⊞ Cover-Grid")
        self.btn_pod_grid.setObjectName("SegBtn")
        self.btn_pod_grid.setCheckable(True)

        pgrp = QButtonGroup(self)
        pgrp.setExclusive(True)
        pgrp.addButton(self.btn_pod_list)
        pgrp.addButton(self.btn_pod_grid)
        self.btn_pod_list.clicked.connect(lambda: self.set_podcast_display_style("list"))
        self.btn_pod_grid.clicked.connect(lambda: self.set_podcast_display_style("grid"))
        hl.addWidget(self.btn_pod_list)
        hl.addWidget(self.btn_pod_grid)
        hl.addSpacing(8)

        self.only_unplayed_chk = QCheckBox("Nur ungespielte")
        self.only_unplayed_chk.toggled.connect(lambda _: self.reload_podcast_view())
        hl.addWidget(self.only_unplayed_chk)

        btn_refresh = QPushButton("🔄 Aktualisieren")
        btn_refresh.clicked.connect(lambda: self.trigger_podcast_refresh(self._current_podcast_id))
        hl.addWidget(btn_refresh)

        btn_catalog = QPushButton("+ Podcast abonnieren")
        btn_catalog.setObjectName("AccentPurpleBtn")
        btn_catalog.clicked.connect(self.open_podcast_directory)
        hl.addWidget(btn_catalog)
        v.addWidget(header)

        # Einstellungsleiste für einzelnen ausgewählten Podcast
        self.pod_settings_bar = QFrame()
        self.pod_settings_bar.setObjectName("PodSettingsBar")
        ps_layout = QHBoxLayout(self.pod_settings_bar)
        ps_layout.setContentsMargins(16, 7, 16, 7)

        self.pod_auto_dl_chk = QCheckBox("Neue Folgen automatisch im Hintergrund laden")
        self.pod_delete_played_chk = QCheckBox("Gespielte Folgen automatisch löschen")
        self.pod_keep_combo = QComboBox()
        self.pod_keep_combo.addItem("Behalten: Alle ungespielten", "unplayed")
        self.pod_keep_combo.addItem("Behalten: Letzte 3 Folgen", "last_3")
        self.pod_keep_combo.addItem("Behalten: Letzte 5 Folgen", "last_5")
        self.pod_keep_combo.addItem("Behalten: Letzte 10 Folgen", "last_10")
        self.pod_keep_combo.addItem("Behalten: Alle Folgen", "all")

        btn_save_pod_cfg = QPushButton("Regeln speichern")
        btn_save_pod_cfg.clicked.connect(self._save_selected_podcast_rules)
        btn_unsub = QPushButton("Abo beenden")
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

        # 0: Episoden Split-Ansicht
        v_split = QSplitter(Qt.Orientation.Vertical)
        self.episodes_table = QTableWidget(0, 6)
        self.episodes_table.setHorizontalHeaderLabels(
            ["●", "Folge", "Podcast", "Veröffentlicht", "Dauer", "Status / Größe"]
        )
        self.episodes_table.setAlternatingRowColors(True)
        self.episodes_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.episodes_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.episodes_table.verticalHeader().setVisible(False)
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
        nf_layout.setContentsMargins(14, 8, 14, 8)
        top_ep_bar = QHBoxLayout()
        self.ep_detail_title = QLabel("<b>Folgen-Details & Shownotes</b>")
        self.btn_dl_ep = QPushButton("⬇ Im Hintergrund herunterladen")
        self.btn_dl_ep.clicked.connect(self._download_selected_episode)
        self.btn_toggle_played = QPushButton("Als gespielt/ungespielt markieren")
        self.btn_toggle_played.clicked.connect(self._toggle_selected_episode_played)
        top_ep_bar.addWidget(self.ep_detail_title, 1)
        top_ep_bar.addWidget(self.btn_dl_ep)
        top_ep_bar.addWidget(self.btn_toggle_played)
        nf_layout.addLayout(top_ep_bar)

        self.shownotes_browser = QTextBrowser()
        self.shownotes_browser.setOpenExternalLinks(True)
        self.shownotes_browser.setStyleSheet("border: 1px solid #e0e0e5; border-radius: 6px; background: #fbfbfd; padding: 6px;")
        nf_layout.addWidget(self.shownotes_browser, 1)
        v_split.addWidget(notes_frame)
        v_split.setSizes([460, 190])
        self.podcast_view_stack.addWidget(v_split)

        # 1: Podcast Cover-Grid-Ansicht (wie Apple Podcasts / iTunes Shows Grid)
        self.podcast_grid = QListWidget()
        self.podcast_grid.setObjectName("CoverGrid")
        self.podcast_grid.setViewMode(QListView.ViewMode.IconMode)
        self.podcast_grid.setIconSize(QSize(154, 154))
        self.podcast_grid.setGridSize(QSize(188, 216))
        self.podcast_grid.setResizeMode(QListView.ResizeMode.Adjust)
        self.podcast_grid.setMovement(QListView.Movement.Static)
        self.podcast_grid.setWordWrap(True)
        self.podcast_grid.itemDoubleClicked.connect(self._on_podcast_grid_double_clicked)
        self.podcast_view_stack.addWidget(self.podcast_grid)

        v.addWidget(self.podcast_view_stack, 1)
        return page

    # ---------------- Seitenleiste laden (inkl. Akku- & Ladezustand!) ----------------
    def reload_sidebar(self) -> None:
        self.sidebar.clear()

        lib_root = QTreeWidgetItem(self.sidebar, ["MEDIATHEK"])
        lib_root.setFlags(Qt.ItemFlag.ItemIsEnabled)
        for label, kind in [
            ("🎵  Musik", "music"),
            ("🎙️  Podcasts", "podcasts"),
            ("📖  Hörbücher", "audiobook"),
            ("🎬  Filme & Videos", "video"),
        ]:
            it = QTreeWidgetItem(lib_root, [label])
            it.setData(0, Qt.ItemDataRole.UserRole, ("media", kind))

        pods = self.db.list_podcasts()
        pod_root = QTreeWidgetItem(self.sidebar, [f"PODCAST-ABOS ({len(pods)})"])
        pod_root.setFlags(Qt.ItemFlag.ItemIsEnabled)
        for p in pods:
            unp = int(p.get("unplayed_count") or 0)
            badge = f"  [{unp}]" if unp > 0 else ""
            it = QTreeWidgetItem(pod_root, [f"🟣 {p['title']}{badge}"])
            it.setData(0, Qt.ItemDataRole.UserRole, ("podcast_sub", int(p["id"])))

        dev_root = QTreeWidgetItem(self.sidebar, [f"APPLE-GERÄTE ({len(self._devices_by_udid)})"])
        dev_root.setFlags(Qt.ItemFlag.ItemIsEnabled)
        if not self._devices_by_udid:
            empty_dev = QTreeWidgetItem(dev_root, ["⚪ Kein Gerät per USB verbunden"])
            empty_dev.setFlags(Qt.ItemFlag.ItemIsEnabled)
        else:
            for udid, dev in self._devices_by_udid.items():
                ico = "📱" if dev.device_class == "ios_modern" else "🎧"
                batt_short = dev.battery_badge_short()
                short_name = dev.name.replace(" (Simulations-Vorschau)", "")
                if len(short_name) > 16:
                    short_name = short_name[:15] + "…"
                batt_suffix = f"  [{batt_short}]" if batt_short else ""
                it = QTreeWidgetItem(dev_root, [f"{ico} {short_name}{batt_suffix}"])
                it.setToolTip(0, f"{dev.name} — {dev.battery_status_label()}")
                it.setData(0, Qt.ItemDataRole.UserRole, ("device", udid))

        pls = self.db.list_playlists()
        pl_root = QTreeWidgetItem(self.sidebar, ["WIEDERGABELISTEN"])
        pl_root.setFlags(Qt.ItemFlag.ItemIsEnabled)
        for pl in pls:
            ico = "⚙️" if pl.get("is_smart") else "🎶"
            it = QTreeWidgetItem(pl_root, [f"{ico}  {pl['name']} ({pl['track_count']})"])
            it.setData(0, Qt.ItemDataRole.UserRole, ("playlist", int(pl["id"])))

        self.sidebar.expandAll()

    def _on_sidebar_clicked(self, item: QTreeWidgetItem, _col: int) -> None:
        payload = item.data(0, Qt.ItemDataRole.UserRole)
        if not payload:
            return
        cat, val = payload
        if cat == "media":
            if val == "podcasts":
                self._current_podcast_id = None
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

    # ---------------- Ansichts-Umschaltung (Liste vs. Cover-Grid) ----------------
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
        self.btn_pod_list.setChecked(style == "list")
        self.btn_pod_grid.setChecked(style == "grid")
        self.podcast_view_stack.setCurrentIndex(1 if style == "grid" else 0)
        self.reload_podcast_view()

    def _clear_album_filter(self) -> None:
        self._album_filter = None
        self.clear_album_btn.setVisible(False)
        self.set_music_display_style("grid")

    # ---------------- Musik-Ansichten füllen ----------------
    def show_media_view(self, media_kind: str) -> None:
        self._current_view_mode = media_kind
        self._current_playlist_id = None
        self.edit_smart_pl_btn.setVisible(False)
        titles = {
            "music": "Musik — Mediathek",
            "audiobook": "Hörbücher",
            "video": "Filme & Musikvideos",
        }
        self.media_header_lbl.setText(titles.get(media_kind, "Mediathek"))
        self.stack.setCurrentWidget(self.music_page)
        self._populate_music_views()

    def show_playlist_view(self, playlist_id: int) -> None:
        self._current_view_mode = "playlist"
        self._current_playlist_id = playlist_id
        pl = self.db.get_playlist(playlist_id)
        is_smart = bool(pl and pl.get("is_smart"))
        self.edit_smart_pl_btn.setVisible(is_smart)
        prefix = "Intelligente Wiedergabeliste ⚙️" if is_smart else "Wiedergabeliste"
        self.media_header_lbl.setText(f"{prefix} — {pl.get('name', '') if pl else ''}")
        self.stack.setCurrentWidget(self.music_page)
        self.set_music_display_style("list")

    # ---------------- Klassischer 3-Spalten-Browser (Strg+B) ----------------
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
            all_g_item = QListWidgetItem(f"Alle ({len(genres)} Genres)")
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
            all_ar_item = QListWidgetItem(f"Alle ({len(artists)} Künstler)")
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
            all_al_item = QListWidgetItem(f"Alle ({len(albums)} Alben)")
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
            album_title = alb["album"] or "Unbekanntes Album"
            artist = alb["artist"] or "Unbekannter Künstler"
            cnt = int(alb.get("track_count") or 0)
            icon = make_cover_icon(
                album_title,
                artist,
                alb.get("artwork_path") or "",
                size=154,
                badge_text=f"{cnt} ♪",
            )
            label = f"{album_title}\n{artist}"
            it = QListWidgetItem(icon, label)
            it.setData(Qt.ItemDataRole.UserRole, (album_title, artist))
            it.setToolTip(f"{album_title} — {artist} ({cnt} Titel)")
            self.album_grid.addItem(it)

        self.summary_stats_lbl.setText(f"{len(albums)} Alben im Cover-Grid")

    def _on_album_grid_double_clicked(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.ItemDataRole.UserRole)
        if not data:
            return
        album_title, artist = data
        self._album_filter = (album_title, artist)
        self.media_header_lbl.setText(f"Album — {album_title} ({artist})")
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
        total_bytes = 0

        for r, t in enumerate(tracks):
            total_sec += float(t.get("duration_sec") or 0)
            total_bytes += int(t.get("file_size") or 0)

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
            pc_it = QTableWidgetItem(str(t.get("play_count") or 0))
            pc_it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.tracks_table.setItem(r, 6, pc_it)
            stars = "★" * int(t.get("rating") or 0) + "☆" * (5 - int(t.get("rating") or 0))
            self.tracks_table.setItem(r, 7, QTableWidgetItem(stars))

        self.tracks_table.blockSignals(False)
        self.summary_stats_lbl.setText(
            f"{len(tracks)} Objekte • Gesamtdauer {_fmt_duration(total_sec)} • {_fmt_size(total_bytes)}"
        )

    # ---------------- Podcast-Ansicht (Liste & Cover-Grid) ----------------
    def show_podcast_view(self, podcast_id: Optional[int]) -> None:
        self._current_view_mode = "podcasts"
        self._current_podcast_id = podcast_id
        self.stack.setCurrentWidget(self.podcast_page)
        self.reload_podcast_view()

    def reload_podcast_view(self) -> None:
        if self._podcast_display_style == "grid":
            self.pod_header_lbl.setText("Podcasts — Cover-Grid")
            self.pod_settings_bar.setVisible(False)
            pods = self.db.list_podcasts()
            q = self.search_box.text().strip().lower()
            if q:
                pods = [p for p in pods if q in p["title"].lower() or q in (p.get("author") or "").lower()]
            self.podcast_grid.clear()
            for p in pods:
                unp = int(p.get("unplayed_count") or 0)
                badge = f"{unp} neu" if unp > 0 else ""
                icon = make_cover_icon(
                    p["title"],
                    p.get("author") or "",
                    p.get("artwork_local") or "",
                    size=154,
                    badge_text=badge,
                )
                it = QListWidgetItem(icon, f"{p['title']}\n{p.get('author') or ''}")
                it.setData(Qt.ItemDataRole.UserRole, int(p["id"]))
                self.podcast_grid.addItem(it)
            self.summary_stats_lbl.setText(f"{len(pods)} abonnierte Podcasts im Cover-Grid")
            return

        pid = self._current_podcast_id
        if pid is not None:
            pod = self.db.get_podcast(pid)
            if pod:
                self.pod_header_lbl.setText(f"Podcast — {pod['title']}")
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
            self.pod_header_lbl.setText("Podcasts — Alle Abonnements")
            self.pod_settings_bar.setVisible(False)

        eps = self.db.list_episodes(
            podcast_id=self._current_podcast_id,
            only_unplayed=self.only_unplayed_chk.isChecked(),
            search=self.search_box.text(),
        )
        self._displayed_episodes = eps
        active_job_map = {j.episode_id: j for j in self.download_mgr.list_jobs()}
        self.episodes_table.setRowCount(len(eps))

        for r, ep in enumerate(eps):
            eid = int(ep["id"])
            dot = "🔵" if not ep.get("played") else "⚪"
            dot_it = QTableWidgetItem(dot)
            dot_it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.episodes_table.setItem(r, 0, dot_it)
            self.episodes_table.setItem(r, 1, QTableWidgetItem(ep["title"]))
            self.episodes_table.setItem(r, 2, QTableWidgetItem(ep.get("podcast_title") or ""))
            self.episodes_table.setItem(r, 3, QTableWidgetItem((ep.get("pub_date") or "")[:16]))
            dur_it = QTableWidgetItem(_fmt_duration(float(ep.get("duration_sec") or 0)))
            dur_it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.episodes_table.setItem(r, 4, dur_it)

            job = active_job_map.get(eid)
            sz = _fmt_size(int(ep.get("file_size") or 0))
            if ep.get("downloaded") and ep.get("local_path"):
                dl_txt = f"✅ Lokal ({sz})"
            elif job and job.status == "downloading":
                pct = int(min(100, round((job.bytes_done / max(1, job.bytes_total)) * 100))) if job.bytes_total > 0 else 0
                dl_txt = f"⬇ Lädt... {pct}%" if job.bytes_total > 0 else "⬇ Lädt im Hintergrund..."
            elif job and job.status == "queued":
                dl_txt = "⏳ In Warteschlange"
            else:
                dl_txt = f"☁️ Stream / Laden ({sz})"
            self.episodes_table.setItem(r, 5, QTableWidgetItem(dl_txt))

        dl_cnt = sum(1 for e in eps if e.get("downloaded"))
        self.summary_stats_lbl.setText(f"{len(eps)} Podcast-Folgen • {dl_cnt} lokal für Apple-Sync bereit")

    def _on_podcast_grid_double_clicked(self, item: QListWidgetItem) -> None:
        pid = item.data(Qt.ItemDataRole.UserRole)
        if pid is not None:
            self._current_podcast_id = int(pid)
            self.set_podcast_display_style("list")

    # ---------------- MiniPlayer Ein-/Ausblenden ----------------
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
        """Wenn Hintergrunddownloads aktiv sind oder Tray verfügbar ist, sanft in den Hintergrund minimieren."""
        if not self._force_quit and self.download_mgr.active_count > 0 and self.tray_icon is not None:
            event.ignore()
            self.hide()
            self.tray_icon.showMessage(
                "TuneSync läuft im Hintergrund weiter",
                f"Es werden noch {self.download_mgr.active_count} Podcast-Folgen im Hintergrund heruntergeladen.",
            )
            return
        self.mini_player.hide()
        super().closeEvent(event)

    # ---------------- Hintergrund-Downloads Anbindung ----------------
    def _connect_download_signals(self) -> None:
        self.download_mgr.queue_changed.connect(self._update_download_indicators)
        self.download_mgr.job_progress.connect(self._on_bg_download_progress)
        self.download_mgr.job_finished.connect(self._on_bg_download_finished)
        self.download_mgr.job_failed.connect(self._on_bg_download_failed)

    def _update_download_indicators(self) -> None:
        active = self.download_mgr.active_count
        self.dl_activity_btn.setText(f"⬇ Downloads ({active})")
        self.bg_dl_bar.setVisible(active > 0)
        if active > 0:
            self.bg_dl_bar.setValue(self.download_mgr.overall_progress_percent())

    def _on_bg_download_progress(self, _eid: int, _done: int, _tot: int) -> None:
        self.bg_dl_bar.setVisible(True)
        self.bg_dl_bar.setValue(self.download_mgr.overall_progress_percent())
        if self.stack.currentWidget() == self.podcast_page and self._podcast_display_style == "list":
            self.reload_podcast_view()

    def _on_bg_download_finished(self, _eid: int, title: str, _path: str) -> None:
        self.status_lbl.setText(f"Hintergrund-Download abgeschlossen: {title}")
        self._update_download_indicators()
        self.reload_sidebar()
        if self.stack.currentWidget() == self.podcast_page:
            self.reload_podcast_view()

    def _on_bg_download_failed(self, _eid: int, title: str, err: str) -> None:
        self.status_lbl.setText(f"Download fehlgeschlagen ({title}): {err}")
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
        self.lcd_cover_lbl.setPixmap(make_cover_pixmap(title, subtitle, artwork_path, size=44, radius=6))
        self.mini_player.update_now_playing(title, subtitle, artwork_path)

    def _on_track_double_clicked(self, row: int, _col: int) -> None:
        if 0 <= row < len(self._displayed_tracks):
            t = self._displayed_tracks[row]
            self._playing_episode_id = None
            sub = f"{t.get('artist', '')} — {t.get('album', '')}"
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

        play_act = menu.addAction("▶ Jetzt abspielen")
        play_act.triggered.connect(lambda: self._on_track_double_clicked(row, 0))

        info_act = menu.addAction("ℹ️ Informationen & Cover bearbeiten (Strg+I)…")
        info_act.triggered.connect(lambda: self._open_track_info(int(track["id"])))

        pl_menu = menu.addMenu("Zu Wiedergabeliste hinzufügen")
        for pl in self.db.list_playlists():
            if pl.get("is_smart"):
                continue
            pid = int(pl["id"])
            act = pl_menu.addAction(pl["name"])
            act.triggered.connect(lambda _chk=False, p_id=pid, t_id=int(track["id"]): self._add_to_playlist(p_id, t_id))

        rate_menu = menu.addMenu("Sterne-Wertung setzen")
        for stars in range(0, 6):
            lbl = "★" * stars + "☆" * (5 - stars) if stars else "Keine Wertung"
            act = rate_menu.addAction(lbl)
            act.triggered.connect(lambda _chk=False, s=stars, t_id=int(track["id"]): self._rate_track(t_id, s))

        menu.addSeparator()
        del_act = menu.addAction("Aus Mediathek entfernen")
        del_act.triggered.connect(lambda: self._remove_track(int(track["id"])))
        menu.exec(self.tracks_table.viewport().mapToGlobal(pos))

    def _add_to_playlist(self, playlist_id: int, track_id: int) -> None:
        self.db.add_track_to_playlist(playlist_id, track_id)
        self.reload_sidebar()
        self.status_lbl.setText("Titel zur Wiedergabeliste hinzugefügt.")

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
            self.ep_detail_title.setText(f"<b>{ep['title']}</b> — <i>{ep.get('podcast_title', '')}</i>")
            self.shownotes_browser.setPlainText(ep.get("description") or ep.get("subtitle") or "Keine Shownotes vorhanden.")

    def _on_episode_double_clicked(self, row: int, _col: int) -> None:
        if 0 <= row < len(self._displayed_episodes):
            ep = self._displayed_episodes[row]
            src = ep["local_path"] if (ep.get("downloaded") and ep.get("local_path") and Path(ep["local_path"]).exists()) else ep["audio_url"]
            self._playing_episode_id = int(ep["id"])
            pod = self.db.get_podcast(int(ep["podcast_id"])) if ep.get("podcast_id") else None
            art = (pod.get("artwork_local") or "") if pod else ""
            self._set_now_playing_ui(ep["title"], f"Podcast: {ep.get('podcast_title', '')}", art)
            self.player.play_source(src, float(ep.get("duration_sec") or 0), float(ep.get("playback_position_sec") or 0))

    def _episodes_context_menu(self, pos) -> None:
        row = self.episodes_table.rowAt(pos.y())
        if row < 0 or row >= len(self._displayed_episodes):
            return
        self.episodes_table.selectRow(row)
        ep = self._displayed_episodes[row]
        menu = QMenu(self)
        menu.addAction("▶ Folge abspielen", lambda: self._on_episode_double_clicked(row, 0))
        menu.addAction("⬇ Im Hintergrund herunterladen", self._download_selected_episode)
        menu.addAction("Als gespielt / ungespielt umschalten", self._toggle_selected_episode_played)
        if ep.get("downloaded"):
            menu.addSeparator()
            menu.addAction("Lokalen Download entfernen", lambda: self._remove_episode_download(int(ep["id"])))
        menu.exec(self.episodes_table.viewport().mapToGlobal(pos))

    def _download_selected_episode(self) -> None:
        row = self.episodes_table.currentRow()
        if row < 0 or row >= len(self._displayed_episodes):
            return
        ep = self._displayed_episodes[row]
        ep_id = int(ep["id"])
        if self.download_mgr.enqueue(ep_id):
            self.status_lbl.setText(f"Zur Hintergrund-Download-Warteschlange hinzugefügt: {ep['title']}")
            self.reload_podcast_view()
        else:
            self.status_lbl.setText(f"Folge ist bereits in der Download-Warteschlange: {ep['title']}")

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
        removed = self.podcast_engine.apply_retention_policy(self._current_podcast_id)
        self.status_lbl.setText(f"Podcast-Regeln gespeichert ({removed} alte/gespielte Folgen bereinigt).")
        self.reload_podcast_view()

    def _unsubscribe_current_podcast(self) -> None:
        if self._current_podcast_id is None:
            return
        ans = QMessageBox.question(
            self,
            "Podcast-Abo beenden",
            "Möchtest du diesen Podcast abbestellen und heruntergeladene Folgen vom Computer entfernen?",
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
        self.status_lbl.setText("Prüfe Podcast-Feeds im Hintergrund auf neue Folgen...")
        self._refresh_worker = PodcastRefreshWorker(self.podcast_engine, podcast_id)
        self._refresh_worker.progress.connect(
            lambda c, t, title: self.status_lbl.setText(f"Aktualisiere Podcast ({c}/{t}): {title}")
        )
        self._refresh_worker.episodes_to_enqueue.connect(
            lambda ids: self.download_mgr.enqueue_many([int(x) for x in ids])
        )
        self._refresh_worker.finished_all.connect(self._on_podcasts_refreshed)
        self._refresh_worker.start()

    def _on_podcasts_refreshed(self, summaries: list[dict[str, Any]]) -> None:
        new_cnt = sum(int(s.get("new_episodes") or 0) for s in summaries)
        dl_cnt = sum(int(s.get("auto_downloaded") or 0) for s in summaries)
        self.status_lbl.setText(
            f"Feed-Prüfung abgeschlossen: {new_cnt} neue Folgen gefunden, {dl_cnt} für Hintergrund-Download eingereiht."
        )
        self.reload_sidebar()
        if self.stack.currentWidget() == self.podcast_page:
            self.reload_podcast_view()

    # ---------------- Datei- & Playlist-Dialoge ----------------
    def _import_files_dialog(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Mediendateien importieren",
            str(Path.home()),
            "Medien (*.mp3 *.m4a *.aac *.flac *.ogg *.opus *.wav *.m4b *.mp4 *.m4v)",
        )
        count = 0
        for f in files:
            if self.library_mgr.import_file(f) is not None:
                count += 1
        if count:
            self.status_lbl.setText(f"{count} Mediendateien importiert.")
            self._populate_music_views()

    def _import_folder_dialog(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Musik-/Medienordner wählen", str(Path.home()))
        if not folder:
            return
        cnt = self.library_mgr.scan_directory(
            folder,
            progress_cb=lambda c, t, fn: self.status_lbl.setText(f"Scanne ({c}/{t}): {fn}"),
        )
        self.status_lbl.setText(f"{cnt} Dateien aus '{folder}' in die Mediathek aufgenommen.")
        self._populate_music_views()

    def _create_playlist_dialog(self) -> None:
        name, ok = QInputDialog.getText(self, "Neue Wiedergabeliste", "Name der Wiedergabeliste:")
        if ok and name.strip():
            pid = self.db.create_playlist(name.strip())
            self.reload_sidebar()
            self.show_playlist_view(pid)

    def open_smart_playlist_dialog(self, playlist_id: Optional[int] = None) -> None:
        dlg = SmartPlaylistDialog(self.db, playlist_id=playlist_id, parent=self)
        if dlg.exec() and dlg.created_or_updated_id is not None:
            self.reload_sidebar()
            self.show_playlist_view(dlg.created_or_updated_id)
            self.status_lbl.setText("Intelligente Wiedergabeliste gespeichert.")

    def open_selected_track_info(self) -> None:
        row = self.tracks_table.currentRow()
        if 0 <= row < len(self._displayed_tracks):
            self._open_track_info(int(self._displayed_tracks[row]["id"]))
        elif self._displayed_tracks:
            self._open_track_info(int(self._displayed_tracks[0]["id"]))
        else:
            QMessageBox.information(self, "Kein Titel ausgewählt", "Bitte wähle zuerst einen Musiktitel in der Liste aus.")

    def _open_track_info(self, track_id: int) -> None:
        dlg = TrackInfoDialog(self.db, self.library_mgr, track_id, parent=self)
        if dlg.exec():
            self.reload_sidebar()
            self._populate_music_views()
            self.status_lbl.setText("Titel-Metadaten, Liedtext & Cover gespeichert.")

    def open_equalizer_dialog(self) -> None:
        dlg = EqualizerDialog(self.db, self.player, parent=self)
        if dlg.exec():
            self.status_lbl.setText(
                f"Equalizer aktiv: {self.player.eq_preset} • Crossfade: {self.player.crossfade_sec}s"
            )

    def open_cd_rip_dialog(self) -> None:
        detected_cd = self.library_mgr.detect_audio_cd_device() or "/dev/cdrom"
        src, ok = QInputDialog.getText(
            self,
            "Audio-CD importieren (Ripping)",
            "CD-Laufwerk (/dev/cdrom, /dev/sr0) oder gemounteter Audio-CD-Ordner:",
            text=detected_cd,
        )
        if not ok or not src.strip():
            return
        album_title, ok2 = QInputDialog.getText(
            self,
            "Audio-CD Albumtitel",
            "Albumtitel für die importierten CD-Tracks:",
            text="Importierte Audio-CD",
        )
        if not ok2:
            return
        dest_dir = QFileDialog.getExistingDirectory(
            self,
            "Zielordner für gerippte MP3-Dateien wählen",
            str(Path.home() / "Musik"),
        )
        if not dest_dir:
            return
        imported, msg = self.library_mgr.rip_audio_cd(
            output_dir=dest_dir,
            album_artist="Audio-CD",
            album_title=album_title.strip() or "Importierte Audio-CD",
            bitrate_kbps=256,
            device_path=src.strip(),
            progress_cb=lambda st: self.status_lbl.setText(st),
        )
        self.status_lbl.setText(msg)
        if imported > 0:
            self._populate_music_views()
            QMessageBox.information(self, "Audio-CD importiert", msg)
        else:
            QMessageBox.warning(self, "CD-Import Hinweis", msg)

    def _on_cycle_speed(self) -> None:
        new_rate = self.player.cycle_playback_rate()
        self.speed_btn.setText(f"{new_rate:g}×")
        self.status_lbl.setText(f"Wiedergabetempo gesetzt auf {new_rate:g}×")

    def _export_opml_dialog(self) -> None:
        dest, _ = QFileDialog.getSaveFileName(self, "OPML speichern", "tunesync_podcasts.opml", "OPML (*.opml)")
        if dest:
            self.podcast_engine.export_opml(dest)
            self.status_lbl.setText(f"OPML exportiert nach {dest}")

    def _on_device_sync_completed(self, msg: str) -> None:
        self.status_lbl.setText(msg)
        self.reload_sidebar()
        if self.stack.currentWidget() == self.podcast_page:
            self.reload_podcast_view()
        elif self.stack.currentWidget() == self.music_page:
            self._populate_music_views()

    # ---------------- Player-Anbindung ----------------
    def _connect_player_signals(self) -> None:
        self._cur_duration = 0.0
        self.player.state_changed.connect(
            lambda st: self.play_btn.setText("⏸" if st == "playing" else "▶")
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

    # ---------------- Hintergrund-Scheduler (Auto-Podcast & Live-Akku/USB-Sync) ----------------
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
        # Auch bei geändertem Akkustand / Ladezustand Seitenleiste & offene Geräteseite aktualisieren!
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
                    self.status_lbl.setText(f"Apple-Gerät '{dev.name}' erkannt — starte automatische Synchronisierung...")
                    self.device_page.load_device(dev)
                    self.device_page.trigger_sync()
