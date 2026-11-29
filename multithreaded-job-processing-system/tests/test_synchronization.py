"""Pytest unit tests for Modules 4 & 5: Mutex and Semaphore Synchronization."""

from __future__ import annotations

import threading
import time
import pytest

from core.job import Job
from core.job_queue import SharedJobQueue
from core.synchronization import (
    ActivityLogger,
    MutexManager,
    SemaphoreManager,
    SharedMetrics,
    demonstrate_mutex_protection,
)
from core.worker_manager import WorkerManager


def test_mutex_prevents_race_conditions() -> None:
    """Test 9: Mutex synchronization protects shared counters with zero lost updates."""
    result = demonstrate_mutex_protection(num_threads=8, increments_per_thread=400)
    assert result["expected"] == 3200
    assert result["actual"] == 3200
    assert result["race_free"] is True


def test_mutex_releases_even_on_exception() -> None:
    """MutexManager context manager releases the lock even if an exception occurs inside critical section."""
    mutex = MutexManager(logger=ActivityLogger(write_to_file=False), name="ExceptionTestMutex")
    with pytest.raises(RuntimeError):
        with mutex.locked(actor="Worker-1", purpose="trigger error"):
            raise RuntimeError("boom")

    stats = mutex.get_stats()
    assert stats["acquisitions"] == 1
    assert stats["releases"] == 1
    assert stats["current_holder"] is None


def test_semaphore_enforces_resource_slot_limit() -> None:
    """Test 10: Active concurrent workers inside semaphore-protected region never exceed max_slots."""
    max_slots = 2
    num_workers = 6
    logger = ActivityLogger(write_to_file=False)
    semaphore = SemaphoreManager(max_slots=max_slots, logger=logger)

    active_lock = threading.Lock()
    active_inside = 0
    observed_peak = 0

    def _access_resource(worker_idx: int) -> None:
        nonlocal active_inside, observed_peak
        worker_id = f"Worker-{worker_idx}"
        with semaphore.resource_slot(worker_id=worker_id, job_id=f"J{worker_idx}"):
            with active_lock:
                active_inside += 1
                if active_inside > observed_peak:
                    observed_peak = active_inside
            time.sleep(0.05)
            with active_lock:
                active_inside -= 1

    threads = [
        threading.Thread(target=_access_resource, args=(i + 1,), daemon=True)
        for i in range(num_workers)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5.0)

    snap = semaphore.get_snapshot()
    assert observed_peak <= max_slots
    assert int(snap["peak_active"]) <= max_slots
    assert int(snap["available_slots"]) == max_slots
    assert int(snap["total_acquisitions"]) == num_workers


def test_semaphore_integrated_with_workers_and_logging() -> None:
    """Integrated run records mutex & semaphore events and respects slot limits."""
    logger = ActivityLogger(write_to_file=False)
    job_queue = SharedJobQueue(logger=logger)
    mutex = MutexManager(logger=logger)
    semaphore = SemaphoreManager(max_slots=2, logger=logger)
    metrics = SharedMetrics(mutex=mutex)

    job_queue.add_jobs([Job(f"J{i}", f"Sync Job {i}", 0.04) for i in range(1, 7)])

    manager = WorkerManager(
        num_workers=4,
        job_queue=job_queue,
        mutex=mutex,
        semaphore=semaphore,
        shared_metrics=metrics,
        logger=logger,
    )
    manager.start_all()
    manager.join_all(timeout=5.0)

    sem_snap = semaphore.get_snapshot()
    assert int(sem_snap["peak_active"]) <= 2
    assert int(sem_snap["available_slots"]) == 2
    assert int(sem_snap["total_acquisitions"]) == 6

    event_types = {ev.event_type for ev in logger.get_events()}
    for required_event in (
        "JOB_ADDED",
        "WORKER_STARTED",
        "JOB_RETRIEVED",
        "SEMAPHORE_ACQUIRED",
        "JOB_STARTED",
        "MUTEX_ACQUIRED",
        "JOB_COMPLETED",
        "SEMAPHORE_RELEASED",
        "WORKER_TERMINATED",
    ):
        assert required_event in event_types
