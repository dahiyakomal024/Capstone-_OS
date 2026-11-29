"""Modules 4 & 5: Mutex Synchronization, Semaphore Synchronization, and Activity Logging."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import threading
import time
from typing import Iterator

from config import EXECUTION_LOG_PATH, MAX_SEMAPHORE_SLOTS, MIN_SEMAPHORE_SLOTS


def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


@dataclass(frozen=True)
class ActivityEvent:
    """Single timestamped execution or synchronization event."""

    timestamp: str
    event_type: str
    actor: str
    job_id: str | None
    message: str

    def to_log_line(self) -> str:
        job_part = f" | Job={self.job_id}" if self.job_id else ""
        return f"[{self.timestamp}] [{self.event_type:<18}] [{self.actor:<10}]{job_part} | {self.message}"

    def to_dict(self) -> dict[str, str]:
        return {
            "Timestamp": self.timestamp,
            "Event": self.event_type,
            "Actor": self.actor,
            "Job ID": self.job_id or "-",
            "Details": self.message,
        }


class ActivityLogger:
    """Thread-safe event logger storing events in memory and appending to logs/execution.log."""

    def __init__(self, log_file: Path | None = EXECUTION_LOG_PATH, write_to_file: bool = True) -> None:
        self._lock = threading.Lock()
        self._events: list[ActivityEvent] = []
        self._log_file = log_file
        self._write_to_file = write_to_file
        if self._write_to_file and self._log_file is not None:
            self._log_file.parent.mkdir(parents=True, exist_ok=True)

    def log(
        self,
        event_type: str,
        actor: str,
        message: str,
        job_id: str | None = None,
    ) -> ActivityEvent:
        """Record an event safely across threads."""
        event = ActivityEvent(
            timestamp=_now_str(),
            event_type=event_type,
            actor=actor,
            job_id=job_id,
            message=message,
        )
        with self._lock:
            self._events.append(event)
            if self._write_to_file and self._log_file is not None:
                try:
                    with self._log_file.open("a", encoding="utf-8") as fp:
                        fp.write(event.to_log_line() + "\n")
                except OSError:
                    # Keep in-memory logging operational even if file I/O is restricted
                    pass
        return event

    def get_events(self, limit: int | None = None) -> list[ActivityEvent]:
        """Return a thread-safe snapshot of recorded events."""
        with self._lock:
            if limit is not None and limit > 0:
                return list(self._events[-limit:])
            return list(self._events)

    def get_events_as_dicts(self, limit: int | None = None) -> list[dict[str, str]]:
        return [ev.to_dict() for ev in self.get_events(limit=limit)]

    def clear(self, truncate_file: bool = False) -> None:
        """Clear in-memory events and optionally clear the log file."""
        with self._lock:
            self._events.clear()
            if truncate_file and self._log_file is not None:
                try:
                    self._log_file.write_text("", encoding="utf-8")
                except OSError:
                    pass


class MutexManager:
    """Module 4: Explicit Mutex wrapper around threading.Lock to protect shared state."""

    def __init__(self, logger: ActivityLogger | None = None, name: str = "SharedStateMutex") -> None:
        self._lock = threading.Lock()
        self._meta_lock = threading.Lock()
        self._logger = logger
        self.name = name
        self._acquire_count: int = 0
        self._release_count: int = 0
        self._current_holder: str | None = None

    def acquire(self, actor: str, purpose: str = "access shared state", job_id: str | None = None) -> None:
        """Acquire the underlying threading.Lock and record synchronization telemetry."""
        self._lock.acquire()
        with self._meta_lock:
            self._acquire_count += 1
            self._current_holder = actor
        if self._logger is not None:
            self._logger.log(
                event_type="MUTEX_ACQUIRED",
                actor=actor,
                job_id=job_id,
                message=f"{actor} acquired {self.name} to {purpose}.",
            )

    def release(self, actor: str, job_id: str | None = None) -> None:
        """Release the underlying threading.Lock safely."""
        with self._meta_lock:
            self._release_count += 1
            if self._current_holder == actor:
                self._current_holder = None
        if self._logger is not None:
            self._logger.log(
                event_type="MUTEX_RELEASED",
                actor=actor,
                job_id=job_id,
                message=f"{actor} released {self.name}.",
            )
        self._lock.release()

    @contextmanager
    def locked(self, actor: str, purpose: str = "access shared state", job_id: str | None = None) -> Iterator[None]:
        """Context manager guaranteeing acquire/release pairing even on exceptions."""
        self.acquire(actor=actor, purpose=purpose, job_id=job_id)
        try:
            yield
        finally:
            self.release(actor=actor, job_id=job_id)

    def get_stats(self) -> dict[str, object]:
        with self._meta_lock:
            return {
                "mutex_name": self.name,
                "acquisitions": self._acquire_count,
                "releases": self._release_count,
                "current_holder": self._current_holder,
            }


@dataclass(frozen=True)
class SemaphoreEvent:
    """Record of a worker acquiring or releasing a bounded semaphore slot."""

    timestamp: str
    action: str
    worker_id: str
    job_id: str | None
    slots_available_after: int
    max_slots: int

    def to_dict(self) -> dict[str, object]:
        return {
            "Timestamp": self.timestamp,
            "Action": self.action,
            "Worker": self.worker_id,
            "Job ID": self.job_id or "-",
            "Slots Available": f"{self.slots_available_after} / {self.max_slots}",
        }


class SemaphoreManager:
    """Module 5: Bounded resource access controller built on threading.Semaphore."""

    def __init__(self, max_slots: int, logger: ActivityLogger | None = None) -> None:
        if not isinstance(max_slots, int) or isinstance(max_slots, bool):
            raise ValueError("Semaphore slots must be a positive integer.")
        if max_slots < MIN_SEMAPHORE_SLOTS or max_slots > MAX_SEMAPHORE_SLOTS:
            raise ValueError(
                f"Semaphore slots must be between {MIN_SEMAPHORE_SLOTS} and {MAX_SEMAPHORE_SLOTS}, got {max_slots}."
            )

        self.max_slots: int = max_slots
        self._semaphore = threading.Semaphore(max_slots)
        self._state_lock = threading.Lock()
        self._logger = logger

        self._available_slots: int = max_slots
        self._active_holders: dict[str, dict[str, str]] = {}
        self._peak_active: int = 0
        self._total_acquisitions: int = 0
        self._history: list[SemaphoreEvent] = []

    def acquire(self, worker_id: str, job_id: str | None = None) -> None:
        """Block until a resource slot is available, then acquire it."""
        self._semaphore.acquire()
        ts = _now_str()
        with self._state_lock:
            self._available_slots -= 1
            self._total_acquisitions += 1
            self._active_holders[worker_id] = {
                "worker_id": worker_id,
                "job_id": job_id or "-",
                "acquired_at": ts,
            }
            active_now = len(self._active_holders)
            if active_now > self._peak_active:
                self._peak_active = active_now
            slots_after = self._available_slots
            self._history.append(
                SemaphoreEvent(
                    timestamp=ts,
                    action="ACQUIRED",
                    worker_id=worker_id,
                    job_id=job_id,
                    slots_available_after=slots_after,
                    max_slots=self.max_slots,
                )
            )

        if self._logger is not None:
            self._logger.log(
                event_type="SEMAPHORE_ACQUIRED",
                actor=worker_id,
                job_id=job_id,
                message=(
                    f"{worker_id} acquired shared resource slot "
                    f"(available: {slots_after}/{self.max_slots})."
                ),
            )

    def release(self, worker_id: str, job_id: str | None = None) -> None:
        """Release a previously acquired resource slot."""
        ts = _now_str()
        with self._state_lock:
            self._active_holders.pop(worker_id, None)
            self._available_slots = min(self.max_slots, self._available_slots + 1)
            slots_after = self._available_slots
            self._history.append(
                SemaphoreEvent(
                    timestamp=ts,
                    action="RELEASED",
                    worker_id=worker_id,
                    job_id=job_id,
                    slots_available_after=slots_after,
                    max_slots=self.max_slots,
                )
            )
        self._semaphore.release()

        if self._logger is not None:
            self._logger.log(
                event_type="SEMAPHORE_RELEASED",
                actor=worker_id,
                job_id=job_id,
                message=(
                    f"{worker_id} released shared resource slot "
                    f"(available: {slots_after}/{self.max_slots})."
                ),
            )

    @contextmanager
    def resource_slot(self, worker_id: str, job_id: str | None = None) -> Iterator[None]:
        """Context manager ensuring semaphore slots are always released."""
        self.acquire(worker_id=worker_id, job_id=job_id)
        try:
            yield
        finally:
            self.release(worker_id=worker_id, job_id=job_id)

    def get_snapshot(self) -> dict[str, object]:
        """Return current semaphore availability, active holders, and usage counters."""
        with self._state_lock:
            return {
                "max_slots": self.max_slots,
                "available_slots": self._available_slots,
                "in_use_slots": self.max_slots - self._available_slots,
                "peak_active": self._peak_active,
                "total_acquisitions": self._total_acquisitions,
                "active_holders": list(self._active_holders.values()),
                "recent_events": [ev.to_dict() for ev in self._history[-25:]],
            }

    def get_history(self) -> list[SemaphoreEvent]:
        with self._state_lock:
            return list(self._history)


class SharedMetrics:
    """Shared completion counters explicitly guarded by MutexManager to prevent race conditions."""

    def __init__(self, mutex: MutexManager) -> None:
        self._mutex = mutex
        self.completed_count: int = 0
        self.failed_count: int = 0
        self.total_job_processing_time: float = 0.0
        self.completion_order: list[str] = []
        self.worker_job_counts: dict[str, int] = {}

    def record_completion(
        self,
        worker_id: str,
        job_id: str,
        actual_duration: float,
        success: bool = True,
    ) -> None:
        """Update shared counters safely inside the mutex critical section."""
        with self._mutex.locked(
            actor=worker_id,
            purpose="update shared job completion metrics",
            job_id=job_id,
        ):
            # Explicit read-modify-write inside critical section protected by threading.Lock
            if success:
                current = self.completed_count
                self.completed_count = current + 1
                self.completion_order.append(job_id)
            else:
                current_failed = self.failed_count
                self.failed_count = current_failed + 1

            self.total_job_processing_time += actual_duration
            self.worker_job_counts[worker_id] = self.worker_job_counts.get(worker_id, 0) + 1

    def get_snapshot(self, actor: str = "System") -> dict[str, object]:
        """Read consistent shared counter state under the mutex."""
        with self._mutex.locked(actor=actor, purpose="read shared completion metrics"):
            return {
                "completed_count": self.completed_count,
                "failed_count": self.failed_count,
                "total_processed": self.completed_count + self.failed_count,
                "total_job_processing_time": round(self.total_job_processing_time, 4),
                "completion_order": list(self.completion_order),
                "worker_job_counts": dict(self.worker_job_counts),
            }


def demonstrate_mutex_protection(
    num_threads: int = 8,
    increments_per_thread: int = 500,
) -> dict[str, int | bool]:
    """Utility verifying zero lost updates under concurrent increments using MutexManager."""
    mutex = MutexManager(logger=None, name="CounterTestMutex")
    shared_counter = {"value": 0}

    def _increment_worker(idx: int) -> None:
        actor = f"TestWorker-{idx}"
        for _ in range(increments_per_thread):
            with mutex.locked(actor=actor, purpose="increment shared counter"):
                current = shared_counter["value"]
                # Tiny yield encourages context switching while lock holds exclusion
                time.sleep(0)
                shared_counter["value"] = current + 1

    threads = [
        threading.Thread(target=_increment_worker, args=(i + 1,), daemon=True)
        for i in range(num_threads)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    expected = num_threads * increments_per_thread
    return {
        "expected": expected,
        "actual": shared_counter["value"],
        "race_free": shared_counter["value"] == expected,
    }
