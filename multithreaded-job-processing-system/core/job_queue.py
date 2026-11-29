"""Module 2: Shared Job Queue built on Python's thread-safe queue.Queue."""

from __future__ import annotations

import queue
import threading
from typing import Iterable

from config import QUEUE_POLL_TIMEOUT
from core.job import Job, JobStatus, JobValidationError
from core.synchronization import ActivityLogger


class SharedJobQueue:
    """Single thread-safe shared job queue accessible by all worker threads.

    Guarantees:
    - Safe FIFO retrieval using Python's queue.Queue.
    - Prevention of duplicate Job IDs and duplicate job execution.
    - Accurate thread-safe tracking of pending, running, completed, and failed jobs.
    """

    def __init__(self, logger: ActivityLogger | None = None) -> None:
        self._queue: queue.Queue[Job] = queue.Queue()
        self._state_lock = threading.Lock()
        self._logger = logger

        self._jobs_by_id: dict[str, Job] = {}
        self._insertion_order: list[str] = []
        self._dispatched_ids: set[str] = set()
        self._completed_ids: list[str] = []
        self._failed_ids: list[str] = []

    def add_job(self, job: Job, actor: str = "QueueManager") -> None:
        """Enqueue a single job while preventing duplicate Job IDs."""
        if not isinstance(job, Job):
            raise JobValidationError("Expected a valid Job instance.")

        with self._state_lock:
            if job.job_id in self._jobs_by_id:
                raise JobValidationError(f"Duplicate Job ID '{job.job_id}' cannot be added to the queue.")
            job.status = JobStatus.PENDING
            self._jobs_by_id[job.job_id] = job
            self._insertion_order.append(job.job_id)
            self._queue.put(job)

        if self._logger is not None:
            self._logger.log(
                event_type="JOB_ADDED",
                actor=actor,
                job_id=job.job_id,
                message=f"Added job '{job.job_name}' (duration={job.duration}s) to shared queue.",
            )

    def add_jobs(self, jobs: Iterable[Job], actor: str = "QueueManager") -> int:
        """Validate and enqueue multiple jobs atomically (no partial add on duplicate ID)."""
        job_list = list(jobs)
        if not job_list:
            return 0

        with self._state_lock:
            batch_ids: set[str] = set()
            for job in job_list:
                if not isinstance(job, Job):
                    raise JobValidationError("All items must be valid Job instances.")
                if job.job_id in self._jobs_by_id or job.job_id in batch_ids:
                    raise JobValidationError(
                        f"Duplicate Job ID '{job.job_id}' cannot be added to the queue."
                    )
                batch_ids.add(job.job_id)

            for job in job_list:
                job.status = JobStatus.PENDING
                self._jobs_by_id[job.job_id] = job
                self._insertion_order.append(job.job_id)
                self._queue.put(job)

        if self._logger is not None:
            for job in job_list:
                self._logger.log(
                    event_type="JOB_ADDED",
                    actor=actor,
                    job_id=job.job_id,
                    message=f"Added job '{job.job_name}' (duration={job.duration}s) to shared queue.",
                )

        return len(job_list)

    def get_job(self, worker_id: str, timeout: float = QUEUE_POLL_TIMEOUT) -> Job | None:
        """Retrieve the next pending job safely. Returns None if the queue is empty."""
        try:
            job = self._queue.get(block=True, timeout=timeout)
        except queue.Empty:
            return None

        with self._state_lock:
            # Defensive guard ensuring a job can never be dispatched twice
            if job.job_id in self._dispatched_ids:
                self._queue.task_done()
                return None
            self._dispatched_ids.add(job.job_id)
            job.assigned_worker = worker_id

        if self._logger is not None:
            self._logger.log(
                event_type="JOB_RETRIEVED",
                actor=worker_id,
                job_id=job.job_id,
                message=f"{worker_id} retrieved job '{job.job_name}' from shared queue.",
            )
        return job

    def mark_running(self, job: Job, worker_id: str, start_ts: float, start_str: str) -> None:
        """Transition a retrieved job into RUNNING state."""
        with self._state_lock:
            job.status = JobStatus.RUNNING
            job.assigned_worker = worker_id
            job.start_timestamp = start_ts
            job.start_time_str = start_str

    def mark_completed(
        self,
        job: Job,
        completion_ts: float,
        completion_str: str,
        actual_duration: float,
    ) -> None:
        """Mark a job COMPLETED and notify queue.Queue.task_done()."""
        with self._state_lock:
            job.status = JobStatus.COMPLETED
            job.completion_timestamp = completion_ts
            job.completion_time_str = completion_str
            job.actual_duration = actual_duration
            if job.job_id not in self._completed_ids:
                self._completed_ids.append(job.job_id)
        self._queue.task_done()

    def mark_failed(
        self,
        job: Job,
        completion_ts: float,
        completion_str: str,
        actual_duration: float,
        error_message: str,
    ) -> None:
        """Mark a job FAILED and notify queue.Queue.task_done()."""
        with self._state_lock:
            job.status = JobStatus.FAILED
            job.completion_timestamp = completion_ts
            job.completion_time_str = completion_str
            job.actual_duration = actual_duration
            job.error_message = error_message
            if job.job_id not in self._failed_ids:
                self._failed_ids.append(job.job_id)
        self._queue.task_done()

    def is_empty(self) -> bool:
        """Return True when no pending jobs remain in the underlying queue."""
        return self._queue.empty()

    def pending_count(self) -> int:
        with self._state_lock:
            return sum(1 for j in self._jobs_by_id.values() if j.status == JobStatus.PENDING)

    def get_counts(self) -> dict[str, int]:
        """Return thread-safe status counts across all tracked jobs."""
        with self._state_lock:
            total = len(self._jobs_by_id)
            pending = 0
            running = 0
            completed = 0
            failed = 0
            for job in self._jobs_by_id.values():
                if job.status == JobStatus.PENDING:
                    pending += 1
                elif job.status == JobStatus.RUNNING:
                    running += 1
                elif job.status == JobStatus.COMPLETED:
                    completed += 1
                elif job.status == JobStatus.FAILED:
                    failed += 1
            return {
                "total": total,
                "pending": pending,
                "running": running,
                "completed": completed,
                "failed": failed,
            }

    def get_all_jobs(self) -> list[Job]:
        """Return all tracked jobs in original insertion order."""
        with self._state_lock:
            return [self._jobs_by_id[jid] for jid in self._insertion_order]

    def get_completed_jobs(self) -> list[Job]:
        with self._state_lock:
            return [self._jobs_by_id[jid] for jid in self._completed_ids if jid in self._jobs_by_id]

    def get_failed_jobs(self) -> list[Job]:
        with self._state_lock:
            return [self._jobs_by_id[jid] for jid in self._failed_ids if jid in self._jobs_by_id]

    def get_existing_ids(self) -> set[str]:
        with self._state_lock:
            return set(self._jobs_by_id.keys())

    def clear(self, actor: str = "QueueManager") -> None:
        """Remove all jobs and reset queue tracking state."""
        with self._state_lock:
            while True:
                try:
                    self._queue.get_nowait()
                    self._queue.task_done()
                except queue.Empty:
                    break
            self._jobs_by_id.clear()
            self._insertion_order.clear()
            self._dispatched_ids.clear()
            self._completed_ids.clear()
            self._failed_ids.clear()

        if self._logger is not None:
            self._logger.log(
                event_type="QUEUE_CLEARED",
                actor=actor,
                message="Cleared all jobs from shared job queue.",
            )
