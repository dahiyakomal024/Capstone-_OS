"""Dynamic Worker Thread Manager for creating, coordinating, and terminating workers."""

from __future__ import annotations

import threading

from config import MAX_WORKER_COUNT, MIN_WORKER_COUNT
from core.job_queue import SharedJobQueue
from core.synchronization import ActivityLogger, MutexManager, SemaphoreManager, SharedMetrics
from core.worker import Worker


class WorkerManager:
    """Creates, launches, monitors, and safely joins a dynamic pool of Worker threads."""

    def __init__(
        self,
        num_workers: int,
        job_queue: SharedJobQueue,
        mutex: MutexManager,
        semaphore: SemaphoreManager,
        shared_metrics: SharedMetrics,
        logger: ActivityLogger | None = None,
    ) -> None:
        if not isinstance(num_workers, int) or isinstance(num_workers, bool):
            raise ValueError("Number of workers must be a positive integer.")
        if num_workers < MIN_WORKER_COUNT or num_workers > MAX_WORKER_COUNT:
            raise ValueError(
                f"Number of workers must be between {MIN_WORKER_COUNT} and {MAX_WORKER_COUNT}, got {num_workers}."
            )

        self.num_workers: int = num_workers
        self._job_queue = job_queue
        self._mutex = mutex
        self._semaphore = semaphore
        self._shared_metrics = shared_metrics
        self._logger = logger

        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._started: bool = False
        self._workers: list[Worker] = [
            Worker(
                worker_id=f"Worker-{idx}",
                job_queue=self._job_queue,
                mutex=self._mutex,
                semaphore=self._semaphore,
                shared_metrics=self._shared_metrics,
                logger=self._logger,
                stop_event=self._stop_event,
            )
            for idx in range(1, num_workers + 1)
        ]

    @property
    def workers(self) -> list[Worker]:
        return list(self._workers)

    def start_all(self) -> None:
        """Start all configured worker threads exactly once."""
        with self._lock:
            if self._started:
                return
            self._started = True
        for worker in self._workers:
            worker.start()

    def join_all(self, timeout: float | None = None) -> None:
        """Block until all worker threads terminate cleanly."""
        for worker in self._workers:
            worker.join(timeout=timeout)

    def stop_all(self) -> None:
        """Signal all workers to stop after finishing any active job."""
        self._stop_event.set()

    def active_worker_count(self) -> int:
        return sum(1 for worker in self._workers if worker.is_alive())

    def get_worker_snapshots(self) -> list[dict[str, object]]:
        """Return thread-safe status snapshots for every configured worker."""
        return [worker.get_snapshot() for worker in self._workers]

    def get_worker_job_counts(self) -> dict[str, int]:
        """Return mapping of worker_id -> jobs processed (including 0-job workers)."""
        counts: dict[str, int] = {}
        for snap in self.get_worker_snapshots():
            counts[str(snap["worker_id"])] = int(snap["jobs_processed"])
        return counts
