"""iTunes-inspirierte Download-Aktivität für Podcast-Episoden."""

from __future__ import annotations

from typing import Optional

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QDialog,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..core.download_manager import BackgroundDownloadManager
from ..core.i18n import tr
from .icons import make_glyph_icon


def _mb(b: int) -> str:
    if b <= 0:
        return "—"
    return f"{b / (1024 * 1024):.1f} MB"


def _rate(bytes_per_sec: float) -> str:
    if bytes_per_sec <= 0:
        return "—"
    if bytes_per_sec >= 1024 * 1024:
        return f"{bytes_per_sec / (1024 * 1024):.1f} MB/s"
    return f"{bytes_per_sec / 1024:.0f} KB/s"


def _eta(seconds: Optional[float]) -> str:
    if seconds is None or seconds < 0:
        return "—"
    whole = int(seconds)
    hours, remainder = divmod(whole, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes}:{seconds:02d}"


class DownloadsActivityDialog(QDialog):
    """Zeigt Warteschlange, Status, Fortschritt, Größe, Rate/ETA und Aktionen."""

    def __init__(self, dl_mgr: BackgroundDownloadManager, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.dl_mgr = dl_mgr
        self.setWindowTitle(tr("dl.title"))
        self.resize(1100, 520)
        self.setMinimumSize(940, 380)

        v = QVBoxLayout(self)
        top = QHBoxLayout()
        self.summary_lbl = QLabel("—")
        self.summary_lbl.setObjectName("DownloadSummary")
        self.summary_lbl.setStyleSheet("font-weight: 600; color: #3a3a3c;")
        self.btn_clear = QPushButton()
        self.btn_clear.setObjectName("IconBtn")
        self.btn_clear.setIcon(make_glyph_icon("trash", "#3a3a3c", 15))
        self.btn_clear.setAccessibleName(tr("dl.clear"))
        self.btn_clear.clicked.connect(self.dl_mgr.clear_finished)
        top.addWidget(self.summary_lbl, 1)
        top.addWidget(self.btn_clear)
        v.addLayout(top)

        self.table = QTableWidget(0, 7)
        self.table.setObjectName("DownloadsActivityTable")
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(38)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(6, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(6, 88)
        v.addWidget(self.table, 1)

        # Chunk-Events werden zusammengefasst; die Aktivitätsansicht bleibt auch bei großen
        # Transfers responsiv und wird nicht pro Netzwerk-Chunk komplett neu aufgebaut.
        self._refresh_timer = QTimer(self)
        self._refresh_timer.setSingleShot(True)
        self._refresh_timer.setInterval(220)
        self._refresh_timer.timeout.connect(self.refresh)

        self.dl_mgr.queue_changed.connect(self.refresh)
        self.dl_mgr.job_progress.connect(self._on_job_progress)
        self.retranslate_ui()

    def retranslate_ui(self) -> None:
        self.setWindowTitle(tr("dl.title"))
        self.btn_clear.setToolTip(tr("dl.clear"))
        self.btn_clear.setAccessibleName(tr("dl.clear"))
        self.table.setHorizontalHeaderLabels(
            [
                tr("col.episode"),
                tr("col.podcast"),
                tr("dl.status"),
                tr("dl.progress"),
                tr("dl.size"),
                tr("dl.rate_eta"),
                tr("dl.action"),
            ]
        )
        self.refresh()

    def _on_job_progress(self, _episode_id: int, _written: int, _total: int) -> None:
        if not self._refresh_timer.isActive():
            self._refresh_timer.start()

    def _cancel_episode(self, episode_id: int) -> None:
        self.dl_mgr.cancel(episode_id)

    def _pause_episode(self, episode_id: int) -> None:
        self.dl_mgr.pause(episode_id)

    def _resume_episode(self, episode_id: int) -> None:
        self.dl_mgr.resume(episode_id)

    def _retry_episode(self, episode_id: int) -> None:
        self.dl_mgr.enqueue(episode_id)

    def _action_button(self, icon: str, tip: str, callback) -> QPushButton:
        button = QPushButton(self.table)
        button.setObjectName("IconBtn")
        button.setFixedSize(30, 28)
        button.setIcon(make_glyph_icon(icon, "#3a3a3c", 13))
        button.setToolTip(tip)
        button.setAccessibleName(tip)
        button.clicked.connect(callback)
        return button

    def _action_widget(self, job) -> QWidget:
        host = QWidget(self.table)
        layout = QHBoxLayout(host)
        layout.setContentsMargins(1, 0, 1, 0)
        layout.setSpacing(3)
        eid = int(job.episode_id)
        if job.status in ("queued", "downloading"):
            pause = self._action_button(
                "pause", tr("dl.pause"), lambda _checked=False, e=eid: self._pause_episode(e)
            )
            cancel = self._action_button(
                "close", tr("dl.cancel"), lambda _checked=False, e=eid: self._cancel_episode(e)
            )
            layout.addWidget(pause)
            layout.addWidget(cancel)
        elif job.status == "paused":
            resume = self._action_button(
                "play", tr("dl.resume"), lambda _checked=False, e=eid: self._resume_episode(e)
            )
            cancel = self._action_button(
                "close", tr("dl.cancel"), lambda _checked=False, e=eid: self._cancel_episode(e)
            )
            layout.addWidget(resume)
            layout.addWidget(cancel)
        elif job.status in ("failed", "cancelled"):
            retry = self._action_button(
                "refresh", tr("dl.retry"), lambda _checked=False, e=eid: self._retry_episode(e)
            )
            layout.addWidget(retry)
        else:
            layout.addStretch()
        layout.addStretch()
        return host

    def refresh(self) -> None:
        if self._refresh_timer.isActive():
            self._refresh_timer.stop()
        jobs = self.dl_mgr.list_jobs()
        downloading = sum(job.status == "downloading" for job in jobs)
        queued = sum(job.status == "queued" for job in jobs)
        paused = sum(job.status == "paused" for job in jobs)
        self.summary_lbl.setText(
            tr("dl.summary").format(
                downloading=downloading, queued=queued, paused=paused, total=len(jobs)
            )
        )
        self.table.clearContents()
        self.table.setRowCount(len(jobs))
        status_icons = {
            "queued": ("cloud", "#8e8e93", "dl.queued"),
            "downloading": ("download", "#007aff", "dl.downloading"),
            "paused": ("pause", "#ff9500", "dl.paused"),
            "finished": ("check_circle", "#34c759", "dl.finished"),
            "failed": ("close", "#ff3b30", "dl.failed"),
            "cancelled": ("minus", "#8e8e93", "dl.cancelled"),
        }
        for row, job in enumerate(jobs):
            self.table.setRowHeight(row, 38)
            self.table.setItem(row, 0, QTableWidgetItem(job.title))
            self.table.setItem(row, 1, QTableWidgetItem(job.podcast_title))

            icon_name, icon_color, status_key = status_icons.get(
                job.status, ("cloud", "#8e8e93", "dl.queued")
            )
            status_text = tr(status_key)
            status_item = QTableWidgetItem(status_text)
            status_item.setIcon(make_glyph_icon(icon_name, icon_color, 14))
            status_item.setToolTip(f"{status_text}\n{job.error}" if job.error else status_text)
            self.table.setItem(row, 2, status_item)

            progress = QProgressBar(self.table)
            progress.setMaximumHeight(16)
            progress.setTextVisible(True)
            if job.status == "finished":
                progress.setRange(0, 100)
                progress.setValue(100)
                progress.setFormat("100%")
            elif job.bytes_total > 0:
                percent = int(min(100, round((job.bytes_done / job.bytes_total) * 100)))
                progress.setRange(0, 100)
                progress.setValue(percent)
                progress.setFormat(f"{percent}%")
            elif job.status == "downloading":
                progress.setRange(0, 0)
                progress.setFormat(tr("dl.unknown_progress"))
            else:
                progress.setRange(0, 100)
                progress.setValue(0)
                progress.setFormat("0%")
            self.table.setCellWidget(row, 3, progress)

            size_text = f"{_mb(job.bytes_done)} / {_mb(job.bytes_total)}"
            self.table.setItem(row, 4, QTableWidgetItem(size_text))
            rate_text = _rate(float(job.bytes_per_sec or 0))
            eta_text = _eta(job.eta_seconds)
            rate_item = QTableWidgetItem(f"{rate_text} · {eta_text}")
            rate_item.setToolTip(tr("dl.rate_eta_tooltip").format(rate=rate_text, eta=eta_text))
            self.table.setItem(row, 5, rate_item)
            self.table.setCellWidget(row, 6, self._action_widget(job))
