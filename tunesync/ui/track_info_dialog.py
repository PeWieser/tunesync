"""Metadaten- & Cover-Editor (Strg+I):
Bearbeitet ID3 / MP4 / FLAC Metadaten, Wertung, eingebettetes Cover-Artwork, Liedtext und Kommentare."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from ..core.database import Database
from ..core.library import MediaLibraryManager
from .artwork import make_cover_pixmap
from .icons import make_glyph_icon, make_rating_icon


class TrackInfoDialog(QDialog):
    """Kompakter, selbsterklärender Metadaten- & Cover-Editor."""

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

        self.track = self.db.get_track(track_id)
        if not self.track:
            raise ValueError(f"Track {track_id} existiert nicht.")

        self.setWindowTitle(str(self.track.get("title") or "Info"))
        self.resize(520, 460)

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
        self.hdr_title.setStyleSheet("font-size: 14px;")
        sub_parts = [p for p in (self.track.get("artist"), self.track.get("album")) if p]
        self.hdr_sub = QLabel(" · ".join(sub_parts), self)
        self.hdr_sub.setStyleSheet("color: #6e6e73; font-size: 12px;")
        hdr_txt.addWidget(self.hdr_title)
        hdr_txt.addWidget(self.hdr_sub)
        hdr.addLayout(hdr_txt, 1)
        root.addLayout(hdr)

        self.tabs = QTabWidget(self)
        self.tabs.setIconSize(QSize(16, 16))
        root.addWidget(self.tabs, 1)

        # Tab 1: Info (selbsterklärende Platzhalter statt Form-Textspalte)
        det_tab = QWidget(self)
        det_lay = QVBoxLayout(det_tab)
        det_lay.setContentsMargins(12, 12, 12, 12)
        det_lay.setSpacing(8)

        self.title_edit = QLineEdit(str(self.track.get("title") or ""), det_tab)
        self.title_edit.setPlaceholderText("Titel")
        self.artist_edit = QLineEdit(str(self.track.get("artist") or ""), det_tab)
        self.artist_edit.setPlaceholderText("Künstler")
        self.album_edit = QLineEdit(str(self.track.get("album") or ""), det_tab)
        self.album_edit.setPlaceholderText("Album")
        self.album_artist_edit = QLineEdit(str(self.track.get("album_artist") or ""), det_tab)
        self.album_artist_edit.setPlaceholderText("Album-Künstler")
        self.genre_edit = QLineEdit(str(self.track.get("genre") or ""), det_tab)
        self.genre_edit.setPlaceholderText("Genre")

        meta_row = QHBoxLayout()
        self.track_no_spin = QSpinBox(det_tab)
        self.track_no_spin.setRange(0, 999)
        self.track_no_spin.setPrefix("# ")
        self.track_no_spin.setToolTip("Titelnummer")
        self.track_no_spin.setValue(int(self.track.get("track_number") or 0))
        self.year_spin = QSpinBox(det_tab)
        self.year_spin.setRange(0, 2100)
        self.year_spin.setToolTip("Erscheinungsjahr")
        self.year_spin.setValue(int(self.track.get("year") or 0))

        self.rating_combo = QComboBox(det_tab)
        self.rating_combo.setIconSize(QSize(56, 12))
        self.rating_combo.setToolTip("Wertung")
        for stars in range(6):
            self.rating_combo.addItem(make_rating_icon(stars), "", stars)
        self.rating_combo.setCurrentIndex(max(0, min(5, int(self.track.get("rating") or 0))))

        self.kind_combo = QComboBox(det_tab)
        self.kind_combo.setToolTip("Medienart")
        self.kind_combo.addItem(make_glyph_icon("music", "#3a3a3c", 14), "Musik", "music")
        self.kind_combo.addItem(make_glyph_icon("audiobook", "#3a3a3c", 14), "Hörbuch", "audiobook")
        self.kind_combo.addItem(make_glyph_icon("video", "#3a3a3c", 14), "Video", "video")
        idx_k = self.kind_combo.findData(self.track.get("media_kind") or "music")
        if idx_k >= 0:
            self.kind_combo.setCurrentIndex(idx_k)

        meta_row.addWidget(self.track_no_spin)
        meta_row.addWidget(self.year_spin)
        meta_row.addWidget(self.rating_combo)
        meta_row.addWidget(self.kind_combo, 1)

        self.comment_edit = QLineEdit(str(self.track.get("comment") or ""), det_tab)
        self.comment_edit.setPlaceholderText("Notiz")

        det_lay.addWidget(self.title_edit)
        det_lay.addWidget(self.artist_edit)
        det_lay.addWidget(self.album_edit)
        det_lay.addWidget(self.album_artist_edit)
        det_lay.addWidget(self.genre_edit)
        det_lay.addLayout(meta_row)
        det_lay.addWidget(self.comment_edit)
        det_lay.addStretch()

        t_info = self.tabs.addTab(det_tab, make_glyph_icon("info", "#3a3a3c", 16), "")
        self.tabs.setTabToolTip(t_info, "Metadaten")

        # Tab 2: Cover
        cov_tab = QWidget(self)
        cov_lay = QVBoxLayout(cov_tab)
        cov_lay.setSpacing(12)
        self.large_cover_lbl = QLabel(cov_tab)
        self.large_cover_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.large_cover_lbl.setFixedSize(216, 216)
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
        choose_cov_btn.setToolTip("Bilddatei auswählen")
        choose_cov_btn.clicked.connect(self._choose_cover)
        cov_btn_row.addWidget(choose_cov_btn)
        cov_btn_row.addStretch()
        cov_lay.addLayout(cov_btn_row)
        cov_lay.addStretch()
        t_cov = self.tabs.addTab(cov_tab, make_glyph_icon("image", "#3a3a3c", 16), "")
        self.tabs.setTabToolTip(t_cov, "Cover")
        self._refresh_large_cover(self.track.get("artwork_path") or "")

        # Tab 3: Text (Lyrics)
        lyr_tab = QWidget(self)
        lyr_lay = QVBoxLayout(lyr_tab)
        self.lyrics_edit = QPlainTextEdit(str(self.track.get("lyrics") or ""), lyr_tab)
        self.lyrics_edit.setPlaceholderText("Liedtext…")
        lyr_lay.addWidget(self.lyrics_edit, 1)
        t_lyr = self.tabs.addTab(lyr_tab, make_glyph_icon("text", "#3a3a3c", 16), "")
        self.tabs.setTabToolTip(t_lyr, "Liedtext")

        # Tab 4: Datei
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
        path_lbl.setStyleSheet("color: #6e6e73; font-size: 11px;")
        date_lbl = QLabel(str(self.track.get("date_added") or "")[:16])
        date_lbl.setStyleSheet("color: #86868b; font-size: 11px;")
        file_lay.addWidget(stats_lbl)
        file_lay.addWidget(path_lbl)
        file_lay.addWidget(date_lbl)
        file_lay.addStretch()
        t_file = self.tabs.addTab(file_tab, make_glyph_icon("folder", "#3a3a3c", 16), "")
        self.tabs.setTabToolTip(t_file, "Datei")

        # Unten: reine Symbol-Bestätigung (Schließen / Übernehmen)
        btns = QHBoxLayout()
        btns.addStretch()
        cancel_btn = QPushButton(self)
        cancel_btn.setObjectName("IconBtn")
        cancel_btn.setIcon(make_glyph_icon("close", "#3a3a3c", 15))
        cancel_btn.setToolTip("Abbrechen")
        cancel_btn.clicked.connect(self.reject)
        ok_btn = QPushButton(self)
        ok_btn.setObjectName("IconPrimaryBtn")
        ok_btn.setIcon(make_glyph_icon("check", "#ffffff", 15))
        ok_btn.setToolTip("Übernehmen")
        ok_btn.clicked.connect(self._save)
        btns.addWidget(cancel_btn)
        btns.addWidget(ok_btn)
        root.addLayout(btns)

    def _refresh_cover_preview(self, img_path: str) -> None:
        pix = make_cover_pixmap(
            str(self.track.get("album") or self.track.get("title") or "TS"),
            str(self.track.get("artist") or ""),
            artwork_path=img_path,
            size=60,
            radius=8,
        )
        self.hdr_cover.setPixmap(pix)

    def _refresh_large_cover(self, img_path: str) -> None:
        pix = make_cover_pixmap(
            str(self.track.get("album") or self.track.get("title") or "TS"),
            str(self.track.get("artist") or ""),
            artwork_path=img_path,
            size=208,
            radius=12,
        )
        self.large_cover_lbl.setPixmap(pix)

    def _choose_cover(self) -> None:
        fn, _ = QFileDialog.getOpenFileName(
            self,
            "Cover",
            str(Path.home()),
            "Bilder (*.jpg *.jpeg *.png)",
        )
        if fn:
            self.selected_cover_path = fn
            self._refresh_cover_preview(fn)
            self._refresh_large_cover(fn)

    def _save(self) -> None:
        fields = {
            "title": self.title_edit.text().strip() or self.track.get("title"),
            "artist": self.artist_edit.text().strip(),
            "album": self.album_edit.text().strip(),
            "album_artist": self.album_artist_edit.text().strip(),
            "genre": self.genre_edit.text().strip(),
            "track_number": int(self.track_no_spin.value()),
            "year": int(self.year_spin.value()),
            "rating": int(self.rating_combo.currentData()),
            "media_kind": str(self.kind_combo.currentData()),
            "comment": self.comment_edit.text().strip(),
            "lyrics": self.lyrics_edit.toPlainText().strip(),
        }
        ok, msg = self.lib_mgr.update_track_and_tags(
            self.track_id,
            fields,
            new_cover_path=self.selected_cover_path,
        )
        if not ok:
            QMessageBox.warning(self, "Speichern", msg)
            return
        self.accept()
