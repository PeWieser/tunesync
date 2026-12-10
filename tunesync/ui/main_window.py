"""Hauptfenster von TuneSync Linux im klassischen iTunes-Layout:
- Obere Leiste: Transportsteuerung (Zurück, Play/Pause, Vor), Lautstärke, zentrales iTunes-LCD-Display (Titel, Fortschritt), globale Suche
- Linke Seitenleiste: Mediathek (Musik, Podcasts, Hörbücher, Videos), Abonnierte Podcasts, Apple-Geräte (USB Auto-Erkennung), Wiedergabelisten
- Hauptbereich (QStackedWidget):
  1. Musik-/Medien-Tabelle (inkl. Häkchen für Sync, Sterne-Bewertung, Rechtsklick -> Zu Playlist hinzufügen)
  2. Podcast-Ansicht (Split-Ansicht wie iTunes: oben Podcast-Einstellungen & Aktionen, Mitte Episodenliste mit blauem Ungespielt-Punkt & Download-Status, unten Shownotes)
  3. Apple-Geräte-Konfigurations- & Sync-Panel (iPhone/iPad & klassische iPods)
- Hintergrund-Scheduler: Prüft periodisch Podcast-Feeds, lädt neue Episoden automatisch herunter und erkennt neu angesteckte Apple-Geräte für den Auto-Sync.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from PyQt6.QtCore import Qt, QThread, QTimer, pyqtSignal
from PyQt6.QtGui import QAction
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSlider,
    QSplitter,
    QStackedWidget,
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
from ..core.library import MediaLibraryManager
from ..core.player import AudioPlayerBackend
from ..core.podcasts import PodcastEngine
from .device_panel import DeviceSummaryPanel
from .podcast_dialog import PodcastDirectoryDialog
from .styles import ITUNES_QSS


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
    progress = pyqtSignal(int, int, str)
    finished_all = pyqtSignal(list)

    def __init__(self, engine: PodcastEngine, single_podcast_id: Optional[int] = None) -> None:
        super().__init__()
        self.engine = engine
        self.single_podcast_id = single_podcast_id

    def run(self) -> None:
        if self.single_podcast_id is not None:
            try:
                res = self.engine.refresh_podcast(self.single_podcast_id)
                self.finished_all.emit([res])
            except Exception as exc:
                self.finished_all.emit([{"title": "Podcast", "error": str(exc), "new_episodes": 0, "auto_downloaded": 0}])
        else:
            res_list = self.engine.refresh_all_podcasts(
                progress_cb=lambda cur, tot, title: self.progress.emit(cur, tot, title)
            )
            self.finished_all.emit(res_list)


class EpisodeDownloadWorker(QThread):
    finished_ep = pyqtSignal(int, str)
    failed_ep = pyqtSignal(int, str)

    def __init__(self, engine: PodcastEngine, episode_id: int) -> None:
        super().__init__()
        self.engine = engine
        self.episode_id = episode_id

    def run(self) -> None:
        try:
            p = self.engine.download_episode(self.episode_id)
            self.finished_ep.emit(self.episode_id, str(p))
        except Exception as exc:
            self.failed_ep.emit(self.episode_id, str(exc))


class TuneSyncMainWindow(QMainWindow):
    """iTunes-inspirierte Hauptanwendung für Linux."""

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
        self.enable_demo_device = enable_demo_device

        self._devices_by_udid: dict[str, AppleDevice] = {}
        self._known_connected_udids: set[str] = set()
        self._current_view_mode: str = "music"
        self._current_playlist_id: Optional[int] = None
        self._current_podcast_id: Optional[int] = None
        self._displayed_tracks: list[dict[str, Any]] = []
        self._displayed_episodes: list[dict[str, Any]] = []
        self._playing_episode_id: Optional[int] = None
        self._refresh_worker: Optional[PodcastRefreshWorker] = None
        self._dl_workers: list[EpisodeDownloadWorker] = []

        self.setWindowTitle("TuneSync — Medien, Podcasts & Apple-Geräte-Sync für Linux")
        self.resize(1280, 800)
        self.setStyleSheet(ITUNES_QSS)

        self._build_menubar()
        self._build_ui()
        self._connect_player_signals()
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

        file_menu.addSeparator()
        act_export_opml = QAction("Podcast-Abos als OPML exportieren...", self)
        act_export_opml.triggered.connect(self._export_opml_dialog)
        file_menu.addAction(act_export_opml)

        pod_menu = mb.addMenu("Podcasts")
        act_sub_dir = QAction("Apple Podcast Katalog & RSS abonnieren...", self)
        act_sub_dir.setShortcut("Ctrl+U")
        act_sub_dir.triggered.connect(self.open_podcast_directory)
        pod_menu.addAction(act_sub_dir)

        act_refresh_all = QAction("Alle Podcasts jetzt aktualisieren & neue Folgen laden", self)
        act_refresh_all.setShortcut("Ctrl+R")
        act_refresh_all.triggered.connect(lambda: self.trigger_podcast_refresh(None))
        pod_menu.addAction(act_refresh_all)

        dev_menu = mb.addMenu("Geräte")
        act_scan_dev = QAction("Nach Apple-Geräten (USB) suchen", self)
        act_scan_dev.triggered.connect(lambda: self._poll_connected_devices(initial=False))
        dev_menu.addAction(act_scan_dev)

        act_toggle_sim = QAction("Simuliertes iPhone zum Testen ein-/ausblenden", self)
        act_toggle_sim.setCheckable(True)
        act_toggle_sim.setChecked(self.enable_demo_device)
        act_toggle_sim.toggled.connect(self._toggle_demo_device)
        dev_menu.addAction(act_toggle_sim)

    # ---------------- Haupt-Layout im iTunes-Stil ----------------
    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        main_v = QVBoxLayout(central)
        main_v.setContentsMargins(0, 0, 0, 0)
        main_v.setSpacing(0)

        # 1. Obere iTunes-Leiste (Transport + LCD + Suche)
        top_bar = QFrame()
        top_bar.setObjectName("TopToolbar")
        top_bar.setFixedHeight(64)
        tb_layout = QHBoxLayout(top_bar)
        tb_layout.setContentsMargins(16, 8, 16, 8)
        tb_layout.setSpacing(12)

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

        vol_lbl = QLabel("🔊")
        self.vol_slider = QSlider(Qt.Orientation.Horizontal)
        self.vol_slider.setRange(0, 100)
        self.vol_slider.setValue(80)
        self.vol_slider.setFixedWidth(95)
        self.vol_slider.valueChanged.connect(self.player.set_volume)
        tb_layout.addWidget(vol_lbl)
        tb_layout.addWidget(self.vol_slider)

        tb_layout.addSpacing(12)

        # Zentrales iTunes LCD-Display
        lcd = QFrame()
        lcd.setObjectName("LcdDisplay")
        lcd_layout = QVBoxLayout(lcd)
        lcd_layout.setContentsMargins(14, 4, 14, 4)
        lcd_layout.setSpacing(2)

        self.lcd_title = QLabel("TuneSync Bereit")
        self.lcd_title.setObjectName("LcdTitle")
        self.lcd_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lcd_sub = QLabel("Wähle einen Song oder eine Podcast-Folge zum Abspielen")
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

        lcd_layout.addWidget(self.lcd_title)
        lcd_layout.addWidget(self.lcd_sub)
        lcd_layout.addLayout(scrub_row)
        tb_layout.addWidget(lcd, 1)

        tb_layout.addSpacing(12)

        # Suchfeld wie in iTunes rechts oben
        self.search_box = QLineEdit()
        self.search_box.setObjectName("SearchBox")
        self.search_box.setPlaceholderText("🔍 Mediathek & Podcasts durchsuchen...")
        self.search_box.setFixedWidth(250)
        self.search_box.textChanged.connect(self._on_search_changed)
        tb_layout.addWidget(self.search_box)

        main_v.addWidget(top_bar)

        # 2. Mittlerer Splitter: Linke Seitenleiste + Rechter Hauptbereich
        body_splitter = QSplitter(Qt.Orientation.Horizontal)
        body_splitter.setHandleWidth(1)

        # Linke Seitenleiste + "+ Wiedergabeliste / + Podcast" Buttons unten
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
        sidebar_footer.setStyleSheet("background: #dfe0e5; border-top: 1px solid #c5c5cc; border-right: 1px solid #cbcbd0;")
        sf_layout = QHBoxLayout(sidebar_footer)
        sf_layout.setContentsMargins(8, 6, 8, 6)
        btn_new_pl = QPushButton("+ Liste")
        btn_new_pl.clicked.connect(self._create_playlist_dialog)
        btn_new_pod = QPushButton("+ Podcast")
        btn_new_pod.clicked.connect(self.open_podcast_directory)
        sf_layout.addWidget(btn_new_pl)
        sf_layout.addWidget(btn_new_pod)
        left_v.addWidget(sidebar_footer)

        left_container.setMinimumWidth(235)
        left_container.setMaximumWidth(310)
        body_splitter.addWidget(left_container)

        # Rechter Hauptbereich (Stacked Views)
        self.stack = QStackedWidget()
        self.music_page = self._create_music_page()
        self.podcast_page = self._create_podcast_page()
        self.device_page = DeviceSummaryPanel(self.db, self.sync_mgr, self)
        self.device_page.sync_completed.connect(lambda msg: self.status_lbl.setText(msg))

        self.stack.addWidget(self.music_page)    # Index 0
        self.stack.addWidget(self.podcast_page)  # Index 1
        self.stack.addWidget(self.device_page)   # Index 2
        body_splitter.addWidget(self.stack)
        body_splitter.setStretchFactor(1, 1)

        main_v.addWidget(body_splitter, 1)

        # 3. Untere iTunes-Statusleiste
        bottom_bar = QFrame()
        bottom_bar.setObjectName("BottomStatusBar")
        bottom_bar.setFixedHeight(30)
        bb_layout = QHBoxLayout(bottom_bar)
        bb_layout.setContentsMargins(14, 0, 14, 0)
        self.status_lbl = QLabel("Bereit.")
        self.status_lbl.setStyleSheet("color: #515154; font-size: 12px;")
        self.summary_stats_lbl = QLabel("")
        self.summary_stats_lbl.setStyleSheet("color: #6e6e73; font-size: 12px;")
        bb_layout.addWidget(self.status_lbl, 1)
        bb_layout.addWidget(self.summary_stats_lbl)
        main_v.addWidget(bottom_bar)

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
        hl.addStretch()

        btn_add_folder = QPushButton("Ordner importieren...")
        btn_add_folder.clicked.connect(self._import_folder_dialog)
        btn_add_files = QPushButton("+ Dateien hinzufügen")
        btn_add_files.setObjectName("PrimaryBtn")
        btn_add_files.clicked.connect(self._import_files_dialog)
        hl.addWidget(btn_add_folder)
        hl.addWidget(btn_add_files)
        v.addWidget(header)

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

        v.addWidget(self.tracks_table, 1)
        return page

    def _create_podcast_page(self) -> QWidget:
        page = QWidget()
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)

        # Obere Podcast-Aktionsleiste (wie in iTunes Podcasts)
        header = QFrame()
        header.setObjectName("HeaderBar")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(16, 10, 16, 10)

        self.pod_header_lbl = QLabel("Podcasts — Alle Abonnements")
        self.pod_header_lbl.setStyleSheet("font-size: 18px; font-weight: 700;")
        hl.addWidget(self.pod_header_lbl)
        hl.addStretch()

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

        # Einstellungsleiste für einzelnen ausgewählten Podcast (Auto-Download, Behalten-Regel, Abo beenden)
        self.pod_settings_bar = QFrame()
        self.pod_settings_bar.setObjectName("PodSettingsBar")
        ps_layout = QHBoxLayout(self.pod_settings_bar)
        ps_layout.setContentsMargins(16, 7, 16, 7)

        self.pod_auto_dl_chk = QCheckBox("Neue Folgen automatisch laden")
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

        # Vertikaler Splitter: Episoden-Tabelle oben + Shownotes/Episodenbeschreibung unten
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
        self.btn_dl_ep = QPushButton("⬇ Folge herunterladen")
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

        v.addWidget(v_split, 1)
        return page

    # ---------------- Seitenleiste laden ----------------
    def reload_sidebar(self) -> None:
        self.sidebar.clear()

        # 1. Mediathek
        lib_root = QTreeWidgetItem(self.sidebar, ["MEDIATHEK"])
        lib_root.setFlags(Qt.ItemFlag.ItemIsEnabled)
        for label, kind, icon in [
            ("🎵  Musik", "music", "music"),
            ("🎙️  Podcasts", "podcasts", "podcasts"),
            ("📖  Hörbücher", "audiobook", "audiobook"),
            ("🎬  Filme & Videos", "video", "video"),
        ]:
            it = QTreeWidgetItem(lib_root, [label])
            it.setData(0, Qt.ItemDataRole.UserRole, ("media", kind))

        # 2. Abonnierte Podcasts direkt aufklappbar
        pods = self.db.list_podcasts()
        pod_root = QTreeWidgetItem(self.sidebar, [f"PODCAST-ABOS ({len(pods)})"])
        pod_root.setFlags(Qt.ItemFlag.ItemIsEnabled)
        for p in pods:
            unp = int(p.get("unplayed_count") or 0)
            badge = f"  [{unp}]" if unp > 0 else ""
            it = QTreeWidgetItem(pod_root, [f"🟣 {p['title']}{badge}"])
            it.setData(0, Qt.ItemDataRole.UserRole, ("podcast_sub", int(p["id"])))

        # 3. Angeschlossene Apple-Geräte
        dev_root = QTreeWidgetItem(self.sidebar, [f"APPLE-GERÄTE ({len(self._devices_by_udid)})"])
        dev_root.setFlags(Qt.ItemFlag.ItemIsEnabled)
        if not self._devices_by_udid:
            empty_dev = QTreeWidgetItem(dev_root, ["⚪ Kein Gerät per USB verbunden"])
            empty_dev.setFlags(Qt.ItemFlag.ItemIsEnabled)
        else:
            for udid, dev in self._devices_by_udid.items():
                ico = "📱" if dev.device_class == "ios_modern" else "🎧"
                it = QTreeWidgetItem(dev_root, [f"{ico}  {dev.name}"])
                it.setData(0, Qt.ItemDataRole.UserRole, ("device", udid))

        # 4. Wiedergabelisten
        pls = self.db.list_playlists()
        pl_root = QTreeWidgetItem(self.sidebar, ["WIEDERGABELISTEN"])
        pl_root.setFlags(Qt.ItemFlag.ItemIsEnabled)
        for pl in pls:
            it = QTreeWidgetItem(pl_root, [f"🎶  {pl['name']} ({pl['track_count']})"])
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
                self.show_media_view(str(val))
        elif cat == "podcast_sub":
            self.show_podcast_view(int(val))
        elif cat == "playlist":
            self.show_playlist_view(int(val))
        elif cat == "device":
            dev = self._devices_by_udid.get(str(val))
            if dev:
                self.device_page.load_device(dev)
                self.stack.setCurrentWidget(self.device_page)

    # ---------------- Ansichten aktualisieren ----------------
    def show_media_view(self, media_kind: str) -> None:
        self._current_view_mode = media_kind
        self._current_playlist_id = None
        titles = {
            "music": "Musik — Mediathek",
            "audiobook": "Hörbücher",
            "video": "Filme & Musikvideos",
        }
        self.media_header_lbl.setText(titles.get(media_kind, "Mediathek"))
        self.stack.setCurrentWidget(self.music_page)
        self._populate_tracks_table()

    def show_playlist_view(self, playlist_id: int) -> None:
        self._current_view_mode = "playlist"
        self._current_playlist_id = playlist_id
        pls = {int(p["id"]): p["name"] for p in self.db.list_playlists()}
        self.media_header_lbl.setText(f"Wiedergabeliste — {pls.get(playlist_id, '')}")
        self.stack.setCurrentWidget(self.music_page)
        self._populate_tracks_table()

    def _populate_tracks_table(self) -> None:
        search = self.search_box.text()
        if self._current_playlist_id is not None:
            tracks = self.db.list_tracks(playlist_id=self._current_playlist_id, search=search)
        else:
            tracks = self.db.list_tracks(media_kind=self._current_view_mode, search=search)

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

    def show_podcast_view(self, podcast_id: Optional[int]) -> None:
        self._current_view_mode = "podcasts"
        self._current_podcast_id = podcast_id
        self.stack.setCurrentWidget(self.podcast_page)
        self.reload_podcast_view()

    def reload_podcast_view(self) -> None:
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
        self.episodes_table.setRowCount(len(eps))

        for r, ep in enumerate(eps):
            dot = "🔵" if not ep.get("played") else "⚪"
            dot_it = QTableWidgetItem(dot)
            dot_it.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.episodes_table.setItem(r, 0, dot_it)
            self.episodes_table.setItem(r, 1, QTableWidgetItem(ep["title"]))
            self.episodes_table.setItem(r, 2, QTableWidgetItem(ep.get("podcast_title") or ""))
            pub_short = (ep.get("pub_date") or "")[:16]
            self.episodes_table.setItem(r, 3, QTableWidgetItem(pub_short))
            dur_it = QTableWidgetItem(_fmt_duration(float(ep.get("duration_sec") or 0)))
            dur_it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.episodes_table.setItem(r, 4, dur_it)

            dl_flag = "✅ Lokal" if (ep.get("downloaded") and ep.get("local_path")) else "☁️ Stream / Laden"
            sz = _fmt_size(int(ep.get("file_size") or 0))
            self.episodes_table.setItem(r, 5, QTableWidgetItem(f"{dl_flag} ({sz})"))

        dl_cnt = sum(1 for e in eps if e.get("downloaded"))
        self.summary_stats_lbl.setText(f"{len(eps)} Podcast-Folgen • {dl_cnt} lokal für Apple-Sync bereit")

    # ---------------- Interaktionen & Kontextmenüs ----------------
    def _on_search_changed(self, _txt: str) -> None:
        if self.stack.currentWidget() == self.podcast_page:
            self.reload_podcast_view()
        elif self.stack.currentWidget() == self.music_page:
            self._populate_tracks_table()

    def _on_track_item_changed(self, item: QTableWidgetItem) -> None:
        if item.column() == 0:
            tid = item.data(Qt.ItemDataRole.UserRole)
            if tid is not None:
                self.db.set_track_checked(int(tid), item.checkState() == Qt.CheckState.Checked)

    def _on_track_double_clicked(self, row: int, _col: int) -> None:
        if 0 <= row < len(self._displayed_tracks):
            t = self._displayed_tracks[row]
            self._playing_episode_id = None
            self.lcd_title.setText(t["title"])
            self.lcd_sub.setText(f"{t.get('artist', '')} — {t.get('album', '')}")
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

        pl_menu = menu.addMenu("Zu Wiedergabeliste hinzufügen")
        for pl in self.db.list_playlists():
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
        self._populate_tracks_table()

    # ---------------- Podcast-Aktionen ----------------
    def open_podcast_directory(self) -> None:
        dlg = PodcastDirectoryDialog(self.podcast_engine, self)
        dlg.podcast_subscribed.connect(self._on_podcast_added)
        dlg.exec()

    def _on_podcast_added(self, _info: dict[str, Any]) -> None:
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
            self.lcd_title.setText(ep["title"])
            self.lcd_sub.setText(f"Podcast: {ep.get('podcast_title', '')}")
            self.player.play_source(src, float(ep.get("duration_sec") or 0), float(ep.get("playback_position_sec") or 0))

    def _episodes_context_menu(self, pos) -> None:
        row = self.episodes_table.rowAt(pos.y())
        if row < 0 or row >= len(self._displayed_episodes):
            return
        self.episodes_table.selectRow(row)
        ep = self._displayed_episodes[row]
        menu = QMenu(self)
        menu.addAction("▶ Folge abspielen", lambda: self._on_episode_double_clicked(row, 0))
        menu.addAction("⬇ Folge lokal herunterladen", self._download_selected_episode)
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
        self.status_lbl.setText(f"Lade Podcast-Folge herunter: {ep['title']}...")
        worker = EpisodeDownloadWorker(self.podcast_engine, ep_id)
        worker.finished_ep.connect(self._on_ep_downloaded)
        worker.failed_ep.connect(lambda _id, err: self.status_lbl.setText(f"Download fehlgeschlagen: {err}"))
        self._dl_workers.append(worker)
        worker.start()

    def _on_ep_downloaded(self, _ep_id: int, path: str) -> None:
        self.status_lbl.setText(f"Podcast-Folge gespeichert: {Path(path).name}")
        self.reload_podcast_view()
        self.reload_sidebar()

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
        self.status_lbl.setText("Prüfe Podcast-Feeds auf neue Folgen...")
        self._refresh_worker = PodcastRefreshWorker(self.podcast_engine, podcast_id)
        self._refresh_worker.progress.connect(
            lambda c, t, title: self.status_lbl.setText(f"Aktualisiere Podcast ({c}/{t}): {title}")
        )
        self._refresh_worker.finished_all.connect(self._on_podcasts_refreshed)
        self._refresh_worker.start()

    def _on_podcasts_refreshed(self, summaries: list[dict[str, Any]]) -> None:
        new_cnt = sum(int(s.get("new_episodes") or 0) for s in summaries)
        dl_cnt = sum(int(s.get("auto_downloaded") or 0) for s in summaries)
        self.status_lbl.setText(
            f"Podcast-Aktualisierung fertig: {new_cnt} neue Folgen gefunden, {dl_cnt} automatisch heruntergeladen."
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
            self._populate_tracks_table()

    def _import_folder_dialog(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Musik-/Medienordner wählen", str(Path.home()))
        if not folder:
            return
        cnt = self.library_mgr.scan_directory(
            folder,
            progress_cb=lambda c, t, fn: self.status_lbl.setText(f"Scanne ({c}/{t}): {fn}"),
        )
        self.status_lbl.setText(f"{cnt} Dateien aus '{folder}' in die Mediathek aufgenommen.")
        self._populate_tracks_table()

    def _create_playlist_dialog(self) -> None:
        name, ok = QInputDialog.getText(self, "Neue Wiedergabeliste", "Name der Wiedergabeliste:")
        if ok and name.strip():
            pid = self.db.create_playlist(name.strip())
            self.reload_sidebar()
            self.show_playlist_view(pid)

    def _export_opml_dialog(self) -> None:
        dest, _ = QFileDialog.getSaveFileName(self, "OPML speichern", "tunesync_podcasts.opml", "OPML (*.opml)")
        if dest:
            self.podcast_engine.export_opml(dest)
            self.status_lbl.setText(f"OPML exportiert nach {dest}")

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
        if self.stack.currentWidget() == self.music_page and self._displayed_tracks:
            nxt = (self.tracks_table.currentRow() + 1) % len(self._displayed_tracks)
            self.tracks_table.selectRow(nxt)
            self._on_track_double_clicked(nxt, 0)

    def _play_prev(self) -> None:
        if self.stack.currentWidget() == self.music_page and self._displayed_tracks:
            prv = (self.tracks_table.currentRow() - 1) % len(self._displayed_tracks)
            self.tracks_table.selectRow(prv)
            self._on_track_double_clicked(prv, 0)

    # ---------------- Hintergrund-Scheduler (Auto-Podcast & USB Auto-Sync) ----------------
    def _setup_background_timers(self) -> None:
        # 1. USB-Geräte-Watcher alle 6 Sekunden
        self._usb_timer = QTimer(self)
        self._usb_timer.setInterval(6000)
        self._usb_timer.timeout.connect(lambda: self._poll_connected_devices(initial=False))
        self._usb_timer.start()

        # 2. Automatischer Podcast-Feed-Checker (Standard alle 30 Minuten wie iTunes)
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
        changed = new_udids != set(self._devices_by_udid.keys())
        self._devices_by_udid = new_map
        self._known_connected_udids = new_udids

        if changed:
            self.reload_sidebar()

        # Automatische Synchronisierung beim Anstecken eines Apple-Geräts (wie in iTunes!)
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
