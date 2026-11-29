"""Pytest unit tests for Modules 6, 7 & 8: Single-Thread, Multi-Thread, and Performance Analysis."""

from __future__ import annotations

import pytest

from core.job import Job
from core.synchronization import ActivityLogger
from execution.multi_thread import MultiThreadExecutor
from execution.performance import PerformanceAnalyzer
from execution.single_thread import SingleThreadExecutor


def test_single_threaded_execution() -> None:
    """Test 11: Single-threaded execution processes all jobs sequentially in strict FIFO order."""
    logger = ActivityLogger(write_to_file=False)
    jobs = [Job(f"J{i}", f"Seq Task {i}", 0.05) for i in range(1, 5)]

    executor = SingleThreadExecutor(semaphore_slots=1, logger=logger)
    result = executor.execute(jobs)

    assert result.num_workers == 1
    assert result.completed_count == 4
    assert result.failed_count == 0
    assert result.completion_order == ["J1", "J2", "J3", "J4"]
    assert result.worker_job_counts == {"Worker-1": 4}
    assert result.total_execution_time >= 0.18


def test_multithreaded_execution() -> None:
    """Test 12: Multithreaded execution processes all jobs concurrently across configured workers."""
    logger = ActivityLogger(write_to_file=False)
    jobs = [Job(f"J{i}", f"Par Task {i}", 0.08) for i in range(1, 9)]

    executor = MultiThreadExecutor(num_workers=4, semaphore_slots=4, logger=logger)
    result = executor.execute(jobs)

    assert result.num_workers == 4
    assert result.completed_count == 8
    assert result.failed_count == 0
    assert len(set(result.completion_order)) == 8
    assert sum(result.worker_job_counts.values()) == 8
    # 8 jobs * 0.08s = 0.64s sequential; 4 workers should complete well under 0.45s
    assert result.total_execution_time < 0.45


def test_performance_metric_calculations() -> None:
    """Test 13: Speedup, Time Saved, and Improvement % match exact mathematical formulas."""
    metrics = PerformanceAnalyzer.calculate_metrics(single_time=20.0, multi_time=5.0)
    assert metrics["speedup"] == pytest.approx(4.0, rel=1e-4)
    assert metrics["time_saved"] == pytest.approx(15.0, rel=1e-4)
    assert metrics["improvement_percent"] == pytest.approx(75.0, rel=1e-4)

    with pytest.raises(ValueError):
        PerformanceAnalyzer.calculate_metrics(single_time=0.0, multi_time=2.0)
    with pytest.raises(ValueError):
        PerformanceAnalyzer.calculate_metrics(single_time=10.0, multi_time=-1.0)


def test_end_to_end_benchmark_identical_dataset() -> None:
    """Running identical I/O-bound jobs in both modes measures genuine speedup > 1.5x."""
    logger = ActivityLogger(write_to_file=False)
    jobs = [Job(f"J{i}", f"IO Job {i}", 0.08) for i in range(1, 9)]

    comparison = PerformanceAnalyzer.run_benchmark(
        jobs=jobs,
        num_workers=4,
        semaphore_slots=4,
        logger=logger,
    )

    assert comparison.identical_dataset is True
    assert comparison.single_result.completed_count == 8
    assert comparison.multi_result.completed_count == 8
    assert comparison.multi_time < comparison.single_time
    assert comparison.time_saved > 0
    assert comparison.speedup > 1.5
    assert comparison.improvement_percent > 30.0
    assert len(comparison.observations) >= 3
