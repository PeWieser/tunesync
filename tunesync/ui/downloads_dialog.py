"""iTunes-inspirierter Download-Manager-Dialog / Aktivitätsanzeige für Hintergrunddownloads."""

from __future__ import annotations

from typing import Optional

from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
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


def _mb(b: int) -> str:
    if b <= 0:
        return "—"
    return f"{b / (1024 * 1024):.1f} MB"


class DownloadsActivityDialog(QDialog):
    """Zeigt laufende, wartende und abgeschlossene Podcast-Hintergrunddownloads mit Fortschrittsbalken."""

    def __init__(self, dl_mgr: BackgroundDownloadManager, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.dl_mgr = dl_mgr
        self.setWindowTitle("Hintergrund-Downloads — Aktivität")
        self.resize(720, 400)

        v = QVBoxLayout(self)
        top = QHBoxLayout()
        self.summary_lbl = QLabel("Keine aktiven Hintergrunddownloads.")
        self.summary_lbl.setStyleSheet("font-weight: 600;")
        btn_clear = QPushButton("Abgeschlossene ausblenden")
        btn_clear.clicked.connect(self.dl_mgr.clear_finished)
        top.addWidget(self.summary_lbl, 1)
        top.addWidget(btn_clear)
        v.addLayout(top)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Podcast-Folge", "Podcast", "Status", "Fortschritt", "Aktion"])
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(3, 180)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.ResizeToContents)
        v.addWidget(self.table, 1)

        self.dl_mgr.queue_changed.connect(self.refresh)
        self.dl_mgr.job_progress.connect(lambda _eid, _w, _t: self.refresh())
        self.refresh()

    def refresh(self) -> None:
        jobs = self.dl_mgr.list_jobs()
        active = self.dl_mgr.active_count
        self.summary_lbl.setText(
            f"Aktive Hintergrund-Downloads: {active}  •  Gesamt in Liste: {len(jobs)}"
        )
        self.table.clearContents()
        self.table.setRowCount(len(jobs))
        status_labels = {
            "queued": "⏳ Warteschlange",
            "downloading": "⬇ Lädt herunter...",
            "finished": "✅ Abgeschlossen",
            "failed": "⚠️ Fehler",
            "cancelled": "🚫 Abgebrochen",
        }
        for r, job in enumerate(jobs):
            self.table.setRowHeight(r, 34)
            self.table.setItem(r, 0, QTableWidgetItem(job.title))
            self.table.setItem(r, 1, QTableWidgetItem(job.podcast_title))
            self.table.setItem(r, 2, QTableWidgetItem(status_labels.get(job.status, job.status)))

            bar = QProgressBar(self.table)
            bar.setMaximumHeight(18)
            bar.setTextVisible(True)
            if job.status == "finished":
                bar.setRange(0, 100)
                bar.setValue(100)
                bar.setFormat("100%")
            elif job.bytes_total > 0:
                pct = int(min(100, round((job.bytes_done / job.bytes_total) * 100)))
                bar.setRange(0, 100)
                bar.setValue(pct)
                bar.setFormat(f"{pct}% ({_mb(job.bytes_done)} / {_mb(job.bytes_total)})")
            elif job.status == "downloading":
                bar.setRange(0, 0)
            else:
                bar.setRange(0, 100)
                bar.setValue(0)
            self.table.setCellWidget(r, 3, bar)

            if job.status in ("queued", "downloading"):
                btn_cancel = QPushButton("Abbrechen", self.table)
                btn_cancel.clicked.connect(lambda _c=False, eid=job.episode_id: self.dl_mgr.cancel(eid))
                self.table.setCellWidget(r, 4, btn_cancel)
            else:
                self.table.setItem(r, 4, QTableWidgetItem("—"))
