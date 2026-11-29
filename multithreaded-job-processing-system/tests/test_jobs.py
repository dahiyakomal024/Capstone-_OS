"""Pytest unit tests for Module 1: Job Management and CSV validation."""

from __future__ import annotations

import pytest

from config import SAMPLE_CSV_PATH
from core.job import (
    Job,
    JobStatus,
    JobValidationError,
    create_job,
    load_jobs_from_csv,
    parse_jobs_from_csv_text,
)


def test_create_valid_job() -> None:
    """Test 1: Creating a valid job initializes expected fields and PENDING status."""
    job = create_job(job_id="J100", job_name="Report Generation", duration=1.5)
    assert job.job_id == "J100"
    assert job.job_name == "Report Generation"
    assert job.duration == 1.5
    assert job.status == JobStatus.PENDING
    assert job.start_timestamp is None
    assert job.completion_timestamp is None
    assert job.actual_duration is None


@pytest.mark.parametrize("bad_duration", [0, -1, -0.5, "abc", None, True, float("inf"), 999.0])
def test_invalid_job_duration_rejected(bad_duration: object) -> None:
    """Test 4: Invalid job durations raise JobValidationError."""
    with pytest.raises(JobValidationError):
        Job(job_id="J_BAD", job_name="Invalid Duration Task", duration=bad_duration)  # type: ignore[arg-type]


def test_duplicate_job_id_rejected_on_manual_create() -> None:
    """Manual creation rejects duplicate Job IDs when existing_ids are supplied."""
    with pytest.raises(JobValidationError, match="Duplicate Job ID"):
        create_job("J1", "Duplicate Job", 1.0, existing_ids=["J1", "J2"])


def test_csv_empty_file_rejected() -> None:
    """Empty CSV input raises JobValidationError."""
    with pytest.raises(JobValidationError, match="empty"):
        parse_jobs_from_csv_text("   \n  ")


def test_csv_missing_columns_rejected() -> None:
    """CSV missing any required column (job_id, job_name, duration) is rejected."""
    bad_csv = "job_id,job_name\nJ1,Task One\n"
    with pytest.raises(JobValidationError, match="Missing required CSV column"):
        parse_jobs_from_csv_text(bad_csv)


def test_csv_duplicate_ids_rejected() -> None:
    """CSV containing duplicate Job IDs is rejected."""
    dup_csv = "job_id,job_name,duration\nJ1,Task One,1.0\nJ1,Task Two,2.0\n"
    with pytest.raises(JobValidationError, match="Duplicate Job ID"):
        parse_jobs_from_csv_text(dup_csv)


def test_csv_invalid_data_type_rejected() -> None:
    """CSV containing non-numeric duration is rejected with row details."""
    bad_type_csv = "job_id,job_name,duration\nJ1,Task One,not_a_number\n"
    with pytest.raises(JobValidationError, match="Row 2"):
        parse_jobs_from_csv_text(bad_type_csv)


def test_load_sample_csv_dataset() -> None:
    """Sample dataset loads cleanly and contains at least 20 valid jobs."""
    jobs = load_jobs_from_csv(SAMPLE_CSV_PATH)
    assert len(jobs) >= 20
    ids = [job.job_id for job in jobs]
    assert len(ids) == len(set(ids))
    assert all(job.duration > 0 for job in jobs)
