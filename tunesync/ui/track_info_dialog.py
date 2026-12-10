"""Klassischer iTunes 'Informationen'-Dialog (Strg+I):
Bearbeitet ID3 / MP4 / FLAC Metadaten, Wertung, eingebettetes Cover-Artwork, Liedtext (Lyrics) und Kommentare."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from PyQt6.QtCore import Qt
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


class TrackInfoDialog(QDialog):
    """iTunes-inspirierter Strg+I Metadaten- & Cover-Editor."""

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

        self.setWindowTitle(f"Informationen — {self.track.get('title', '')}")
        self.resize(560, 500)

        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)

        # Kompakter Header mit Cover & Titel
        hdr = QHBoxLayout()
        self.hdr_cover = QLabel(self)
        self.hdr_cover.setFixedSize(64, 64)
        self._refresh_cover_preview(self.track.get("artwork_path") or "")
        hdr.addWidget(self.hdr_cover)

        hdr_txt = QVBoxLayout()
        self.hdr_title = QLabel(f"<b>{self.track.get('title') or ''}</b>", self)
        self.hdr_title.setStyleSheet("font-size: 15px;")
        self.hdr_sub = QLabel(f"{self.track.get('artist') or ''} — {self.track.get('album') or ''}", self)
        self.hdr_sub.setStyleSheet("color: #6e6e73;")
        hdr_txt.addWidget(self.hdr_title)
        hdr_txt.addWidget(self.hdr_sub)
        hdr.addLayout(hdr_txt, 1)
        root.addLayout(hdr)

        self.tabs = QTabWidget(self)
        root.addWidget(self.tabs, 1)

        # Tab 1: Details
        det_tab = QWidget(self)
        form = QFormLayout(det_tab)
        form.setSpacing(8)
        self.title_edit = QLineEdit(str(self.track.get("title") or ""), det_tab)
        self.artist_edit = QLineEdit(str(self.track.get("artist") or ""), det_tab)
        self.album_edit = QLineEdit(str(self.track.get("album") or ""), det_tab)
        self.album_artist_edit = QLineEdit(str(self.track.get("album_artist") or ""), det_tab)
        self.genre_edit = QLineEdit(str(self.track.get("genre") or ""), det_tab)

        num_row = QHBoxLayout()
        self.track_no_spin = QSpinBox(det_tab)
        self.track_no_spin.setRange(0, 999)
        self.track_no_spin.setValue(int(self.track.get("track_number") or 0))
        self.year_spin = QSpinBox(det_tab)
        self.year_spin.setRange(0, 2100)
        self.year_spin.setValue(int(self.track.get("year") or 0))
        num_row.addWidget(QLabel("Titel-Nr.:"))
        num_row.addWidget(self.track_no_spin)
        num_row.addSpacing(14)
        num_row.addWidget(QLabel("Jahr:"))
        num_row.addWidget(self.year_spin)
        num_row.addStretch()

        self.rating_combo = QComboBox(det_tab)
        for stars in range(6):
            lbl = "Keine Wertung" if stars == 0 else ("★" * stars + "☆" * (5 - stars))
            self.rating_combo.addItem(lbl, stars)
        self.rating_combo.setCurrentIndex(max(0, min(5, int(self.track.get("rating") or 0))))

        self.kind_combo = QComboBox(det_tab)
        self.kind_combo.addItem("Musik", "music")
        self.kind_combo.addItem("Hörbuch (Audiobook)", "audiobook")
        self.kind_combo.addItem("Musikvideo / Film", "video")
        idx_k = self.kind_combo.findData(self.track.get("media_kind") or "music")
        if idx_k >= 0:
            self.kind_combo.setCurrentIndex(idx_k)

        self.comment_edit = QLineEdit(str(self.track.get("comment") or ""), det_tab)

        form.addRow("Titel:", self.title_edit)
        form.addRow("Künstler:", self.artist_edit)
        form.addRow("Album:", self.album_edit)
        form.addRow("Album-Künstler:", self.album_artist_edit)
        form.addRow("Genre:", self.genre_edit)
        form.addRow("Nummer & Jahr:", num_row)
        form.addRow("Wertung:", self.rating_combo)
        form.addRow("Medienart:", self.kind_combo)
        form.addRow("Kommentar:", self.comment_edit)
        self.tabs.addTab(det_tab, "Details")

        # Tab 2: Cover-Art
        cov_tab = QWidget(self)
        cov_lay = QVBoxLayout(cov_tab)
        self.large_cover_lbl = QLabel(cov_tab)
        self.large_cover_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.large_cover_lbl.setFixedSize(220, 220)
        cov_center = QHBoxLayout()
        cov_center.addStretch()
        cov_center.addWidget(self.large_cover_lbl)
        cov_center.addStretch()
        cov_lay.addLayout(cov_center)
        choose_cov_btn = QPushButton("Neues Cover-Bild auswählen (JPG / PNG) …", cov_tab)
        choose_cov_btn.clicked.connect(self._choose_cover)
        cov_lay.addWidget(choose_cov_btn)
        cov_lay.addStretch()
        self.tabs.addTab(cov_tab, "Cover")
        self._refresh_large_cover(self.track.get("artwork_path") or "")

        # Tab 3: Liedtext (Lyrics)
        lyr_tab = QWidget(self)
        lyr_lay = QVBoxLayout(lyr_tab)
        lyr_lay.addWidget(QLabel("Eigener Liedtext / Shownotes (wird in USLT / ©lyr / Vorbis gespeichert):"))
        self.lyrics_edit = QPlainTextEdit(str(self.track.get("lyrics") or ""), lyr_tab)
        lyr_lay.addWidget(self.lyrics_edit, 1)
        self.tabs.addTab(lyr_tab, "Liedtext")

        # Tab 4: Datei
        file_tab = QWidget(self)
        file_form = QFormLayout(file_tab)
        size_mb = float(self.track.get("file_size") or 0) / (1024 * 1024)
        dur_s = int(round(float(self.track.get("duration_sec") or 0)))
        file_form.addRow("Speicherort:", QLabel(str(self.track.get("file_path") or "")))
        file_form.addRow("Dateigröße:", QLabel(f"{size_mb:.2f} MB"))
        file_form.addRow("Bitrate:", QLabel(f"{self.track.get('bitrate_kbps') or 0} kbps"))
        file_form.addRow("Dauer:", QLabel(f"{dur_s // 60}:{dur_s % 60:02d} min"))
        file_form.addRow("Wiedergaben:", QLabel(str(self.track.get("play_count") or 0)))
        file_form.addRow("Hinzugefügt am:", QLabel(str(self.track.get("date_added") or "")))
        self.tabs.addTab(file_tab, "Datei")

        # Buttons unten
        btns = QHBoxLayout()
        btns.addStretch()
        cancel_btn = QPushButton("Abbrechen", self)
        cancel_btn.clicked.connect(self.reject)
        ok_btn = QPushButton("OK (In Datei && Mediathek speichern)", self)
        ok_btn.setObjectName("PrimaryBtn")
        ok_btn.clicked.connect(self._save)
        btns.addWidget(cancel_btn)
        btns.addWidget(ok_btn)
        root.addLayout(btns)

    def _refresh_cover_preview(self, img_path: str) -> None:
        pix = make_cover_pixmap(
            str(self.track.get("album") or self.track.get("title") or "♪"),
            str(self.track.get("artist") or ""),
            artwork_path=img_path,
            size=64,
            radius=8,
        )
        self.hdr_cover.setPixmap(pix)

    def _refresh_large_cover(self, img_path: str) -> None:
        pix = make_cover_pixmap(
            str(self.track.get("album") or self.track.get("title") or "♪"),
            str(self.track.get("artist") or ""),
            artwork_path=img_path,
            size=210,
            radius=12,
        )
        self.large_cover_lbl.setPixmap(pix)

    def _choose_cover(self) -> None:
        fn, _ = QFileDialog.getOpenFileName(
            self,
            "Album-Cover auswählen",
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
            QMessageBox.warning(self, "Fehler beim Speichern", msg)
            return
        self.accept()
