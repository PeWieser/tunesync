"""Metadaten- & Cover-Editor (Strg+I) mit integriertem Online-Abruf, Sprachwahl & Multi-Cover-Galerie:
- Filme & Serien: TMDB (Sprachauswahl Systemsprache / DE / EN / FR / ES / IT / JA …, Poster-Galerie inkl. textloser & mehrsprachiger Cover, Dateinamen-Erkennung S01E02 & verlustfreies FFmpeg-Schreiben)
- Musik: MusicBrainz + Cover Art Archive (mehrere Release-/Booklet-Cover), TheAudioDB, Apple/iTunes Search
- Hörbücher: OpenLibrary (Edition-Cover), Google Books (Sprachfilter), Apple Books."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QSize, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.database import Database
from ..core.i18n import tr
from ..core.library import MediaLibraryManager
from ..core.metadata_fetcher import (
    METADATA_LANGUAGE_OPTIONS,
    CoverOption,
    MetadataCandidate,
    MetadataFetcher,
    guess_video_info_from_filename,
)
from .artwork import make_cover_pixmap
from .icons import make_glyph_icon, make_rating_icon


class MetadataSearchWorker(QThread):
    results_ready = pyqtSignal(list)
    error_occurred = pyqtSignal(str)

    def __init__(
        self,
        fetcher: MetadataFetcher,
        source_key: str,
        query: str,
        season: int = 0,
        episode: int = 0,
        language: str = "auto",
    ) -> None:
        super().__init__()
        self.fetcher = fetcher
        self.source_key = source_key
        self.query = query
        self.season = season
        self.episode = episode
        self.language = language

    def run(self) -> None:
        try:
            res = self.fetcher.search_by_source(
                self.source_key,
                self.query,
                season=self.season,
                episode=self.episode,
                language=self.language,
            )
            self.results_ready.emit(res)
        except ValueError as exc:
            if "NO_TMDB_KEY" in str(exc):
                self.error_occurred.emit(tr("info.fetch_no_tmdb_key"))
            else:
                self.error_occurred.emit(str(exc))
        except Exception as exc:
            self.error_occurred.emit(str(exc))


class CoverGalleryWorker(QThread):
    """Lädt für den ausgewählten Treffer alle verfügbaren Cover-Varianten (inkl. Vorschaubilder)."""

    gallery_ready = pyqtSignal(list)

    def __init__(
        self,
        fetcher: MetadataFetcher,
        candidate: MetadataCandidate,
        language: str = "auto",
    ) -> None:
        super().__init__()
        self.fetcher = fetcher
        self.candidate = candidate
        self.language = language

    def run(self) -> None:
        opts = self.fetcher.fetch_cover_options_for_candidate(self.candidate, language=self.language, max_covers=8)
        resolved: list[tuple[CoverOption, str]] = []
        for opt in opts:
            p = self.fetcher.download_cover_to_cache(opt.thumb_url or opt.url)
            resolved.append((opt, str(p) if p else ""))
        self.gallery_ready.emit(resolved)


class CoverDownloadWorker(QThread):
    downloaded = pyqtSignal(str)

    def __init__(self, fetcher: MetadataFetcher, url: str) -> None:
        super().__init__()
        self.fetcher = fetcher
        self.url = url

    def run(self) -> None:
        p = self.fetcher.download_cover_to_cache(self.url)
        self.downloaded.emit(str(p) if p else "")


class TrackInfoDialog(QDialog):
    """Einheitlicher Metadaten- & Cover-Editor für Musik, Filme/Serien und Hörbücher."""

    def __init__(
        self,
        db: Database,
        lib_mgr: MediaLibraryManager,
        track_id: int,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.lib_mgr = lib_mgr
        self.track_id = track_id
        self.selected_cover_path: Optional[str] = None
        self.selected_remote_cover_url: str = ""
        self.fetcher = MetadataFetcher(db)
        self._search_worker: Optional[MetadataSearchWorker] = None
        self._gallery_worker: Optional[CoverGalleryWorker] = None
        self._cov_worker: Optional[CoverDownloadWorker] = None
        self._candidates: list[MetadataCandidate] = []

        self.track = self.db.get_track(track_id)
        if not self.track:
            raise ValueError(f"Track {track_id} existiert nicht.")

        self.setWindowTitle(str(self.track.get("title") or "Info"))
        self.resize(640, 590)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        # Kompakter Header mit Cover & Titel
        hdr = QHBoxLayout()
        hdr.setSpacing(12)
        self.hdr_cover = QLabel(self)
        self.hdr_cover.setFixedSize(60, 60)
        self._refresh_cover_preview(self.track.get("artwork_path") or "")
        hdr.addWidget(self.hdr_cover)

        hdr_txt = QVBoxLayout()
        hdr_txt.setSpacing(2)
        self.hdr_title = QLabel(f"<b>{self.track.get('title') or ''}</b>", self)
        self.hdr_title.setStyleSheet("font-size: 14px; color: #1d1d1f;")
        sub_parts = [p for p in (self.track.get("artist"), self.track.get("album")) if p]
        self.hdr_sub = QLabel(" · ".join(sub_parts), self)
        self.hdr_sub.setStyleSheet("color: #545458; font-size: 12px;")
        hdr_txt.addWidget(self.hdr_title)
        hdr_txt.addWidget(self.hdr_sub)
        hdr.addLayout(hdr_txt, 1)

        # Schnell-Sprung auf Online-Abruf (Zauberstab)
        self.quick_fetch_btn = QPushButton(self)
        self.quick_fetch_btn.setObjectName("IconBtn")
        self.quick_fetch_btn.setIcon(make_glyph_icon("wand", "#0066d6", 16))
        self.quick_fetch_btn.setIconSize(QSize(16, 16))
        self.quick_fetch_btn.setToolTip(tr("info.tab_fetch"))
        self.quick_fetch_btn.clicked.connect(lambda: self.tabs.setCurrentIndex(1))
        hdr.addWidget(self.quick_fetch_btn)

        root.addLayout(hdr)

        self.tabs = QTabWidget(self)
        self.tabs.setIconSize(QSize(16, 16))
        root.addWidget(self.tabs, 1)

        # ---------------- Tab 1: Details ----------------
        det_tab = QWidget(self)
        det_lay = QVBoxLayout(det_tab)
        det_lay.setContentsMargins(12, 12, 12, 12)
        det_lay.setSpacing(8)

        self.title_edit = QLineEdit(str(self.track.get("title") or ""), det_tab)
        self.title_edit.setPlaceholderText(tr("info.title"))
        self.artist_edit = QLineEdit(str(self.track.get("artist") or ""), det_tab)
        self.artist_edit.setPlaceholderText(tr("info.artist"))
        self.album_edit = QLineEdit(str(self.track.get("album") or ""), det_tab)
        self.album_edit.setPlaceholderText(tr("info.album"))
        self.album_artist_edit = QLineEdit(str(self.track.get("album_artist") or ""), det_tab)
        self.album_artist_edit.setPlaceholderText(tr("info.album_artist"))
        self.genre_edit = QLineEdit(str(self.track.get("genre") or ""), det_tab)
        self.genre_edit.setPlaceholderText(tr("info.genre"))

        # Video-/Serien-Zeile (wie PeWieser/videometaeditor: Show, Staffel, Folge, Episode-ID)
        self.video_meta_widget = QWidget(det_tab)
        vm_lay = QHBoxLayout(self.video_meta_widget)
        vm_lay.setContentsMargins(0, 0, 0, 0)
        vm_lay.setSpacing(6)
        self.show_edit = QLineEdit(str(self.track.get("show_name") or ""), self.video_meta_widget)
        self.show_edit.setPlaceholderText(tr("info.show_name"))
        self.season_spin = QSpinBox(self.video_meta_widget)
        self.season_spin.setRange(0, 99)
        self.season_spin.setPrefix(f"{tr('info.season')} ")
        self.season_spin.setValue(int(self.track.get("season_number") or 0))
        self.episode_spin = QSpinBox(self.video_meta_widget)
        self.episode_spin.setRange(0, 999)
        self.episode_spin.setPrefix(f"{tr('info.episode_no')} ")
        self.episode_spin.setValue(int(self.track.get("episode_number") or 0))
        self.episode_id_edit = QLineEdit(str(self.track.get("episode_id") or ""), self.video_meta_widget)
        self.episode_id_edit.setPlaceholderText(tr("info.episode_id"))
        self.episode_id_edit.setFixedWidth(104)
        vm_lay.addWidget(self.show_edit, 2)
        vm_lay.addWidget(self.season_spin)
        vm_lay.addWidget(self.episode_spin)
        vm_lay.addWidget(self.episode_id_edit)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(6)
        self.track_no_spin = QSpinBox(det_tab)
        self.track_no_spin.setRange(0, 999)
        self.track_no_spin.setPrefix("# ")
        self.track_no_spin.setValue(int(self.track.get("track_number") or 0))
        self.year_spin = QSpinBox(det_tab)
        self.year_spin.setRange(0, 2100)
        self.year_spin.setValue(int(self.track.get("year") or 0))

        self.rating_combo = QComboBox(det_tab)
        self.rating_combo.setIconSize(QSize(56, 12))
        for stars in range(6):
            self.rating_combo.addItem(make_rating_icon(stars), "", stars)
        self.rating_combo.setCurrentIndex(max(0, min(5, int(self.track.get("rating") or 0))))

        self.kind_combo = QComboBox(det_tab)
        self.kind_combo.addItem(make_glyph_icon("music", "#3a3a3c", 14), tr("info.kind_music"), "music")
        self.kind_combo.addItem(make_glyph_icon("video", "#3a3a3c", 14), tr("info.kind_video"), "video")
        self.kind_combo.addItem(make_glyph_icon("audiobook", "#3a3a3c", 14), tr("info.kind_audiobook"), "audiobook")
        idx_k = self.kind_combo.findData(self.track.get("media_kind") or "music")
        if idx_k >= 0:
            self.kind_combo.setCurrentIndex(idx_k)
        self.kind_combo.currentIndexChanged.connect(self._on_media_kind_changed)

        meta_row.addWidget(self.track_no_spin)
        meta_row.addWidget(self.year_spin)
        meta_row.addWidget(self.rating_combo)
        meta_row.addWidget(self.kind_combo, 1)

        self.comment_edit = QLineEdit(str(self.track.get("comment") or ""), det_tab)
        self.comment_edit.setPlaceholderText(tr("info.comment"))

        det_lay.addWidget(self.title_edit)
        det_lay.addWidget(self.artist_edit)
        det_lay.addWidget(self.album_edit)
        det_lay.addWidget(self.album_artist_edit)
        det_lay.addWidget(self.video_meta_widget)
        det_lay.addWidget(self.genre_edit)
        det_lay.addLayout(meta_row)
        det_lay.addWidget(self.comment_edit)
        det_lay.addStretch()

        t_info = self.tabs.addTab(det_tab, make_glyph_icon("info", "#3a3a3c", 16), "")
        self.tabs.setTabToolTip(t_info, tr("info.tab_details"))

        # ---------------- Tab 2: Online-Metadaten (Sprachwahl + Cover-Auswahl) ----------------
        fetch_tab = QWidget(self)
        flay = QVBoxLayout(fetch_tab)
        flay.setContentsMargins(12, 12, 12, 12)
        flay.setSpacing(8)

        src_row = QHBoxLayout()
        src_row.setSpacing(6)
        self.source_combo = QComboBox(fetch_tab)
        self.source_combo.addItem(make_glyph_icon("video", "#3a3a3c", 14), tr("info.fetch_source_tmdb_movie"), "tmdb_movie")
        self.source_combo.addItem(make_glyph_icon("video", "#3a3a3c", 14), tr("info.fetch_source_tmdb_tv"), "tmdb_tv")
        self.source_combo.addItem(make_glyph_icon("music", "#3a3a3c", 14), tr("info.fetch_source_musicbrainz"), "musicbrainz")
        self.source_combo.addItem(make_glyph_icon("music", "#3a3a3c", 14), tr("info.fetch_source_audiodb"), "audiodb")
        self.source_combo.addItem(make_glyph_icon("music", "#3a3a3c", 14), tr("info.fetch_source_itunes_music"), "itunes_music")
        self.source_combo.addItem(make_glyph_icon("audiobook", "#3a3a3c", 14), tr("info.fetch_source_openlibrary"), "openlibrary")
        self.source_combo.addItem(make_glyph_icon("audiobook", "#3a3a3c", 14), tr("info.fetch_source_googlebooks"), "googlebooks")
        self.source_combo.addItem(make_glyph_icon("audiobook", "#3a3a3c", 14), tr("info.fetch_source_itunes_book"), "itunes_book")
        self.source_combo.currentIndexChanged.connect(self._on_fetch_source_changed)

        # Sprachauswahl für alle API-Abfragen (Systemsprache oder konkrete Sprache)
        self.fetch_lang_combo = QComboBox(fetch_tab)
        for code, label in METADATA_LANGUAGE_OPTIONS:
            disp = tr("info.lang_system") if code == "auto" else label
            self.fetch_lang_combo.addItem(make_glyph_icon("globe", "#3a3a3c", 13), disp, code)

        self.fetch_season_spin = QSpinBox(fetch_tab)
        self.fetch_season_spin.setRange(0, 99)
        self.fetch_season_spin.setPrefix(f"{tr('info.season')} ")
        self.fetch_season_spin.setValue(int(self.track.get("season_number") or 1))

        self.fetch_ep_spin = QSpinBox(fetch_tab)
        self.fetch_ep_spin.setRange(0, 999)
        self.fetch_ep_spin.setPrefix(f"{tr('info.episode_no')} ")
        self.fetch_ep_spin.setValue(int(self.track.get("episode_number") or 1))

        self.guess_fn_btn = QPushButton(fetch_tab)
        self.guess_fn_btn.setObjectName("IconBtn")
        self.guess_fn_btn.setIcon(make_glyph_icon("folder", "#3a3a3c", 15))
        self.guess_fn_btn.setToolTip(tr("info.fetch_filename_guess"))
        self.guess_fn_btn.clicked.connect(self._fill_from_filename)

        src_row.addWidget(self.source_combo, 2)
        src_row.addWidget(self.fetch_lang_combo, 1)
        src_row.addWidget(self.fetch_season_spin)
        src_row.addWidget(self.fetch_ep_spin)
        src_row.addWidget(self.guess_fn_btn)
        flay.addLayout(src_row)

        q_row = QHBoxLayout()
        q_row.setSpacing(6)
        self.fetch_query_edit = QLineEdit(fetch_tab)
        self.fetch_query_edit.setPlaceholderText(tr("info.fetch_placeholder"))
        self.fetch_query_edit.returnPressed.connect(self._start_online_search)
        self.fetch_btn = QPushButton(fetch_tab)
        self.fetch_btn.setObjectName("IconPrimaryBtn")
        self.fetch_btn.setIcon(make_glyph_icon("search", "#ffffff", 15))
        self.fetch_btn.setToolTip("Search")
        self.fetch_btn.clicked.connect(self._start_online_search)
        q_row.addWidget(self.fetch_query_edit, 1)
        q_row.addWidget(self.fetch_btn)
        flay.addLayout(q_row)

        self.fetch_table = QTableWidget(0, 4, fetch_tab)
        self.fetch_table.setHorizontalHeaderLabels([tr("col.title"), tr("col.artist"), tr("col.album"), ""])
        self.fetch_table.setAlternatingRowColors(True)
        self.fetch_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.fetch_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.fetch_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.fetch_table.verticalHeader().setVisible(False)
        fhdr = self.fetch_table.horizontalHeader()
        fhdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        fhdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        fhdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        fhdr.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.fetch_table.itemSelectionChanged.connect(self._on_candidate_selection_changed)
        self.fetch_table.cellDoubleClicked.connect(lambda _r, _c: self._apply_selected_candidate())
        flay.addWidget(self.fetch_table, 1)

        # Cover-Auswahl-Streifen (mehrere Poster/Cover pro Treffer)
        self.cover_gallery_lbl = QLabel(tr("info.covers_gallery"), fetch_tab)
        self.cover_gallery_lbl.setStyleSheet("color: #545458; font-size: 11px; font-weight: 600;")
        flay.addWidget(self.cover_gallery_lbl)

        self.cover_gallery = QListWidget(fetch_tab)
        self.cover_gallery.setObjectName("CoverGrid")
        self.cover_gallery.setViewMode(QListWidget.ViewMode.IconMode)
        self.cover_gallery.setFlow(QListWidget.Flow.LeftToRight)
        self.cover_gallery.setWrapping(False)
        self.cover_gallery.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.cover_gallery.setMovement(QListWidget.Movement.Static)
        self.cover_gallery.setIconSize(QSize(68, 92))
        self.cover_gallery.setGridSize(QSize(96, 122))
        self.cover_gallery.setFixedHeight(132)
        self.cover_gallery.setStyleSheet(
            "QListWidget { background: #f8f8fb; border: 1px solid #dcdce4; border-radius: 8px; padding: 4px; }"
            "QListWidget::item { border-radius: 6px; padding: 3px; font-size: 10px; color: #1d1d1f; }"
            "QListWidget::item:selected { background: #dceaff; color: #004ea8; font-weight: 600; border: 1px solid #0066d6; }"
        )
        self.cover_gallery.itemClicked.connect(self._on_gallery_cover_clicked)
        flay.addWidget(self.cover_gallery)

        f_bottom = QHBoxLayout()
        self.fetch_status_lbl = QLabel("", fetch_tab)
        self.fetch_status_lbl.setStyleSheet("color: #545458; font-size: 11px;")
        self.fetch_status_lbl.setWordWrap(True)
        self.apply_cand_btn = QPushButton(fetch_tab)
        self.apply_cand_btn.setObjectName("IconPrimaryBtn")
        self.apply_cand_btn.setIcon(make_glyph_icon("download", "#ffffff", 15))
        self.apply_cand_btn.setToolTip(tr("info.fetch_apply"))
        self.apply_cand_btn.clicked.connect(self._apply_selected_candidate)
        f_bottom.addWidget(self.fetch_status_lbl, 1)
        f_bottom.addWidget(self.apply_cand_btn)
        flay.addLayout(f_bottom)

        t_fetch = self.tabs.addTab(fetch_tab, make_glyph_icon("wand", "#3a3a3c", 16), "")
        self.tabs.setTabToolTip(t_fetch, tr("info.tab_fetch"))

        # ---------------- Tab 3: Cover / Poster ----------------
        cov_tab = QWidget(self)
        cov_lay = QVBoxLayout(cov_tab)
        cov_lay.setSpacing(12)
        self.large_cover_lbl = QLabel(cov_tab)
        self.large_cover_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.large_cover_lbl.setFixedSize(220, 220)
        cov_center = QHBoxLayout()
        cov_center.addStretch()
        cov_center.addWidget(self.large_cover_lbl)
        cov_center.addStretch()
        cov_lay.addLayout(cov_center)

        cov_btn_row = QHBoxLayout()
        cov_btn_row.addStretch()
        choose_cov_btn = QPushButton(cov_tab)
        choose_cov_btn.setObjectName("IconBtn")
        choose_cov_btn.setIcon(make_glyph_icon("folder", "#3a3a3c", 16))
        choose_cov_btn.setIconSize(QSize(16, 16))
        choose_cov_btn.setToolTip(tr("info.choose_image"))
        choose_cov_btn.clicked.connect(self._choose_cover)
        cov_btn_row.addWidget(choose_cov_btn)
        cov_btn_row.addStretch()
        cov_lay.addLayout(cov_btn_row)
        cov_lay.addStretch()
        t_cov = self.tabs.addTab(cov_tab, make_glyph_icon("image", "#3a3a3c", 16), "")
        self.tabs.setTabToolTip(t_cov, tr("info.tab_artwork"))
        self._refresh_large_cover(self.track.get("artwork_path") or "")

        # ---------------- Tab 4: Text / Liedtext / Handlung ----------------
        lyr_tab = QWidget(self)
        lyr_lay = QVBoxLayout(lyr_tab)
        self.lyrics_edit = QPlainTextEdit(str(self.track.get("lyrics") or ""), lyr_tab)
        self.lyrics_edit.setPlaceholderText(tr("info.lyrics_synopsis"))
        lyr_lay.addWidget(self.lyrics_edit, 1)
        t_lyr = self.tabs.addTab(lyr_tab, make_glyph_icon("text", "#3a3a3c", 16), "")
        self.tabs.setTabToolTip(t_lyr, tr("info.tab_text"))

        # ---------------- Tab 5: Datei ----------------
        file_tab = QWidget(self)
        file_lay = QVBoxLayout(file_tab)
        file_lay.setContentsMargins(14, 14, 14, 14)
        file_lay.setSpacing(8)
        size_mb = float(self.track.get("file_size") or 0) / (1024 * 1024)
        dur_s = int(round(float(self.track.get("duration_sec") or 0)))
        stats_lbl = QLabel(
            f"<b>{dur_s // 60}:{dur_s % 60:02d}</b>  ·  "
            f"{self.track.get('bitrate_kbps') or 0} kbps  ·  "
            f"{size_mb:.2f} MB  ·  "
            f"#{self.track.get('play_count') or 0}"
        )
        stats_lbl.setStyleSheet("color: #1d1d1f; font-size: 13px;")
        path_lbl = QLabel(str(self.track.get("file_path") or ""))
        path_lbl.setWordWrap(True)
        path_lbl.setStyleSheet("color: #545458; font-size: 11px;")
        date_lbl = QLabel(str(self.track.get("added_at") or self.track.get("date_added") or "")[:16])
        date_lbl.setStyleSheet("color: #545458; font-size: 11px;")
        file_lay.addWidget(stats_lbl)
        file_lay.addWidget(path_lbl)
        file_lay.addWidget(date_lbl)
        file_lay.addStretch()
        t_file = self.tabs.addTab(file_tab, make_glyph_icon("folder", "#3a3a3c", 16), "")
        self.tabs.setTabToolTip(t_file, tr("info.tab_file"))

        # Unten: Bestätigung / Schließen
        btns = QHBoxLayout()
        btns.addStretch()
        cancel_btn = QPushButton(self)
        cancel_btn.setObjectName("IconBtn")
        cancel_btn.setIcon(make_glyph_icon("close", "#3a3a3c", 15))
        cancel_btn.setToolTip(tr("tip.cancel"))
        cancel_btn.clicked.connect(self.reject)
        ok_btn = QPushButton(self)
        ok_btn.setObjectName("IconPrimaryBtn")
        ok_btn.setIcon(make_glyph_icon("check", "#ffffff", 15))
        ok_btn.setToolTip(tr("tip.save"))
        ok_btn.clicked.connect(self._save)
        btns.addWidget(cancel_btn)
        btns.addWidget(ok_btn)
        root.addLayout(btns)

        self._init_default_fetch_controls()
        self._on_media_kind_changed()

    def _init_default_fetch_controls(self) -> None:
        mk = str(self.track.get("media_kind") or "music")
        if mk == "video":
            has_se = int(self.track.get("season_number") or 0) > 0 or bool(self.track.get("show_name"))
            target_src = "tmdb_tv" if has_se else "tmdb_movie"
            q = str(self.track.get("show_name") or self.track.get("title") or "")
        elif mk == "audiobook":
            target_src = "openlibrary"
            q = " ".join(p for p in (self.track.get("title"), self.track.get("artist")) if p and "Unbekannt" not in str(p))
        else:
            target_src = "musicbrainz"
            parts = [
                str(p)
                for p in (self.track.get("artist"), self.track.get("title"))
                if p and "Unbekannt" not in str(p)
            ]
            q = " - ".join(parts) if parts else str(self.track.get("title") or "")

        idx = self.source_combo.findData(target_src)
        if idx >= 0:
            self.source_combo.setCurrentIndex(idx)
        self.fetch_query_edit.setText(q.strip())
        self._on_fetch_source_changed()

    def _on_media_kind_changed(self) -> None:
        is_video = self.kind_combo.currentData() == "video"
        self.video_meta_widget.setVisible(is_video)
        self.album_artist_edit.setVisible(not is_video)

    def _on_fetch_source_changed(self) -> None:
        is_tv = self.source_combo.currentData() == "tmdb_tv"
        self.fetch_season_spin.setVisible(is_tv)
        self.fetch_ep_spin.setVisible(is_tv)

    def _fill_from_filename(self) -> None:
        guess = guess_video_info_from_filename(str(self.track.get("file_path") or ""))
        if guess.get("is_tv"):
            idx = self.source_combo.findData("tmdb_tv")
            if idx >= 0:
                self.source_combo.setCurrentIndex(idx)
            self.fetch_query_edit.setText(str(guess.get("show_name") or guess.get("title") or ""))
            self.fetch_season_spin.setValue(int(guess.get("season_number") or 1))
            self.fetch_ep_spin.setValue(int(guess.get("episode_number") or 1))
            self.show_edit.setText(str(guess.get("show_name") or ""))
            self.season_spin.setValue(int(guess.get("season_number") or 0))
            self.episode_spin.setValue(int(guess.get("episode_number") or 0))
            self.episode_id_edit.setText(str(guess.get("episode_id") or ""))
        else:
            self.fetch_query_edit.setText(str(guess.get("title") or ""))
            if guess.get("year"):
                self.year_spin.setValue(int(guess["year"]))

    def _start_online_search(self) -> None:
        q = self.fetch_query_edit.text().strip()
        if not q:
            return
        src_key = str(self.source_combo.currentData())
        lang_code = str(self.fetch_lang_combo.currentData() or "auto")
        self.fetch_btn.setEnabled(False)
        self.cover_gallery.clear()
        self.fetch_status_lbl.setText(f"{q}…")
        self._search_worker = MetadataSearchWorker(
            self.fetcher,
            src_key,
            q,
            season=int(self.fetch_season_spin.value()),
            episode=int(self.fetch_ep_spin.value()),
            language=lang_code,
        )
        self._search_worker.results_ready.connect(self._on_search_results)
        self._search_worker.error_occurred.connect(self._on_search_error)
        self._search_worker.start()

    def _on_search_results(self, items: list[MetadataCandidate]) -> None:
        self.fetch_btn.setEnabled(True)
        self._candidates = items
        self.fetch_table.setRowCount(len(items))
        for r, c in enumerate(items):
            self.fetch_table.setItem(r, 0, QTableWidgetItem(c.title))
            self.fetch_table.setItem(r, 1, QTableWidgetItem(c.artist))
            self.fetch_table.setItem(r, 2, QTableWidgetItem(c.album or c.genre))
            yr_it = QTableWidgetItem(str(c.year) if c.year > 0 else "")
            yr_it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            self.fetch_table.setItem(r, 3, yr_it)
        self.fetch_status_lbl.setText(f"{len(items)}")
        if items:
            self.fetch_table.selectRow(0)

    def _on_candidate_selection_changed(self) -> None:
        row = self.fetch_table.currentRow()
        if row < 0 or row >= len(self._candidates):
            return
        cand = self._candidates[row]
        self.selected_remote_cover_url = cand.cover_url
        self.cover_gallery.clear()

        # Sofort bekannte Cover-Optionen als Platzhalter-Kacheln zeigen, parallel echte Thumbnails nachladen
        if cand.cover_options:
            for idx, opt in enumerate(cand.cover_options):
                pix = make_cover_pixmap(opt.label or cand.title, cand.artist, "", size=72, radius=6)
                it = QListWidgetItem(QIcon(pix), opt.label or f"Cover {idx + 1}")
                it.setData(Qt.ItemDataRole.UserRole, (opt.url, ""))
                it.setToolTip(f"{opt.label} · {opt.url}")
                self.cover_gallery.addItem(it)
            self.cover_gallery.setCurrentRow(0)

        lang_code = str(self.fetch_lang_combo.currentData() or "auto")
        self._gallery_worker = CoverGalleryWorker(self.fetcher, cand, language=lang_code)
        self._gallery_worker.gallery_ready.connect(self._on_gallery_loaded)
        self._gallery_worker.start()

    def _on_gallery_loaded(self, items: list[tuple[CoverOption, str]]) -> None:
        if not items:
            return
        self.cover_gallery.clear()
        for idx, (opt, local_thumb) in enumerate(items):
            if local_thumb and Path(local_thumb).is_file():
                pm = QPixmap(local_thumb)
                if not pm.isNull():
                    scaled = pm.scaled(68, 92, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                    ico = QIcon(scaled)
                else:
                    ico = QIcon(make_cover_pixmap(opt.label or "C", "", "", size=68, radius=6))
            else:
                ico = QIcon(make_cover_pixmap(opt.label or "C", "", "", size=68, radius=6))
            it = QListWidgetItem(ico, (opt.label or f"Cover {idx + 1}")[:15])
            it.setData(Qt.ItemDataRole.UserRole, (opt.url, local_thumb))
            it.setToolTip(opt.label or opt.url)
            self.cover_gallery.addItem(it)
        if self.cover_gallery.count() > 0:
            self.cover_gallery.setCurrentRow(0)
            first_url, first_local = self.cover_gallery.item(0).data(Qt.ItemDataRole.UserRole)
            self.selected_remote_cover_url = first_url
            if first_local and Path(first_local).is_file():
                self.selected_cover_path = first_local
                self._refresh_cover_preview(first_local)
                self._refresh_large_cover(first_local)

    def _on_gallery_cover_clicked(self, item: QListWidgetItem) -> None:
        data = item.data(Qt.ItemDataRole.UserRole)
        if not data:
            return
        full_url, local_thumb = data
        self.selected_remote_cover_url = full_url or ""
        if local_thumb and Path(local_thumb).is_file():
            self.selected_cover_path = local_thumb
            self._refresh_cover_preview(local_thumb)
            self._refresh_large_cover(local_thumb)
        if full_url:
            self._cov_worker = CoverDownloadWorker(self.fetcher, full_url)
            self._cov_worker.downloaded.connect(self._on_gallery_hi_res_downloaded)
            self._cov_worker.start()

    def _on_gallery_hi_res_downloaded(self, path_str: str) -> None:
        if path_str and Path(path_str).is_file():
            self.selected_cover_path = path_str
            self._refresh_cover_preview(path_str)
            self._refresh_large_cover(path_str)

    def _on_search_error(self, msg: str) -> None:
        self.fetch_btn.setEnabled(True)
        self.fetch_status_lbl.setText(msg)

    def _apply_selected_candidate(self) -> None:
        row = self.fetch_table.currentRow()
        if row < 0 or row >= len(self._candidates):
            return
        c = self._candidates[row]
        if c.title:
            self.title_edit.setText(c.title)
            self.hdr_title.setText(f"<b>{c.title}</b>")
        if c.artist:
            self.artist_edit.setText(c.artist)
        if c.album:
            self.album_edit.setText(c.album)
        if c.album_artist:
            self.album_artist_edit.setText(c.album_artist)
        if c.genre:
            self.genre_edit.setText(c.genre)
        if c.year > 0:
            self.year_spin.setValue(c.year)
        if c.track_number > 0:
            self.track_no_spin.setValue(c.track_number)
        if c.description:
            self.lyrics_edit.setPlainText(c.description)
        if c.show_name:
            self.show_edit.setText(c.show_name)
        if c.season_number > 0:
            self.season_spin.setValue(c.season_number)
        if c.episode_number > 0:
            self.episode_spin.setValue(c.episode_number)
        if c.episode_id:
            self.episode_id_edit.setText(c.episode_id)

        idx_k = self.kind_combo.findData(c.media_kind)
        if idx_k >= 0:
            self.kind_combo.setCurrentIndex(idx_k)

        sub_parts = [p for p in (self.artist_edit.text(), self.album_edit.text()) if p]
        self.hdr_sub.setText(" · ".join(sub_parts))

        target_url = self.selected_remote_cover_url or c.cover_url
        if target_url:
            self.fetch_status_lbl.setText("Cover…")
            self._cov_worker = CoverDownloadWorker(self.fetcher, target_url)
            self._cov_worker.downloaded.connect(self._on_remote_cover_ready)
            self._cov_worker.start()
        else:
            self.tabs.setCurrentIndex(0)

    def _on_remote_cover_ready(self, path_str: str) -> None:
        if path_str and Path(path_str).is_file():
            self.selected_cover_path = path_str
            self._refresh_cover_preview(path_str)
            self._refresh_large_cover(path_str)
        self.fetch_status_lbl.setText("")
        self.tabs.setCurrentIndex(0)

    def _refresh_cover_preview(self, img_path: str) -> None:
        pix = make_cover_pixmap(
            str(self.track.get("album") or self.track.get("title") or "Album"),
            str(self.track.get("artist") or ""),
            img_path,
            size=60,
            radius=8,
        )
        self.hdr_cover.setPixmap(pix)

    def _refresh_large_cover(self, img_path: str) -> None:
        pix = make_cover_pixmap(
            str(self.track.get("album") or self.track.get("title") or "Album"),
            str(self.track.get("artist") or ""),
            img_path,
            size=220,
            radius=12,
        )
        self.large_cover_lbl.setPixmap(pix)

    def _choose_cover(self) -> None:
        f, _ = QFileDialog.getOpenFileName(
            self,
            tr("info.choose_image"),
            str(Path.home()),
            "Images (*.jpg *.jpeg *.png *.webp)",
        )
        if f:
            self.selected_cover_path = f
            self._refresh_cover_preview(f)
            self._refresh_large_cover(f)

    def _save(self) -> None:
        fields = {
            "title": self.title_edit.text().strip() or str(self.track.get("title") or ""),
            "artist": self.artist_edit.text().strip(),
            "album": self.album_edit.text().strip(),
            "album_artist": self.album_artist_edit.text().strip(),
            "genre": self.genre_edit.text().strip(),
            "track_number": int(self.track_no_spin.value()),
            "year": int(self.year_spin.value()),
            "rating": int(self.rating_combo.currentData() or 0),
            "media_kind": str(self.kind_combo.currentData() or "music"),
            "lyrics": self.lyrics_edit.toPlainText().strip(),
            "comment": self.comment_edit.text().strip(),
            "show_name": self.show_edit.text().strip(),
            "season_number": int(self.season_spin.value()),
            "episode_number": int(self.episode_spin.value()),
            "episode_id": self.episode_id_edit.text().strip(),
        }
        ok, msg = self.lib_mgr.update_track_and_tags(
            self.track_id,
            fields,
            new_cover_path=self.selected_cover_path,
        )
        if not ok:
            QMessageBox.warning(self, "TuneSync", msg)
            return
        self.accept()
