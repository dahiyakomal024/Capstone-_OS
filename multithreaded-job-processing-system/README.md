# Multithreaded Job Processing System

An Operating Systems capstone project built exclusively with **Python 3.11+** and **Streamlit**, demonstrating multithreaded worker pools, a thread-safe shared job queue (`queue.Queue`), mutex synchronization (`threading.Lock`), semaphore resource bounding (`threading.Semaphore`), and empirical single-threaded vs. multithreaded performance benchmarking.

---

## 1. Project Introduction

Modern backend services routinely process batches of I/O-bound jobs such as file uploads, database queries, API synchronization, and report generation. Executing these jobs one at a time leaves the system idle during I/O waits. This project implements a complete, observable **Multithreaded Job Processing System** with an interactive Streamlit dashboard that allows students and evaluators to inspect live thread execution, verify synchronization guarantees, and measure actual wall-clock speedup on identical workloads.

---

## 2. Problem Statement

Sequential (single-threaded) execution of independent I/O-bound jobs results in high total turnaround time equal to the cumulative duration of all queued jobs. Introducing concurrent worker threads improves throughput, but introduces classic Operating Systems concurrency hazards if left unsynchronized:

- **Duplicate or lost jobs** when multiple threads poll an unprotected job list.
- **Race conditions** when concurrent workers update shared completion counters and execution order records simultaneously.
- **Unbounded resource contention** when too many worker threads access a limited external resource (e.g., database connection pool or API rate limit) at the same time.

---

## 3. Objectives

1. Implement modular Python job management supporting manual creation and validated CSV upload.
2. Build a single thread-safe shared FIFO job queue using `queue.Queue` with duplicate-execution protection.
3. Dynamically spawn, coordinate, monitor, and cleanly terminate worker threads using `threading.Thread`.
4. Protect shared completion metrics and job state transitions using explicit mutex locking (`threading.Lock`).
5. Bound concurrent resource access using a user-configurable counting semaphore (`threading.Semaphore`).
6. Execute identical datasets in both **Single-Threaded** and **Multithreaded** modes using `time.perf_counter()` and calculate actual measured **Speedup**, **Time Saved**, and **Performance Improvement (%)**.
7. Deliver a clean, dark-navy enterprise **Streamlit** dashboard backed by real Python execution and verified with **Pytest**.

---

## 4. Features

- **7-Page Streamlit Dashboard:** Dashboard, Job Queue, Worker Threads, Execution, Performance Comparison, Activity Logs, and About Project.
- **Manual & CSV Job Ingestion:** Strict validation for missing columns, duplicate Job IDs, empty files, invalid durations, and invalid data types.
- **Non-Blocking Live Execution:** Background coordinator thread keeps Streamlit responsive while displaying real-time progress, worker states, and semaphore slot availability without creating duplicate workers across reruns.
- **Mutex & Semaphore Telemetry:** Live lock acquisition counts, active semaphore holders, peak concurrency, and timestamped acquire/release history.
- **Empirical Performance Visualizations:** Interactive Plotly bar charts (execution time, worker contribution) and cumulative completion timeline curves generated strictly from measured runs.
- **Persistent Execution Traces:** All lifecycle and synchronization events are logged to `logs/execution.log`.
- **Automated Pytest Suite:** 31 unit and concurrency test cases covering jobs, queues, workers, mutexes, semaphores, and performance calculations.

> **Strict Scope:** This project focuses exclusively on Operating Systems multithreading, shared queues, mutexes, semaphores, and performance benchmarking. It intentionally does **not** include CPU scheduling algorithms, virtual memory management, deadlock detectors, or file-system simulators.

---

## 5. Technology Stack

| Component | Technology |
|---|---|
| Programming Language | Python 3.11+ |
| Frontend & Dashboard | Streamlit |
| Thread Management | `threading` |
| Shared Job Queue | `queue.Queue` |
| Mutex Synchronization | `threading.Lock` |
| Semaphore Synchronization | `threading.Semaphore` |
| Data Processing | Pandas |
| Interactive Charts | Plotly |
| Execution Measurement | `time` / `time.perf_counter` |
| Automated Testing | Pytest |

---

## 6. Architecture

```text
                    +-------------------------------------------+
                    |         Streamlit Dashboard (app.py)      |
                    |  7 Pages • Session State • Plotly Charts  |
                    +---------------------+---------------------+
                                          |
                                          v
                    +-------------------------------------------+
                    |      ExecutionController (Non-Blocking)   |
                    +------------+----------------+-------------+
                                 |                |
                +----------------+                +----------------+
                v                                                  v
   +-------------------------+                        +-------------------------+
   |  SingleThreadExecutor   |                        |   MultiThreadExecutor   |
   |  (1 Worker Thread)      |                        |   (N Worker Threads)    |
   +------------+------------+                        +------------+------------+
                |                                                  |
                +------------------------+-------------------------+
                                         v
                    +-------------------------------------------+
                    |      SharedJobQueue (queue.Queue)         |
                    |   J1 -> J2 -> J3 -> J4 -> ... -> J24      |
                    +---------------------+---------------------+
                                          |
                      +-------------------+-------------------+
                      v                   v                   v
                 [Worker-1]          [Worker-2]          [Worker-N]
                      \                   |                   /
                       +--------+---------+---------+--------+
                                v                   v
                 +-----------------------+  +-----------------------+
                 |   SemaphoreManager    |  |     MutexManager      |
                 | (threading.Semaphore) |  |   (threading.Lock)    |
                 |  Bounded K Slots      |  |  SharedMetrics Guard  |
                 +-----------+-----------+  +-----------+-----------+
                             \                         /
                              +-----------+-----------+
                                          v
                            +---------------------------+
                            | ActivityLogger -> .log    |
                            +---------------------------+
```

---

## 7. Project Structure

```text
multithreaded-job-processing-system/
├── .streamlit/
│   └── config.toml                # Dark navy enterprise Streamlit theme
├── app.py                         # 7-page Streamlit dashboard
├── config.py                      # Central paths, defaults, and theme tokens
├── requirements.txt               # Python dependencies
├── README.md                      # Project documentation
├── core/
│   ├── __init__.py
│   ├── job.py                     # Job entity, JobStatus, CSV parser & validator
│   ├── job_queue.py               # SharedJobQueue wrapping queue.Queue
│   ├── synchronization.py         # ActivityLogger, MutexManager, SemaphoreManager, SharedMetrics
│   ├── worker.py                  # Worker thread implementation
│   └── worker_manager.py          # Dynamic WorkerManager pool coordinator
├── execution/
│   ├── __init__.py
│   ├── single_thread.py           # SingleThreadExecutor & ExecutionResult
│   ├── multi_thread.py            # MultiThreadExecutor
│   └── performance.py             # PerformanceAnalyzer & ExecutionController
├── data/
│   └── sample_jobs.csv            # 24 realistic simulated I/O-bound jobs
├── tests/
│   ├── __init__.py
│   ├── test_jobs.py
│   ├── test_queue.py
│   ├── test_workers.py
│   ├── test_synchronization.py
│   └── test_performance.py
├── logs/
│   └── execution.log              # Real timestamped execution traces
├── screenshots/
│   ├── 01_dashboard.jpg
│   ├── 02_worker_threads.jpg
│   └── 03_performance_comparison.jpg
└── report/
    └── capstone_report.md         # Full 12-section academic capstone report
```

---

## 8. Installation (Windows & Cross-Platform)

### Prerequisites
- **Python 3.11 or higher** installed and added to Windows `PATH` (`python --version`).

### Setup Steps (Windows PowerShell / Command Prompt)

```powershell
cd multithreaded-job-processing-system

# Optional but recommended: create and activate a virtual environment
python -m venv .venv
.venv\Scripts\activate

# Install all required dependencies
pip install -r requirements.txt
```

---

## 9. Execution Instructions

Launch the Streamlit dashboard locally on Windows:

```powershell
streamlit run app.py
```

Streamlit will open automatically in your browser at `http://localhost:8501`.

### Quick Demonstration Workflow
1. Open **Job Queue** to inspect the preloaded 24-job `data/sample_jobs.csv` dataset (or upload a custom CSV / add jobs manually).
2. Navigate to **Execution**, configure **Worker Threads** (e.g., `4`) and **Semaphore Resource Slots** (e.g., `4` or `2` to demonstrate semaphore throttling).
3. Click **Run Both Modes (1 vs 4 Workers)** or run **Single-Threaded** and **Multithreaded** individually.
4. Observe live thread progress on **Worker Threads** and **Dashboard**.
5. Inspect measured charts and speedup formulas on **Performance Comparison**.
6. Review mutex/semaphore event traces on **Activity Logs**.

---

## 10. Sample Input (`data/sample_jobs.csv`)

```csv
job_id,job_name,duration
J1,Data Ingestion Pipeline,1.2
J2,Cloud File Upload,1.8
J3,Quarterly Report Generation,0.8
J4,Batch Image Compression,2.0
J5,Analytics Database Query,1.0
```
*(Full dataset includes 24 simulated I/O-bound jobs totaling 29.50 seconds of work.)*

---

## 11. Sample Output (Actual Measured Results)

Running the 24-job `data/sample_jobs.csv` dataset through `PerformanceAnalyzer.run_benchmark(jobs, num_workers=4, semaphore_slots=4)` produced the following measured results:

| Metric | Single-Threaded (1 Worker) | Multithreaded (4 Workers, 4 Slots) |
|---|---|---|
| Total Jobs | 24 | 24 |
| Completed / Failed | 24 / 0 | 24 / 0 |
| Total Execution Time | **29.6011 s** | **7.7679 s** |
| Time Saved | — | **21.8332 s** |
| Measured Speedup | 1.00x | **3.81x** |
| Performance Improvement | — | **73.76%** |
| Peak Concurrent Semaphore Holders | 1 / 1 | 4 / 4 |
| Mutex Lock Acquisitions | 25 | 25 |
| Worker Job Distribution | Worker-1: 24 | Worker-1: 6, Worker-2: 5, Worker-3: 7, Worker-4: 6 |

### Sample Execution Trace (`logs/execution.log`)

```text
[2026-11-28 09:12:45.814] [EXECUTION_STARTED ] [System    ] | Starting Multithreaded execution for 24 job(s) with 4 worker(s) and 4 semaphore slot(s).
[2026-11-28 09:12:45.817] [WORKER_STARTED    ] [Worker-1  ] | Worker-1 started and listening on shared queue.
[2026-11-28 09:12:45.818] [JOB_RETRIEVED     ] [Worker-1  ] | Job=J1 | Worker-1 retrieved job 'Data Ingestion Pipeline' from shared queue.
[2026-11-28 09:12:45.818] [SEMAPHORE_ACQUIRED] [Worker-1  ] | Job=J1 | Worker-1 acquired shared resource slot (available: 3/4).
[2026-11-28 09:12:45.819] [JOB_STARTED       ] [Worker-1  ] | Job=J1 | Worker-1 started job 'Data Ingestion Pipeline' (target=1.2s).
...
[2026-11-28 09:12:46.620] [MUTEX_ACQUIRED    ] [Worker-3  ] | Job=J3 | Worker-3 acquired CompletionMutex to update shared job completion metrics.
[2026-11-28 09:12:46.620] [MUTEX_RELEASED    ] [Worker-3  ] | Job=J3 | Worker-3 released CompletionMutex.
[2026-11-28 09:12:46.620] [JOB_COMPLETED     ] [Worker-3  ] | Job=J3 | Worker-3 completed job 'Quarterly Report Generation' in 0.801s.
[2026-11-28 09:12:46.621] [SEMAPHORE_RELEASED] [Worker-3  ] | Job=J3 | Worker-3 released shared resource slot (available: 1/4).
```

### Application Screenshots
- `screenshots/01_dashboard.jpg` — System Dashboard & Synchronization Telemetry
- `screenshots/02_worker_threads.jpg` — Worker Cards & Semaphore Resource Monitor
- `screenshots/03_performance_comparison.jpg` — Measured Performance Comparison & Plotly Charts

---

## 12. Testing Instructions

Run the complete Pytest test suite from the project root:

```powershell
pytest -v
```

All 31 test cases across `tests/test_jobs.py`, `tests/test_queue.py`, `tests/test_workers.py`, `tests/test_synchronization.py`, and `tests/test_performance.py` validate job validation, queue FIFO safety, empty queue handling, duplicate prevention, worker lifecycle termination, mutex race-condition protection, semaphore concurrency bounds, and empirical performance formulas.
