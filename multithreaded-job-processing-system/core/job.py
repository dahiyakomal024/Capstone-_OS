"""Module 1: Job Management — Job entity, validation, and CSV ingestion."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Iterable, TextIO

from config import MAX_JOB_DURATION, MIN_JOB_DURATION, REQUIRED_CSV_COLUMNS


class JobStatus(str, Enum):
    """Lifecycle states of a job in the processing system."""

    PENDING = "Pending"
    RUNNING = "Running"
    COMPLETED = "Completed"
    FAILED = "Failed"


class JobValidationError(ValueError):
    """Raised when a job definition or CSV file fails validation."""


@dataclass
class Job:
    """Represents a single unit of simulated I/O-bound work."""

    job_id: str
    job_name: str
    duration: float
    status: JobStatus = JobStatus.PENDING
    start_timestamp: float | None = None
    completion_timestamp: float | None = None
    actual_duration: float | None = None
    assigned_worker: str | None = None
    created_at: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3])
    start_time_str: str | None = None
    completion_time_str: str | None = None
    error_message: str | None = None
    fail_on_execution: bool = False  # Optional test hook for simulating runtime job errors

    def __post_init__(self) -> None:
        self.job_id = _validate_job_id(self.job_id)
        self.job_name = _validate_job_name(self.job_name)
        self.duration = _validate_duration(self.duration)
        if not isinstance(self.status, JobStatus):
            self.status = JobStatus(str(self.status))

    def clone_fresh(self) -> Job:
        """Return a fresh PENDING copy of this job with identical input parameters."""
        return Job(
            job_id=self.job_id,
            job_name=self.job_name,
            duration=self.duration,
            fail_on_execution=self.fail_on_execution,
        )

    def to_dict(self) -> dict[str, object]:
        """Convert job state into a plain dictionary suitable for tabular display."""
        return {
            "Job ID": self.job_id,
            "Job Name": self.job_name,
            "Configured Duration (s)": round(self.duration, 3),
            "Status": self.status.value,
            "Assigned Worker": self.assigned_worker or "-",
            "Start Time": self.start_time_str or "-",
            "Completion Time": self.completion_time_str or "-",
            "Actual Duration (s)": round(self.actual_duration, 4) if self.actual_duration is not None else None,
            "Error": self.error_message or "",
        }


def _validate_job_id(job_id: object) -> str:
    if not isinstance(job_id, str) or not job_id.strip():
        raise JobValidationError("Job ID must be a non-empty string.")
    cleaned = job_id.strip()
    if len(cleaned) > 64:
        raise JobValidationError(f"Job ID '{cleaned}' exceeds maximum length of 64 characters.")
    return cleaned


def _validate_job_name(job_name: object) -> str:
    if not isinstance(job_name, str) or not job_name.strip():
        raise JobValidationError("Job name must be a non-empty string.")
    cleaned = job_name.strip()
    if len(cleaned) > 120:
        raise JobValidationError(f"Job name '{cleaned}' exceeds maximum length of 120 characters.")
    return cleaned


def _validate_duration(duration: object) -> float:
    if isinstance(duration, bool):
        raise JobValidationError("Job duration must be a valid positive number, not a boolean.")
    try:
        numeric = float(duration)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise JobValidationError(
            f"Invalid job duration '{duration}'. Expected a positive numeric value."
        ) from exc

    if numeric != numeric or numeric == float("inf") or numeric == float("-inf"):
        raise JobValidationError(f"Job duration must be a finite number, got '{duration}'.")
    if numeric < MIN_JOB_DURATION:
        raise JobValidationError(
            f"Job duration must be at least {MIN_JOB_DURATION} seconds, got {numeric}."
        )
    if numeric > MAX_JOB_DURATION:
        raise JobValidationError(
            f"Job duration cannot exceed {MAX_JOB_DURATION} seconds, got {numeric}."
        )
    return round(numeric, 4)


def create_job(
    job_id: str,
    job_name: str,
    duration: float | int | str,
    existing_ids: Iterable[str] | None = None,
) -> Job:
    """Create and validate a single Job, optionally checking for duplicate Job IDs."""
    job = Job(job_id=job_id, job_name=job_name, duration=duration)  # type: ignore[arg-type]
    if existing_ids is not None:
        normalized_existing = {str(eid).strip() for eid in existing_ids}
        if job.job_id in normalized_existing:
            raise JobValidationError(f"Duplicate Job ID detected: '{job.job_id}'.")
    return job


def parse_jobs_from_csv_text(
    csv_text: str,
    existing_ids: Iterable[str] | None = None,
) -> list[Job]:
    """Parse and strictly validate jobs from raw CSV text.

    Validates:
    - Empty files
    - Missing required columns (job_id, job_name, duration)
    - Invalid data types / missing cell values
    - Invalid durations (non-numeric, <= 0, out of bounds)
    - Duplicate Job IDs within the file or against existing_ids
    """
    if csv_text is None or not csv_text.strip():
        raise JobValidationError("CSV file is empty. Please provide at least one job row.")

    stream = io.StringIO(csv_text.strip())
    return _parse_csv_stream(stream, existing_ids=existing_ids)


def load_jobs_from_csv(
    file_path: str | Path,
    existing_ids: Iterable[str] | None = None,
) -> list[Job]:
    """Load and validate jobs from a CSV file on disk."""
    path = Path(file_path)
    if not path.exists():
        raise JobValidationError(f"CSV file not found: {path}")
    content = path.read_text(encoding="utf-8-sig")
    return parse_jobs_from_csv_text(content, existing_ids=existing_ids)


def _parse_csv_stream(
    stream: TextIO,
    existing_ids: Iterable[str] | None = None,
) -> list[Job]:
    reader = csv.DictReader(stream)
    if not reader.fieldnames:
        raise JobValidationError("CSV file has no header row.")

    normalized_headers = [h.strip() for h in reader.fieldnames if h is not None]
    missing_columns = [col for col in REQUIRED_CSV_COLUMNS if col not in normalized_headers]
    if missing_columns:
        raise JobValidationError(
            f"Missing required CSV column(s): {', '.join(missing_columns)}. "
            f"Required columns: {', '.join(REQUIRED_CSV_COLUMNS)}."
        )

    existing_set: set[str] = {str(eid).strip() for eid in (existing_ids or ())}
    seen_in_file: set[str] = set()
    jobs: list[Job] = []

    for row_index, raw_row in enumerate(reader, start=2):
        # Normalize keys by stripping whitespace
        row = {(k.strip() if k else ""): (v.strip() if isinstance(v, str) else v) for k, v in raw_row.items()}

        # Skip completely blank trailing lines
        if all(not value for value in row.values()):
            continue

        raw_id = row.get("job_id", "")
        raw_name = row.get("job_name", "")
        raw_duration = row.get("duration", "")

        if not raw_id:
            raise JobValidationError(f"Row {row_index}: 'job_id' is missing or empty.")
        if not raw_name:
            raise JobValidationError(f"Row {row_index}: 'job_name' is missing or empty.")
        if raw_duration is None or raw_duration == "":
            raise JobValidationError(f"Row {row_index}: 'duration' is missing or empty.")

        if raw_id in seen_in_file:
            raise JobValidationError(f"Row {row_index}: Duplicate Job ID '{raw_id}' found inside CSV.")
        if raw_id in existing_set:
            raise JobValidationError(f"Row {row_index}: Job ID '{raw_id}' already exists in the queue.")

        try:
            job = Job(job_id=raw_id, job_name=raw_name, duration=raw_duration)  # type: ignore[arg-type]
        except JobValidationError as exc:
            raise JobValidationError(f"Row {row_index}: {exc}") from exc

        seen_in_file.add(job.job_id)
        jobs.append(job)

    if not jobs:
        raise JobValidationError("CSV file contains headers but no valid job rows.")

    return jobs
