"""Pytest unit tests for Module 2: Shared Job Queue."""

from __future__ import annotations

import pytest

from core.job import Job, JobStatus, JobValidationError
from core.job_queue import SharedJobQueue
from core.synchronization import ActivityLogger


def test_add_and_retrieve_jobs_fifo() -> None:
    """Test 2: Adding jobs to the shared queue preserves FIFO ordering and pending counts."""
    logger = ActivityLogger(write_to_file=False)
    job_queue = SharedJobQueue(logger=logger)

    jobs = [
        Job("J1", "Task 1", 0.05),
        Job("J2", "Task 2", 0.05),
        Job("J3", "Task 3", 0.05),
    ]
    added = job_queue.add_jobs(jobs)
    assert added == 3
    assert job_queue.get_counts()["total"] == 3
    assert job_queue.get_counts()["pending"] == 3

    first = job_queue.get_job("Worker-1", timeout=0.05)
    second = job_queue.get_job("Worker-2", timeout=0.05)
    third = job_queue.get_job("Worker-1", timeout=0.05)

    assert first is not None and first.job_id == "J1"
    assert second is not None and second.job_id == "J2"
    assert third is not None and third.job_id == "J3"


def test_empty_queue_handling() -> None:
    """Test 3: Polling an empty queue returns None safely without raising queue.Empty."""
    job_queue = SharedJobQueue(logger=ActivityLogger(write_to_file=False))
    assert job_queue.is_empty() is True
    assert job_queue.get_job("Worker-1", timeout=0.02) is None
    assert job_queue.get_counts() == {
        "total": 0,
        "pending": 0,
        "running": 0,
        "completed": 0,
        "failed": 0,
    }


def test_duplicate_job_id_prevented_in_queue() -> None:
    """SharedJobQueue prevents inserting duplicate Job IDs."""
    job_queue = SharedJobQueue(logger=ActivityLogger(write_to_file=False))
    job_queue.add_job(Job("J1", "First", 0.05))

    with pytest.raises(JobValidationError, match="Duplicate Job ID"):
        job_queue.add_job(Job("J1", "Duplicate", 0.05))


def test_completion_and_failure_tracking() -> None:
    """Queue accurately tracks running, completed, and failed statuses."""
    job_queue = SharedJobQueue(logger=ActivityLogger(write_to_file=False))
    j1 = Job("J1", "Success Task", 0.02)
    j2 = Job("J2", "Failure Task", 0.02)
    job_queue.add_jobs([j1, j2])

    fetched1 = job_queue.get_job("Worker-1", timeout=0.05)
    assert fetched1 is not None
    job_queue.mark_running(fetched1, "Worker-1", 1.0, "10:00:00.000")
    assert job_queue.get_counts()["running"] == 1

    job_queue.mark_completed(fetched1, 1.02, "10:00:00.020", 0.02)
    assert fetched1.status == JobStatus.COMPLETED

    fetched2 = job_queue.get_job("Worker-2", timeout=0.05)
    assert fetched2 is not None
    job_queue.mark_running(fetched2, "Worker-2", 1.02, "10:00:00.020")
    job_queue.mark_failed(fetched2, 1.04, "10:00:00.040", 0.02, "Simulated failure")
    assert fetched2.status == JobStatus.FAILED

    counts = job_queue.get_counts()
    assert counts["completed"] == 1
    assert counts["failed"] == 1
    assert counts["pending"] == 0
    assert counts["running"] == 0


def test_clear_queue_resets_state() -> None:
    """Clearing the queue empties pending jobs and allows re-inserting Job IDs."""
    job_queue = SharedJobQueue(logger=ActivityLogger(write_to_file=False))
    job_queue.add_job(Job("J1", "Task 1", 0.05))
    job_queue.clear()
    assert job_queue.is_empty() is True
    assert job_queue.get_counts()["total"] == 0
    job_queue.add_job(Job("J1", "Task 1 Reloaded", 0.05))
    assert job_queue.get_counts()["total"] == 1
