"""Hintergrund-Download-Manager (Queue & WorkerPool) für Podcast-Episoden.

Unterstützt Queue, Pause/Fortsetzen per HTTP Range, Abbruch, Retry und geglättete
Geschwindigkeits-/ETA-Werte für die Aktivitätsansicht.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass
from threading import Event
from typing import Optional

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from .database import Database
from .podcasts import DownloadPaused, PodcastEngine


@dataclass
class DownloadJob:
    episode_id: int
    title: str
    podcast_title: str
    podcast_id: int
    status: str = "queued"  # queued, downloading, paused, finished, failed, cancelled
    bytes_done: int = 0
    bytes_total: int = 0
    error: str = ""
    bytes_per_sec: float = 0.0
    eta_seconds: Optional[float] = None
    _sample_time: float = 0.0
    _sample_bytes: int = 0


class _EpisodeWorker(QThread):
    progress = pyqtSignal(int, int, int)  # episode_id, written_bytes, total_bytes
    completed = pyqtSignal(int, str)  # episode_id, local_path
    paused = pyqtSignal(int)
    failed = pyqtSignal(int, str)  # episode_id, error_msg

    def __init__(self, engine: PodcastEngine, episode_id: int) -> None:
        super().__init__()
        self.engine = engine
        self.episode_id = episode_id
        self._cancel_requested = Event()
        self._pause_requested = Event()

    def request_cancel(self) -> None:
        self._cancel_requested.set()

    def request_pause(self) -> None:
        self._pause_requested.set()

    def run(self) -> None:
        try:
            path = self.engine.download_episode(
                self.episode_id,
                progress_cb=lambda done, total: self.progress.emit(self.episode_id, done, total),
                should_pause=self._pause_requested.is_set,
                should_cancel=self._cancel_requested.is_set,
            )
            self.completed.emit(self.episode_id, str(path))
        except DownloadPaused:
            self.paused.emit(self.episode_id)
        except Exception as exc:
            self.failed.emit(self.episode_id, str(exc))


class BackgroundDownloadManager(QObject):
    """Zentrale iTunes-Downloads-Warteschlange mit parallelen Hintergrund-Threads."""

    queue_changed = pyqtSignal()
    job_progress = pyqtSignal(int, int, int)  # episode_id, bytes_done, bytes_total
    job_finished = pyqtSignal(int, str, str)  # episode_id, title, local_path
    job_failed = pyqtSignal(int, str, str)  # episode_id, title, error

    def __init__(
        self,
        db: Database,
        engine: PodcastEngine,
        max_concurrent: int = 2,
        parent: Optional[QObject] = None,
    ) -> None:
        super().__init__(parent)
        self.db = db
        self.engine = engine
        self.max_concurrent = max(1, max_concurrent)
        self._queue: deque[int] = deque()
        self._jobs: dict[int, DownloadJob] = {}
        self._workers: dict[int, _EpisodeWorker] = {}

    def enqueue(self, episode_id: int) -> bool:
        if episode_id in self._workers:
            return False
        existing = self._jobs.get(episode_id)
        if existing and existing.status in ("queued", "downloading", "paused"):
            return False

        ep = self.db.get_episode(episode_id)
        if not ep:
            return False

        job = DownloadJob(
            episode_id=episode_id,
            title=ep.get("title") or f"Folge #{episode_id}",
            podcast_title=ep.get("podcast_title") or "Podcast",
            podcast_id=int(ep.get("podcast_id") or 0),
            status="queued",
            bytes_total=int(ep.get("file_size") or 0),
        )
        self._jobs[episode_id] = job
        self._queue.append(episode_id)
        self.queue_changed.emit()
        self._pump()
        return True

    def enqueue_many(self, episode_ids: list[int]) -> int:
        added = 0
        for eid in episode_ids:
            if self.enqueue(int(eid)):
                added += 1
        return added

    def pause(self, episode_id: int) -> bool:
        job = self._jobs.get(episode_id)
        if not job or job.status not in ("queued", "downloading"):
            return False
        if episode_id in self._queue:
            self._queue.remove(episode_id)
            job.status = "paused"
            job.bytes_per_sec = 0.0
            job.eta_seconds = None
            self.queue_changed.emit()
            return True
        worker = self._workers.get(episode_id)
        if worker:
            worker.request_pause()
            return True
        return False

    def resume(self, episode_id: int) -> bool:
        job = self._jobs.get(episode_id)
        if not job or job.status != "paused":
            return False
        job.status = "queued"
        job.error = ""
        job.bytes_per_sec = 0.0
        job.eta_seconds = None
        job._sample_time = 0.0
        job._sample_bytes = job.bytes_done
        self._queue.append(episode_id)
        self.queue_changed.emit()
        self._pump()
        return True

    def cancel(self, episode_id: int) -> None:
        job = self._jobs.get(episode_id)
        if episode_id in self._queue:
            self._queue.remove(episode_id)
            if job:
                job.status = "cancelled"
                job.bytes_per_sec = 0.0
                job.eta_seconds = None
            self.queue_changed.emit()
            return
        worker = self._workers.get(episode_id)
        if worker:
            worker.request_cancel()
        elif job and job.status == "paused":
            job.status = "cancelled"
            job.bytes_per_sec = 0.0
            job.eta_seconds = None
            self.queue_changed.emit()

    @property
    def running_worker_count(self) -> int:
        return len(self._workers)

    def cancel_all(self) -> None:
        """Request cancellation for every queued, active, or paused download."""
        for episode_id in list(self._jobs):
            self.cancel(episode_id)

    def clear_finished(self) -> None:
        to_del = [
            eid for eid, job in self._jobs.items()
            if job.status in ("finished", "failed", "cancelled")
        ]
        for eid in to_del:
            self._jobs.pop(eid, None)
        self.queue_changed.emit()

    def list_jobs(self) -> list[DownloadJob]:
        return list(self._jobs.values())

    @property
    def active_count(self) -> int:
        return sum(1 for job in self._jobs.values() if job.status in ("downloading", "queued"))

    def overall_progress_percent(self) -> int:
        active = [job for job in self._jobs.values() if job.status in ("downloading", "queued")]
        if not active:
            return 100
        total = sum(max(1, job.bytes_total) for job in active)
        done = sum(min(job.bytes_done, max(1, job.bytes_total)) for job in active)
        return int(min(100, round((done / total) * 100)))

    def _pump(self) -> None:
        while len(self._workers) < self.max_concurrent and self._queue:
            eid = self._queue.popleft()
            job = self._jobs.get(eid)
            if not job or job.status in ("cancelled", "paused"):
                continue
            job.status = "downloading"
            job._sample_time = time.monotonic()
            job._sample_bytes = job.bytes_done
            worker = _EpisodeWorker(self.engine, eid)
            worker.progress.connect(self._on_worker_progress)
            worker.completed.connect(self._on_worker_completed)
            worker.paused.connect(self._on_worker_paused)
            worker.failed.connect(self._on_worker_failed)
            self._workers[eid] = worker
            worker.start()
        self.queue_changed.emit()

    def _on_worker_progress(self, eid: int, written: int, total: int) -> None:
        job = self._jobs.get(eid)
        if job:
            now = time.monotonic()
            job.bytes_done = max(0, int(written))
            if total > 0:
                job.bytes_total = int(total)
            elapsed = now - job._sample_time if job._sample_time else 0.0
            delta = max(0, job.bytes_done - job._sample_bytes)
            if elapsed >= 0.25 and delta > 0:
                sample_rate = delta / elapsed
                job.bytes_per_sec = sample_rate if job.bytes_per_sec <= 0 else (0.65 * job.bytes_per_sec + 0.35 * sample_rate)
                job._sample_time = now
                job._sample_bytes = job.bytes_done
            if job.bytes_total > job.bytes_done and job.bytes_per_sec > 0:
                job.eta_seconds = (job.bytes_total - job.bytes_done) / job.bytes_per_sec
            else:
                job.eta_seconds = None
        self.job_progress.emit(eid, written, total)

    def _on_worker_completed(self, eid: int, local_path: str) -> None:
        self._workers.pop(eid, None)
        job = self._jobs.get(eid)
        title = job.title if job else f"Folge #{eid}"
        if job:
            job.status = "finished"
            if job.bytes_total > 0:
                job.bytes_done = job.bytes_total
            else:
                try:
                    job.bytes_done = job.bytes_total = self.db.get_episode(eid).get("file_size") or 0
                except (AttributeError, TypeError):
                    pass
            job.bytes_per_sec = 0.0
            job.eta_seconds = 0.0
            if job.podcast_id:
                self.engine.apply_retention_policy(job.podcast_id)
        self.job_finished.emit(eid, title, local_path)
        self._pump()

    def _on_worker_paused(self, eid: int) -> None:
        self._workers.pop(eid, None)
        job = self._jobs.get(eid)
        if job:
            job.status = "paused"
            job.bytes_per_sec = 0.0
            job.eta_seconds = None
        self._pump()

    def _on_worker_failed(self, eid: int, err: str) -> None:
        self._workers.pop(eid, None)
        job = self._jobs.get(eid)
        title = job.title if job else f"Folge #{eid}"
        if job:
            job.status = "cancelled" if "abgebrochen" in err.lower() else "failed"
            job.error = err
            job.bytes_per_sec = 0.0
            job.eta_seconds = None
        self.job_failed.emit(eid, title, err)
        self._pump()
