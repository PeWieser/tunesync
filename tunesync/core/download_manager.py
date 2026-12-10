"""Hintergrund-Download-Manager (Queue & WorkerPool) für Podcast-Episoden:
Lädt mehrere Folgen asynchron im Hintergrund (auch bei minimiertem Fenster / MiniPlayer),
meldet Echtzeit-Byte-Fortschritte an die GUI und führt danach automatisch die Podcast-Behalten-Regeln aus."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from typing import Optional

from PyQt6.QtCore import QObject, QThread, pyqtSignal

from .database import Database
from .podcasts import PodcastEngine


@dataclass
class DownloadJob:
    episode_id: int
    title: str
    podcast_title: str
    podcast_id: int
    status: str = "queued"       # queued, downloading, finished, failed, cancelled
    bytes_done: int = 0
    bytes_total: int = 0
    error: str = ""


class _EpisodeWorker(QThread):
    progress = pyqtSignal(int, int, int)       # episode_id, written_bytes, total_bytes
    completed = pyqtSignal(int, str)           # episode_id, local_path
    failed = pyqtSignal(int, str)              # episode_id, error_msg

    def __init__(self, engine: PodcastEngine, episode_id: int) -> None:
        super().__init__()
        self.engine = engine
        self.episode_id = episode_id
        self._cancel_requested = False

    def request_cancel(self) -> None:
        self._cancel_requested = True

    def run(self) -> None:
        try:
            def _cb(written: int, total: int) -> None:
                if self._cancel_requested:
                    raise InterruptedError("Download vom Nutzer abgebrochen.")
                self.progress.emit(self.episode_id, written, total)

            path = self.engine.download_episode(self.episode_id, progress_cb=_cb)
            self.completed.emit(self.episode_id, str(path))
        except Exception as exc:
            self.failed.emit(self.episode_id, str(exc))


class BackgroundDownloadManager(QObject):
    """Zentrale iTunes-Downloads-Warteschlange mit parallelen Hintergrund-Threads."""

    queue_changed = pyqtSignal()
    job_progress = pyqtSignal(int, int, int)     # episode_id, bytes_done, bytes_total
    job_finished = pyqtSignal(int, str, str)     # episode_id, title, local_path
    job_failed = pyqtSignal(int, str, str)       # episode_id, title, error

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
        if episode_id in self._jobs and self._jobs[episode_id].status == "queued":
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

    def cancel(self, episode_id: int) -> None:
        if episode_id in self._queue:
            self._queue.remove(episode_id)
            if episode_id in self._jobs:
                self._jobs[episode_id].status = "cancelled"
            self.queue_changed.emit()
            return
        worker = self._workers.get(episode_id)
        if worker:
            worker.request_cancel()

    def clear_finished(self) -> None:
        to_del = [
            eid for eid, j in self._jobs.items()
            if j.status in ("finished", "failed", "cancelled")
        ]
        for eid in to_del:
            self._jobs.pop(eid, None)
        self.queue_changed.emit()

    def list_jobs(self) -> list[DownloadJob]:
        return list(self._jobs.values())

    @property
    def active_count(self) -> int:
        return sum(1 for j in self._jobs.values() if j.status in ("downloading", "queued"))

    def overall_progress_percent(self) -> int:
        active = [j for j in self._jobs.values() if j.status in ("downloading", "queued")]
        if not active:
            return 100
        tot = sum(max(1, j.bytes_total) for j in active)
        done = sum(min(j.bytes_done, max(1, j.bytes_total)) for j in active)
        return int(min(100, round((done / tot) * 100)))

    def _pump(self) -> None:
        while len(self._workers) < self.max_concurrent and self._queue:
            eid = self._queue.popleft()
            job = self._jobs.get(eid)
            if not job or job.status == "cancelled":
                continue
            job.status = "downloading"
            worker = _EpisodeWorker(self.engine, eid)
            worker.progress.connect(self._on_worker_progress)
            worker.completed.connect(self._on_worker_completed)
            worker.failed.connect(self._on_worker_failed)
            self._workers[eid] = worker
            worker.start()
        self.queue_changed.emit()

    def _on_worker_progress(self, eid: int, written: int, total: int) -> None:
        job = self._jobs.get(eid)
        if job:
            job.bytes_done = written
            if total > 0:
                job.bytes_total = total
        self.job_progress.emit(eid, written, total)

    def _on_worker_completed(self, eid: int, local_path: str) -> None:
        self._workers.pop(eid, None)
        job = self._jobs.get(eid)
        title = job.title if job else f"Folge #{eid}"
        if job:
            job.status = "finished"
            if job.bytes_total > 0:
                job.bytes_done = job.bytes_total
            if job.podcast_id:
                self.engine.apply_retention_policy(job.podcast_id)
        self.job_finished.emit(eid, title, local_path)
        self._pump()

    def _on_worker_failed(self, eid: int, err: str) -> None:
        self._workers.pop(eid, None)
        job = self._jobs.get(eid)
        title = job.title if job else f"Folge #{eid}"
        if job:
            job.status = "cancelled" if "abgebrochen" in err.lower() else "failed"
            job.error = err
        self.job_failed.emit(eid, title, err)
        self._pump()
