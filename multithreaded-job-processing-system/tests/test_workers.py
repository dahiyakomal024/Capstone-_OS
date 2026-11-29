"""Pytest unit tests for Module 3: Worker Threads and WorkerManager."""

from __future__ import annotations

import pytest

from core.job import Job, JobStatus
from core.job_queue import SharedJobQueue
from core.synchronization import ActivityLogger, MutexManager, SemaphoreManager, SharedMetrics
from core.worker import WorkerStatus
from core.worker_manager import WorkerManager


def test_multiple_worker_creation() -> None:
    """Test 5: WorkerManager creates the exact number of configured workers with unique IDs."""
    logger = ActivityLogger(write_to_file=False)
    job_queue = SharedJobQueue(logger=logger)
    mutex = MutexManager(logger=logger)
    semaphore = SemaphoreManager(max_slots=3, logger=logger)
    metrics = SharedMetrics(mutex=mutex)

    manager = WorkerManager(
        num_workers=5,
        job_queue=job_queue,
        mutex=mutex,
        semaphore=semaphore,
        shared_metrics=metrics,
        logger=logger,
    )
    assert len(manager.workers) == 5
    worker_ids = [w.worker_id for w in manager.workers]
    assert worker_ids == ["Worker-1", "Worker-2", "Worker-3", "Worker-4", "Worker-5"]

    with pytest.raises(ValueError):
        WorkerManager(0, job_queue, mutex, semaphore, metrics, logger)


def test_concurrent_processing_no_duplicates_and_safe_termination() -> None:
    """Tests 6, 7, 8: Concurrent processing has zero duplicates, zero lost jobs, and clean termination."""
    logger = ActivityLogger(write_to_file=False)
    job_queue = SharedJobQueue(logger=logger)
    mutex = MutexManager(logger=logger)
    semaphore = SemaphoreManager(max_slots=4, logger=logger)
    metrics = SharedMetrics(mutex=mutex)

    jobs = [Job(f"J{i}", f"Concurrent Job {i}", 0.04) for i in range(1, 17)]
    job_queue.add_jobs(jobs)

    manager = WorkerManager(
        num_workers=4,
        job_queue=job_queue,
        mutex=mutex,
        semaphore=semaphore,
        shared_metrics=metrics,
        logger=logger,
    )
    manager.start_all()
    manager.join_all(timeout=10.0)

    # All threads must have terminated safely
    assert manager.active_worker_count() == 0
    for snap in manager.get_worker_snapshots():
        assert snap["status"] == WorkerStatus.TERMINATED.value
        assert snap["is_alive"] is False

    # Every job processed exactly once — no duplicates, no lost jobs
    counts = job_queue.get_counts()
    assert counts["total"] == 16
    assert counts["completed"] == 16
    assert counts["failed"] == 0
    assert counts["pending"] == 0

    metrics_snap = metrics.get_snapshot()
    completion_order = list(metrics_snap["completion_order"])  # type: ignore[arg-type]
    assert len(completion_order) == 16
    assert len(set(completion_order)) == 16
    assert sum(manager.get_worker_job_counts().values()) == 16

    # All jobs have valid timestamps and actual durations
    for job in job_queue.get_all_jobs():
        assert job.status == JobStatus.COMPLETED
        assert job.start_timestamp is not None
        assert job.completion_timestamp is not None
        assert job.actual_duration is not None and job.actual_duration >= 0.03


def test_worker_handles_job_failure_without_crashing() -> None:
    """A failing job is recorded as FAILED while remaining jobs still complete cleanly."""
    logger = ActivityLogger(write_to_file=False)
    job_queue = SharedJobQueue(logger=logger)
    mutex = MutexManager(logger=logger)
    semaphore = SemaphoreManager(max_slots=2, logger=logger)
    metrics = SharedMetrics(mutex=mutex)

    jobs = [
        Job("J1", "Normal Job 1", 0.03),
        Job("J2", "Failing Job", 0.03, fail_on_execution=True),
        Job("J3", "Normal Job 2", 0.03),
    ]
    job_queue.add_jobs(jobs)

    manager = WorkerManager(
        num_workers=2,
        job_queue=job_queue,
        mutex=mutex,
        semaphore=semaphore,
        shared_metrics=metrics,
        logger=logger,
    )
    manager.start_all()
    manager.join_all(timeout=5.0)

    counts = job_queue.get_counts()
    assert counts["completed"] == 2
    assert counts["failed"] == 1
    assert manager.active_worker_count() == 0
