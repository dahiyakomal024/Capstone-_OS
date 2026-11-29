"""Module 7: Multithreaded Concurrent Execution Engine."""

from __future__ import annotations

from datetime import datetime
import time
from typing import Iterable

from config import DEFAULT_SEMAPHORE_SLOTS, DEFAULT_WORKER_COUNT, MODE_MULTITHREADED
from core.job import Job
from core.job_queue import SharedJobQueue
from core.synchronization import ActivityLogger, MutexManager, SemaphoreManager, SharedMetrics
from core.worker_manager import WorkerManager
from execution.single_thread import ExecutionResult, compute_dataset_signature


class MultiThreadExecutor:
    """Executes all queued jobs concurrently across N worker threads with mutex & semaphore synchronization."""

    def __init__(
        self,
        num_workers: int = DEFAULT_WORKER_COUNT,
        semaphore_slots: int = DEFAULT_SEMAPHORE_SLOTS,
        logger: ActivityLogger | None = None,
    ) -> None:
        self.num_workers = num_workers
        self.semaphore_slots = semaphore_slots
        self.logger = logger or ActivityLogger(write_to_file=True)

        # Exposed live references so UI dashboards can observe active runs without blocking
        self.active_queue: SharedJobQueue | None = None
        self.active_worker_manager: WorkerManager | None = None
        self.active_semaphore: SemaphoreManager | None = None
        self.active_mutex: MutexManager | None = None

    def execute(self, jobs: Iterable[Job]) -> ExecutionResult:
        """Run a fresh clone of the input jobs concurrently using configured worker threads."""
        fresh_jobs = [job.clone_fresh() for job in jobs]
        dataset_sig = compute_dataset_signature(fresh_jobs)

        job_queue = SharedJobQueue(logger=self.logger)
        mutex = MutexManager(logger=self.logger, name="CompletionMutex")
        semaphore = SemaphoreManager(max_slots=self.semaphore_slots, logger=self.logger)
        shared_metrics = SharedMetrics(mutex=mutex)
        worker_manager = WorkerManager(
            num_workers=self.num_workers,
            job_queue=job_queue,
            mutex=mutex,
            semaphore=semaphore,
            shared_metrics=shared_metrics,
            logger=self.logger,
        )

        self.active_queue = job_queue
        self.active_worker_manager = worker_manager
        self.active_semaphore = semaphore
        self.active_mutex = mutex

        self.logger.log(
            event_type="EXECUTION_STARTED",
            actor="System",
            message=(
                f"Starting {MODE_MULTITHREADED} execution for {len(fresh_jobs)} job(s) "
                f"with {self.num_workers} worker(s) and {self.semaphore_slots} semaphore slot(s)."
            ),
        )

        job_queue.add_jobs(fresh_jobs, actor="MultiThreadExecutor")

        started_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        start_perf = time.perf_counter()

        if fresh_jobs:
            worker_manager.start_all()
            worker_manager.join_all()

        total_execution_time = time.perf_counter() - start_perf
        finished_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        metrics_snap = shared_metrics.get_snapshot(actor="MultiThreadExecutor")
        completed_jobs = job_queue.get_completed_jobs()
        failed_jobs = job_queue.get_failed_jobs()
        all_jobs = job_queue.get_all_jobs()

        individual_durations = {
            job.job_id: round(job.actual_duration or 0.0, 4) for job in all_jobs
        }

        self.logger.log(
            event_type="EXECUTION_FINISHED",
            actor="System",
            message=(
                f"Finished {MODE_MULTITHREADED} execution in {total_execution_time:.4f}s "
                f"(workers={self.num_workers}, semaphore_slots={self.semaphore_slots}, "
                f"completed={len(completed_jobs)}, failed={len(failed_jobs)})."
            ),
        )

        return ExecutionResult(
            mode=MODE_MULTITHREADED,
            num_workers=self.num_workers,
            semaphore_slots=self.semaphore_slots,
            total_jobs=len(fresh_jobs),
            completed_jobs=completed_jobs,
            failed_jobs=failed_jobs,
            total_execution_time=round(total_execution_time, 4),
            completion_order=list(metrics_snap["completion_order"]),  # type: ignore[arg-type]
            worker_job_counts=worker_manager.get_worker_job_counts(),
            individual_job_durations=individual_durations,
            mutex_stats=mutex.get_stats(),
            semaphore_snapshot=semaphore.get_snapshot(),
            worker_snapshots=worker_manager.get_worker_snapshots(),
            dataset_signature=dataset_sig,
            started_at=started_at,
            finished_at=finished_at,
            all_jobs=all_jobs,
        )
