"""Module 3: Worker Thread implementation."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
import threading
import time

from config import QUEUE_POLL_TIMEOUT
from core.job import Job
from core.job_queue import SharedJobQueue
from core.synchronization import ActivityLogger, MutexManager, SemaphoreManager, SharedMetrics


class WorkerStatus(str, Enum):
    """Lifecycle states of an individual worker thread."""

    IDLE = "Idle"
    WAITING_SEMAPHORE = "Waiting for Semaphore"
    RUNNING = "Running"
    COMPLETED = "Completed"
    TERMINATED = "Terminated"


class Worker:
    """Worker thread that continuously consumes and executes jobs from a SharedJobQueue."""

    def __init__(
        self,
        worker_id: str,
        job_queue: SharedJobQueue,
        mutex: MutexManager,
        semaphore: SemaphoreManager,
        shared_metrics: SharedMetrics,
        logger: ActivityLogger | None = None,
        stop_event: threading.Event | None = None,
    ) -> None:
        self.worker_id: str = worker_id
        self._job_queue = job_queue
        self._mutex = mutex
        self._semaphore = semaphore
        self._shared_metrics = shared_metrics
        self._logger = logger
        self._stop_event = stop_event or threading.Event()

        self._state_lock = threading.Lock()
        self._status: WorkerStatus = WorkerStatus.IDLE
        self._current_job_id: str | None = None
        self._current_job_name: str | None = None
        self._jobs_processed: int = 0
        self._jobs_failed: int = 0
        self._total_work_time: float = 0.0
        self._processed_job_ids: list[str] = []
        self._last_activity: str = "Initialized"
        self._started_at: str | None = None
        self._terminated_at: str | None = None

        self._thread: threading.Thread = threading.Thread(
            target=self._run_loop,
            name=self.worker_id,
            daemon=True,
        )
        self._has_started: bool = False

    def start(self) -> None:
        """Start the underlying worker thread once."""
        with self._state_lock:
            if self._has_started:
                return
            self._has_started = True
            self._started_at = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        self._thread.start()

    def join(self, timeout: float | None = None) -> None:
        """Wait for the worker thread to finish execution."""
        if self._has_started:
            self._thread.join(timeout=timeout)

    def is_alive(self) -> bool:
        return self._thread.is_alive()

    def _set_state(
        self,
        status: WorkerStatus,
        current_job_id: str | None = None,
        current_job_name: str | None = None,
        last_activity: str | None = None,
    ) -> None:
        with self._state_lock:
            self._status = status
            self._current_job_id = current_job_id
            self._current_job_name = current_job_name
            if last_activity is not None:
                self._last_activity = last_activity

    def _run_loop(self) -> None:
        """Main worker execution loop: fetch job -> acquire semaphore -> execute -> update mutex metrics."""
        if self._logger is not None:
            self._logger.log(
                event_type="WORKER_STARTED",
                actor=self.worker_id,
                message=f"{self.worker_id} started and listening on shared queue.",
            )

        self._set_state(WorkerStatus.IDLE, last_activity="Polling shared job queue")

        try:
            while not self._stop_event.is_set():
                job = self._job_queue.get_job(worker_id=self.worker_id, timeout=QUEUE_POLL_TIMEOUT)
                if job is None:
                    # Queue is drained; exit loop safely once no pending work remains
                    if self._job_queue.is_empty():
                        break
                    continue

                self._process_job(job)
        finally:
            with self._state_lock:
                self._status = WorkerStatus.TERMINATED
                self._current_job_id = None
                self._current_job_name = None
                self._terminated_at = datetime.now().strftime("%H:%M:%S.%f")[:-3]
                self._last_activity = (
                    f"Terminated cleanly after {self._jobs_processed} job(s)"
                )

            if self._logger is not None:
                self._logger.log(
                    event_type="WORKER_TERMINATED",
                    actor=self.worker_id,
                    message=f"{self.worker_id} terminated safely (processed={self._jobs_processed}).",
                )

    def _process_job(self, job: Job) -> None:
        """Execute a single job using semaphore-bounded resource access and mutex-protected tracking."""
        self._set_state(
            WorkerStatus.WAITING_SEMAPHORE,
            current_job_id=job.job_id,
            current_job_name=job.job_name,
            last_activity=f"Waiting for semaphore slot for {job.job_id}",
        )

        # Acquire bounded shared resource slot via threading.Semaphore
        with self._semaphore.resource_slot(worker_id=self.worker_id, job_id=job.job_id):
            start_perf = time.perf_counter()
            start_str = datetime.now().strftime("%H:%M:%S.%f")[:-3]

            self._job_queue.mark_running(
                job=job,
                worker_id=self.worker_id,
                start_ts=start_perf,
                start_str=start_str,
            )
            self._set_state(
                WorkerStatus.RUNNING,
                current_job_id=job.job_id,
                current_job_name=job.job_name,
                last_activity=f"Processing {job.job_id} ({job.job_name})",
            )

            if self._logger is not None:
                self._logger.log(
                    event_type="JOB_STARTED",
                    actor=self.worker_id,
                    job_id=job.job_id,
                    message=f"{self.worker_id} started job '{job.job_name}' (target={job.duration}s).",
                )

            try:
                if job.fail_on_execution:
                    raise RuntimeError(f"Simulated runtime failure while executing {job.job_id}.")

                # Simulated I/O-bound processing (releases Python GIL during sleep)
                time.sleep(job.duration)

                end_perf = time.perf_counter()
                actual_duration = end_perf - start_perf
                end_str = datetime.now().strftime("%H:%M:%S.%f")[:-3]

                self._job_queue.mark_completed(
                    job=job,
                    completion_ts=end_perf,
                    completion_str=end_str,
                    actual_duration=actual_duration,
                )
                self._shared_metrics.record_completion(
                    worker_id=self.worker_id,
                    job_id=job.job_id,
                    actual_duration=actual_duration,
                    success=True,
                )

                with self._state_lock:
                    self._jobs_processed += 1
                    self._total_work_time += actual_duration
                    self._processed_job_ids.append(job.job_id)
                    self._status = WorkerStatus.IDLE
                    self._current_job_id = None
                    self._current_job_name = None
                    self._last_activity = f"Completed {job.job_id} in {actual_duration:.3f}s"

                if self._logger is not None:
                    self._logger.log(
                        event_type="JOB_COMPLETED",
                        actor=self.worker_id,
                        job_id=job.job_id,
                        message=(
                            f"{self.worker_id} completed job '{job.job_name}' "
                            f"in {actual_duration:.3f}s."
                        ),
                    )
            except Exception as exc:  # noqa: BLE001 - intentional worker boundary protection
                end_perf = time.perf_counter()
                actual_duration = end_perf - start_perf
                end_str = datetime.now().strftime("%H:%M:%S.%f")[:-3]

                self._job_queue.mark_failed(
                    job=job,
                    completion_ts=end_perf,
                    completion_str=end_str,
                    actual_duration=actual_duration,
                    error_message=str(exc),
                )
                self._shared_metrics.record_completion(
                    worker_id=self.worker_id,
                    job_id=job.job_id,
                    actual_duration=actual_duration,
                    success=False,
                )

                with self._state_lock:
                    self._jobs_processed += 1
                    self._jobs_failed += 1
                    self._total_work_time += actual_duration
                    self._processed_job_ids.append(job.job_id)
                    self._status = WorkerStatus.IDLE
                    self._current_job_id = None
                    self._current_job_name = None
                    self._last_activity = f"Failed {job.job_id}: {exc}"

                if self._logger is not None:
                    self._logger.log(
                        event_type="JOB_FAILED",
                        actor=self.worker_id,
                        job_id=job.job_id,
                        message=f"{self.worker_id} encountered error on job '{job.job_name}': {exc}",
                    )

    def get_snapshot(self) -> dict[str, object]:
        """Return a thread-safe snapshot of worker state for UI cards and reporting."""
        with self._state_lock:
            return {
                "worker_id": self.worker_id,
                "status": self._status.value,
                "current_job_id": self._current_job_id or "None",
                "current_job_name": self._current_job_name or "Idle",
                "jobs_processed": self._jobs_processed,
                "jobs_failed": self._jobs_failed,
                "total_work_time": round(self._total_work_time, 4),
                "processed_job_ids": list(self._processed_job_ids),
                "last_activity": self._last_activity,
                "started_at": self._started_at or "-",
                "terminated_at": self._terminated_at or "-",
                "is_alive": self._thread.is_alive(),
            }
