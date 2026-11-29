"""Module 8: Performance Analyzer and Non-Blocking Execution Controller."""

from __future__ import annotations

from dataclasses import dataclass
import threading
from typing import Iterable

from config import (
    DEFAULT_SEMAPHORE_SLOTS,
    DEFAULT_WORKER_COUNT,
    MODE_MULTITHREADED,
    MODE_SINGLE_THREADED,
)
from core.job import Job, JobValidationError
from core.synchronization import ActivityLogger
from execution.multi_thread import MultiThreadExecutor
from execution.single_thread import ExecutionResult, SingleThreadExecutor


GIL_EXPLANATION: str = (
    "Python (CPython) uses a Global Interpreter Lock (GIL) that allows only one thread "
    "to execute Python bytecode at a time inside a single process. For I/O-bound workloads "
    "(such as network requests, file transfers, database queries, or simulated I/O via time.sleep()), "
    "threads release the GIL while waiting, allowing multiple worker threads to make overlapping "
    "progress and achieve substantial wall-clock speedup. By contrast, pure CPU-bound workloads "
    "(heavy arithmetic loops in Python bytecode) contend for the GIL and generally do not achieve "
    "multi-core speedup with Python threading alone—those require multiprocessing or native C extensions."
)


@dataclass
class PerformanceComparison:
    """Measured comparative performance metrics between single-threaded and multithreaded runs."""

    single_result: ExecutionResult
    multi_result: ExecutionResult
    single_time: float
    multi_time: float
    time_saved: float
    speedup: float
    improvement_percent: float
    identical_dataset: bool
    observations: list[str]

    def summary_rows(self) -> list[dict[str, object]]:
        """Tabular summary suitable for Pandas DataFrames and reports."""
        return [
            {
                "Metric": "Execution Mode",
                "Single-Threaded": self.single_result.mode,
                "Multithreaded": self.multi_result.mode,
            },
            {
                "Metric": "Worker Threads",
                "Single-Threaded": self.single_result.num_workers,
                "Multithreaded": self.multi_result.num_workers,
            },
            {
                "Metric": "Semaphore Resource Slots",
                "Single-Threaded": self.single_result.semaphore_slots,
                "Multithreaded": self.multi_result.semaphore_slots,
            },
            {
                "Metric": "Jobs Completed",
                "Single-Threaded": self.single_result.completed_count,
                "Multithreaded": self.multi_result.completed_count,
            },
            {
                "Metric": "Jobs Failed",
                "Single-Threaded": self.single_result.failed_count,
                "Multithreaded": self.multi_result.failed_count,
            },
            {
                "Metric": "Total Execution Time (s)",
                "Single-Threaded": round(self.single_time, 4),
                "Multithreaded": round(self.multi_time, 4),
            },
            {
                "Metric": "Peak Concurrent Semaphore Holders",
                "Single-Threaded": self.single_result.semaphore_snapshot.get("peak_active", 0),
                "Multithreaded": self.multi_result.semaphore_snapshot.get("peak_active", 0),
            },
            {
                "Metric": "Mutex Lock Acquisitions",
                "Single-Threaded": self.single_result.mutex_stats.get("acquisitions", 0),
                "Multithreaded": self.multi_result.mutex_stats.get("acquisitions", 0),
            },
        ]


class PerformanceAnalyzer:
    """Calculates real measured speedup, time saved, and improvement percentage."""

    @staticmethod
    def calculate_metrics(single_time: float, multi_time: float) -> dict[str, float]:
        """Compute speedup, time saved, and improvement % from measured durations."""
        if single_time <= 0:
            raise ValueError("Single-threaded execution time must be greater than zero.")
        if multi_time <= 0:
            raise ValueError("Multithreaded execution time must be greater than zero.")

        speedup = single_time / multi_time
        time_saved = single_time - multi_time
        improvement_percent = (time_saved / single_time) * 100.0

        return {
            "speedup": round(speedup, 4),
            "time_saved": round(time_saved, 4),
            "improvement_percent": round(improvement_percent, 2),
        }

    @classmethod
    def compare_results(
        cls,
        single_result: ExecutionResult,
        multi_result: ExecutionResult,
    ) -> PerformanceComparison:
        """Build a PerformanceComparison strictly from two measured ExecutionResult runs."""
        metrics = cls.calculate_metrics(
            single_time=single_result.total_execution_time,
            multi_time=multi_result.total_execution_time,
        )
        identical = single_result.dataset_signature == multi_result.dataset_signature
        observations = cls._generate_observations(
            single_result=single_result,
            multi_result=multi_result,
            speedup=metrics["speedup"],
            time_saved=metrics["time_saved"],
            improvement_percent=metrics["improvement_percent"],
            identical_dataset=identical,
        )
        return PerformanceComparison(
            single_result=single_result,
            multi_result=multi_result,
            single_time=single_result.total_execution_time,
            multi_time=multi_result.total_execution_time,
            time_saved=metrics["time_saved"],
            speedup=metrics["speedup"],
            improvement_percent=metrics["improvement_percent"],
            identical_dataset=identical,
            observations=observations,
        )

    @classmethod
    def run_benchmark(
        cls,
        jobs: Iterable[Job],
        num_workers: int = DEFAULT_WORKER_COUNT,
        semaphore_slots: int = DEFAULT_SEMAPHORE_SLOTS,
        logger: ActivityLogger | None = None,
    ) -> PerformanceComparison:
        """Execute an identical dataset in both single-threaded and multithreaded modes and compare."""
        job_list = [job.clone_fresh() for job in jobs]
        if not job_list:
            raise JobValidationError("Cannot run performance benchmark on an empty job list.")

        shared_logger = logger or ActivityLogger(write_to_file=True)
        single_executor = SingleThreadExecutor(semaphore_slots=1, logger=shared_logger)
        single_result = single_executor.execute(job_list)

        multi_executor = MultiThreadExecutor(
            num_workers=num_workers,
            semaphore_slots=semaphore_slots,
            logger=shared_logger,
        )
        multi_result = multi_executor.execute(job_list)

        return cls.compare_results(single_result=single_result, multi_result=multi_result)

    @staticmethod
    def _generate_observations(
        single_result: ExecutionResult,
        multi_result: ExecutionResult,
        speedup: float,
        time_saved: float,
        improvement_percent: float,
        identical_dataset: bool,
    ) -> list[str]:
        """Generate factual, measurement-backed observations without fabricating numbers."""
        observations: list[str] = []

        if identical_dataset:
            observations.append(
                f"Both runs executed the exact same dataset of {single_result.total_jobs} job(s), "
                f"ensuring a fair apples-to-apples comparison."
            )
        else:
            observations.append(
                "Note: The latest Single-Threaded and Multithreaded runs used different job sets. "
                "Run both modes on the same dataset for a controlled benchmark."
            )

        effective_parallelism = min(multi_result.num_workers, multi_result.semaphore_slots)
        peak_active = int(multi_result.semaphore_snapshot.get("peak_active", 0))

        if time_saved > 0:
            observations.append(
                f"Multithreaded execution ({multi_result.num_workers} workers, "
                f"{multi_result.semaphore_slots} semaphore slot(s)) completed in "
                f"{multi_result.total_execution_time:.3f}s versus {single_result.total_execution_time:.3f}s "
                f"single-threaded — saving {time_saved:.3f}s ({improvement_percent:.1f}% faster, "
                f"{speedup:.2f}x speedup)."
            )
        else:
            observations.append(
                f"Multithreaded execution took {multi_result.total_execution_time:.3f}s compared to "
                f"{single_result.total_execution_time:.3f}s single-threaded (speedup {speedup:.2f}x). "
                "When semaphore slots are set to 1 or jobs are very short, thread synchronization "
                "overhead limits concurrency gains."
            )

        if multi_result.semaphore_slots < multi_result.num_workers:
            observations.append(
                f"Concurrency was intentionally bounded by the semaphore ({multi_result.semaphore_slots} "
                f"slot(s) for {multi_result.num_workers} workers). Measured peak simultaneous resource "
                f"holders reached {peak_active}/{multi_result.semaphore_slots}, confirming semaphore enforcement."
            )
        else:
            observations.append(
                f"Effective parallel capacity was {effective_parallelism} concurrent job(s); measured "
                f"peak active semaphore holders reached {peak_active}/{multi_result.semaphore_slots}."
            )

        worker_counts = multi_result.worker_job_counts
        if worker_counts:
            busiest_worker, max_jobs = max(worker_counts.items(), key=lambda item: item[1])
            lightest_worker, min_jobs = min(worker_counts.items(), key=lambda item: item[1])
            observations.append(
                f"Workload distribution across workers ranged from {min_jobs} job(s) ({lightest_worker}) "
                f"to {max_jobs} job(s) ({busiest_worker}), dynamically balanced by the shared FIFO queue."
            )

        if single_result.completion_order != multi_result.completion_order:
            observations.append(
                "Job completion order differed between single-threaded (strict FIFO) and multithreaded "
                "execution because shorter concurrent jobs finished ahead of longer jobs started earlier."
            )

        return observations


class ExecutionController:
    """Thread-safe coordinator allowing frontends (e.g. Streamlit) to run the backend non-blockingly.

    Prevents duplicate workers or duplicate job runs across UI reruns while preserving the job
    catalog so identical datasets can be benchmarked across Single-Threaded and Multithreaded modes.
    """

    def __init__(self, logger: ActivityLogger | None = None) -> None:
        self.logger = logger or ActivityLogger(write_to_file=True)
        self._lock = threading.Lock()

        # Configured job definitions (preserved across execution modes for fair comparison)
        self._job_catalog: list[Job] = []

        # Live runtime state
        self._is_running: bool = False
        self._current_mode: str = MODE_MULTITHREADED
        self._configured_workers: int = DEFAULT_WORKER_COUNT
        self._configured_semaphore_slots: int = DEFAULT_SEMAPHORE_SLOTS
        self._active_executor: SingleThreadExecutor | MultiThreadExecutor | None = None
        self._coordinator_thread: threading.Thread | None = None
        self._last_error: str | None = None

        # Saved results for dashboard display and performance comparison
        self._latest_result: ExecutionResult | None = None
        self._single_result: ExecutionResult | None = None
        self._multi_result: ExecutionResult | None = None
        self._benchmark_phase: str | None = None

    @property
    def is_running(self) -> bool:
        with self._lock:
            return self._is_running

    @property
    def current_mode(self) -> str:
        with self._lock:
            return self._current_mode

    @property
    def configured_workers(self) -> int:
        with self._lock:
            return self._configured_workers

    @property
    def configured_semaphore_slots(self) -> int:
        with self._lock:
            return self._configured_semaphore_slots

    @property
    def last_error(self) -> str | None:
        with self._lock:
            return self._last_error

    @property
    def benchmark_phase(self) -> str | None:
        with self._lock:
            return self._benchmark_phase

    @property
    def latest_result(self) -> ExecutionResult | None:
        with self._lock:
            return self._latest_result

    @property
    def single_result(self) -> ExecutionResult | None:
        with self._lock:
            return self._single_result

    @property
    def multi_result(self) -> ExecutionResult | None:
        with self._lock:
            return self._multi_result

    def add_job_to_catalog(self, job: Job) -> None:
        with self._lock:
            if self._is_running:
                raise RuntimeError("Cannot modify job queue while execution is in progress.")
            existing_ids = {j.job_id for j in self._job_catalog}
            if job.job_id in existing_ids:
                raise JobValidationError(f"Duplicate Job ID '{job.job_id}' already exists in queue.")
            self._job_catalog.append(job)
        self.logger.log(
            event_type="JOB_CREATED",
            actor="User",
            job_id=job.job_id,
            message=f"Created job '{job.job_name}' (duration={job.duration}s).",
        )
        self.logger.log(
            event_type="JOB_ADDED",
            actor="QueueManager",
            job_id=job.job_id,
            message=f"Queued job '{job.job_name}' into shared job queue catalog.",
        )

    def add_jobs_to_catalog(self, jobs: Iterable[Job], replace: bool = False) -> int:
        job_list = list(jobs)
        with self._lock:
            if self._is_running:
                raise RuntimeError("Cannot modify job queue while execution is in progress.")
            if replace:
                self._job_catalog = []
            existing_ids = {j.job_id for j in self._job_catalog}
            batch_ids: set[str] = set()
            for job in job_list:
                if job.job_id in existing_ids or job.job_id in batch_ids:
                    raise JobValidationError(
                        f"Duplicate Job ID '{job.job_id}' already exists in queue."
                    )
                batch_ids.add(job.job_id)
            self._job_catalog.extend(job_list)

        for job in job_list:
            self.logger.log(
                event_type="JOB_CREATED",
                actor="CSVLoader",
                job_id=job.job_id,
                message=f"Loaded job '{job.job_name}' (duration={job.duration}s).",
            )
            self.logger.log(
                event_type="JOB_ADDED",
                actor="QueueManager",
                job_id=job.job_id,
                message=f"Queued job '{job.job_name}' into shared job queue catalog.",
            )
        return len(job_list)

    def clear_catalog(self) -> None:
        with self._lock:
            if self._is_running:
                raise RuntimeError("Cannot clear job queue while execution is in progress.")
            self._job_catalog.clear()
            self._latest_result = None
            self._active_executor = None
        self.logger.log(
            event_type="QUEUE_CLEARED",
            actor="User",
            message="Cleared all jobs from the shared job queue.",
        )

    def get_catalog_jobs(self) -> list[Job]:
        with self._lock:
            return [job.clone_fresh() for job in self._job_catalog]

    def get_catalog_ids(self) -> set[str]:
        with self._lock:
            return {job.job_id for job in self._job_catalog}

    def start_execution(
        self,
        mode: str,
        num_workers: int,
        semaphore_slots: int,
    ) -> bool:
        """Start a real single-threaded or multithreaded run on a background coordinator thread."""
        with self._lock:
            if self._is_running:
                return False
            if not self._job_catalog:
                raise JobValidationError("Job queue is empty. Add jobs or load a CSV dataset first.")

            jobs_snapshot = [job.clone_fresh() for job in self._job_catalog]
            self._is_running = True
            self._current_mode = mode
            self._configured_workers = 1 if mode == MODE_SINGLE_THREADED else num_workers
            self._configured_semaphore_slots = semaphore_slots
            self._last_error = None
            self._benchmark_phase = mode

            if mode == MODE_SINGLE_THREADED:
                executor: SingleThreadExecutor | MultiThreadExecutor = SingleThreadExecutor(
                    semaphore_slots=semaphore_slots,
                    logger=self.logger,
                )
            else:
                executor = MultiThreadExecutor(
                    num_workers=num_workers,
                    semaphore_slots=semaphore_slots,
                    logger=self.logger,
                )
            self._active_executor = executor

        def _coordinator() -> None:
            try:
                result = executor.execute(jobs_snapshot)
                with self._lock:
                    self._latest_result = result
                    if mode == MODE_SINGLE_THREADED:
                        self._single_result = result
                    else:
                        self._multi_result = result
            except Exception as exc:  # noqa: BLE001
                with self._lock:
                    self._last_error = str(exc)
            finally:
                with self._lock:
                    self._is_running = False
                    self._benchmark_phase = None

        thread = threading.Thread(target=_coordinator, name="ExecutionCoordinator", daemon=True)
        with self._lock:
            self._coordinator_thread = thread
        thread.start()
        return True

    def start_full_benchmark(self, num_workers: int, semaphore_slots: int) -> bool:
        """Run Single-Threaded then Multithreaded sequentially in the background on identical jobs."""
        with self._lock:
            if self._is_running:
                return False
            if not self._job_catalog:
                raise JobValidationError("Job queue is empty. Add jobs or load a CSV dataset first.")
            jobs_snapshot = [job.clone_fresh() for job in self._job_catalog]
            self._is_running = True
            self._configured_workers = num_workers
            self._configured_semaphore_slots = semaphore_slots
            self._last_error = None
            self._current_mode = MODE_SINGLE_THREADED
            self._benchmark_phase = "Phase 1/2: Single-Threaded"

        def _benchmark_coordinator() -> None:
            try:
                single_exec = SingleThreadExecutor(semaphore_slots=1, logger=self.logger)
                with self._lock:
                    self._active_executor = single_exec
                    self._current_mode = MODE_SINGLE_THREADED
                    self._benchmark_phase = "Phase 1/2: Single-Threaded"
                single_res = single_exec.execute(jobs_snapshot)
                with self._lock:
                    self._single_result = single_res
                    self._latest_result = single_res

                multi_exec = MultiThreadExecutor(
                    num_workers=num_workers,
                    semaphore_slots=semaphore_slots,
                    logger=self.logger,
                )
                with self._lock:
                    self._active_executor = multi_exec
                    self._current_mode = MODE_MULTITHREADED
                    self._benchmark_phase = f"Phase 2/2: Multithreaded ({num_workers} workers)"
                multi_res = multi_exec.execute(jobs_snapshot)
                with self._lock:
                    self._multi_result = multi_res
                    self._latest_result = multi_res
            except Exception as exc:  # noqa: BLE001
                with self._lock:
                    self._last_error = str(exc)
            finally:
                with self._lock:
                    self._is_running = False
                    self._benchmark_phase = None

        thread = threading.Thread(target=_benchmark_coordinator, name="BenchmarkCoordinator", daemon=True)
        with self._lock:
            self._coordinator_thread = thread
        thread.start()
        return True

    def reset_execution(self, clear_comparison: bool = False) -> None:
        """Reset execution results back to Pending catalog state (only when idle)."""
        with self._lock:
            if self._is_running:
                raise RuntimeError("Cannot reset execution while workers are actively running.")
            self._active_executor = None
            self._latest_result = None
            self._last_error = None
            self._benchmark_phase = None
            if clear_comparison:
                self._single_result = None
                self._multi_result = None
        self.logger.log(
            event_type="EXECUTION_RESET",
            actor="User",
            message="Reset execution state to Pending while preserving queued jobs.",
        )

    def get_live_snapshot(self) -> dict[str, object]:
        """Return a consistent, non-blocking snapshot of jobs, workers, queue, and semaphore state."""
        with self._lock:
            is_running = self._is_running
            mode = self._current_mode
            configured_workers = self._configured_workers
            configured_slots = self._configured_semaphore_slots
            active_exec = self._active_executor
            latest_result = self._latest_result
            catalog_count = len(self._job_catalog)
            catalog_dicts = [j.to_dict() for j in self._job_catalog]
            phase = self._benchmark_phase
            last_error = self._last_error

        # Case 1: Active live execution
        if is_running and active_exec is not None and active_exec.active_queue is not None:
            counts = active_exec.active_queue.get_counts()
            jobs_table = [j.to_dict() for j in active_exec.active_queue.get_all_jobs()]
            workers = (
                active_exec.active_worker_manager.get_worker_snapshots()
                if active_exec.active_worker_manager is not None
                else []
            )
            active_workers = (
                active_exec.active_worker_manager.active_worker_count()
                if active_exec.active_worker_manager is not None
                else 0
            )
            semaphore_snap = (
                active_exec.active_semaphore.get_snapshot()
                if active_exec.active_semaphore is not None
                else {
                    "max_slots": configured_slots,
                    "available_slots": configured_slots,
                    "in_use_slots": 0,
                    "peak_active": 0,
                    "total_acquisitions": 0,
                    "active_holders": [],
                    "recent_events": [],
                }
            )
            mutex_stats = (
                active_exec.active_mutex.get_stats()
                if active_exec.active_mutex is not None
                else {"acquisitions": 0, "releases": 0, "current_holder": None}
            )
            return {
                "is_running": True,
                "mode": mode,
                "phase": phase,
                "configured_workers": configured_workers,
                "active_workers": active_workers,
                "configured_slots": configured_slots,
                "counts": counts,
                "jobs": jobs_table,
                "workers": workers,
                "semaphore": semaphore_snap,
                "mutex": mutex_stats,
                "last_error": last_error,
            }

        # Case 2: Completed run exists and matches catalog size (or latest run available)
        if latest_result is not None and latest_result.total_jobs == catalog_count:
            counts = {
                "total": latest_result.total_jobs,
                "pending": 0,
                "running": 0,
                "completed": latest_result.completed_count,
                "failed": latest_result.failed_count,
            }
            return {
                "is_running": False,
                "mode": latest_result.mode,
                "phase": None,
                "configured_workers": latest_result.num_workers,
                "active_workers": 0,
                "configured_slots": latest_result.semaphore_slots,
                "counts": counts,
                "jobs": latest_result.job_records(),
                "workers": latest_result.worker_snapshots,
                "semaphore": latest_result.semaphore_snapshot,
                "mutex": latest_result.mutex_stats,
                "last_error": last_error,
            }

        # Case 3: Idle before execution (or after queue modification/reset)
        idle_workers = [
            {
                "worker_id": f"Worker-{i}",
                "status": "Idle",
                "current_job_id": "None",
                "current_job_name": "Ready",
                "jobs_processed": 0,
                "jobs_failed": 0,
                "total_work_time": 0.0,
                "processed_job_ids": [],
                "last_activity": "Awaiting execution start",
                "started_at": "-",
                "terminated_at": "-",
                "is_alive": False,
            }
            for i in range(1, configured_workers + 1)
        ]
        return {
            "is_running": False,
            "mode": mode,
            "phase": None,
            "configured_workers": configured_workers,
            "active_workers": 0,
            "configured_slots": configured_slots,
            "counts": {
                "total": catalog_count,
                "pending": catalog_count,
                "running": 0,
                "completed": 0,
                "failed": 0,
            },
            "jobs": catalog_dicts,
            "workers": idle_workers,
            "semaphore": {
                "max_slots": configured_slots,
                "available_slots": configured_slots,
                "in_use_slots": 0,
                "peak_active": 0,
                "total_acquisitions": 0,
                "active_holders": [],
                "recent_events": [],
            },
            "mutex": {
                "mutex_name": "CompletionMutex",
                "acquisitions": 0,
                "releases": 0,
                "current_holder": None,
            },
            "last_error": last_error,
        }

    def get_performance_comparison(self) -> PerformanceComparison | None:
        with self._lock:
            single = self._single_result
            multi = self._multi_result
        if single is None or multi is None:
            return None
        return PerformanceAnalyzer.compare_results(single_result=single, multi_result=multi)
