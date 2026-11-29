"""Central configuration for the Multithreaded Job Processing System."""

from __future__ import annotations

from pathlib import Path

# Project paths
BASE_DIR: Path = Path(__file__).resolve().parent
DATA_DIR: Path = BASE_DIR / "data"
LOGS_DIR: Path = BASE_DIR / "logs"
SCREENSHOTS_DIR: Path = BASE_DIR / "screenshots"
REPORT_DIR: Path = BASE_DIR / "report"

SAMPLE_CSV_PATH: Path = DATA_DIR / "sample_jobs.csv"
EXECUTION_LOG_PATH: Path = LOGS_DIR / "execution.log"

# Ensure runtime directories exist
DATA_DIR.mkdir(parents=True, exist_ok=True)
LOGS_DIR.mkdir(parents=True, exist_ok=True)

# Execution defaults & constraints
DEFAULT_WORKER_COUNT: int = 4
MIN_WORKER_COUNT: int = 1
MAX_WORKER_COUNT: int = 16

DEFAULT_SEMAPHORE_SLOTS: int = 3
MIN_SEMAPHORE_SLOTS: int = 1
MAX_SEMAPHORE_SLOTS: int = 16

MIN_JOB_DURATION: float = 0.01
MAX_JOB_DURATION: float = 60.0

QUEUE_POLL_TIMEOUT: float = 0.05

# Execution modes
MODE_SINGLE_THREADED: str = "Single-Threaded"
MODE_MULTITHREADED: str = "Multithreaded"

# UI Design Tokens (Dark Navy Enterprise Palette)
THEME_COLORS: dict[str, str] = {
    "bg_primary": "#0B1120",
    "bg_surface": "#111B2E",
    "bg_elevated": "#162238",
    "border": "#1F304D",
    "accent_blue": "#3B82F6",
    "accent_cyan": "#06B6D4",
    "text_primary": "#F1F5F9",
    "text_secondary": "#94A3B8",
    "status_pending": "#94A3B8",
    "status_running": "#06B6D4",
    "status_completed": "#10B981",
    "status_failed": "#EF4444",
    "status_waiting": "#F59E0B",
}

# Required CSV columns
REQUIRED_CSV_COLUMNS: tuple[str, ...] = ("job_id", "job_name", "duration")
