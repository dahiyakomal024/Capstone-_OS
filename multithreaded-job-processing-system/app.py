"""Streamlit Dashboard for the Multithreaded Job Processing System (OS Capstone)."""

from __future__ import annotations

import time
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from config import (
    DEFAULT_SEMAPHORE_SLOTS,
    DEFAULT_WORKER_COUNT,
    EXECUTION_LOG_PATH,
    MAX_JOB_DURATION,
    MAX_SEMAPHORE_SLOTS,
    MAX_WORKER_COUNT,
    MIN_JOB_DURATION,
    MIN_SEMAPHORE_SLOTS,
    MIN_WORKER_COUNT,
    MODE_MULTITHREADED,
    MODE_SINGLE_THREADED,
    SAMPLE_CSV_PATH,
    THEME_COLORS,
)
from core.job import (
    JobValidationError,
    create_job,
    load_jobs_from_csv,
    parse_jobs_from_csv_text,
)
from core.synchronization import ActivityLogger
from execution.performance import (
    ExecutionController,
    GIL_EXPLANATION,
    PerformanceComparison,
)

# ---------------------------------------------------------------------------
# Page Configuration & Enterprise Dark Navy Theme CSS
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="Multithreaded Job Processing System",
    page_icon="⚙️",
    layout="wide",
    initial_sidebar_state="expanded",
)

CUSTOM_CSS = f"""
<style>
    .stApp {{
        background-color: {THEME_COLORS["bg_primary"]};
        color: {THEME_COLORS["text_primary"]};
    }}
    section[data-testid="stSidebar"] {{
        background-color: {THEME_COLORS["bg_surface"]};
        border-right: 1px solid {THEME_COLORS["border"]};
    }}
    div[data-testid="stMetric"] {{
        background-color: {THEME_COLORS["bg_surface"]};
        border: 1px solid {THEME_COLORS["border"]};
        border-radius: 10px;
        padding: 14px 16px;
    }}
    div[data-testid="stMetricLabel"] {{
        color: {THEME_COLORS["text_secondary"]};
        font-size: 0.82rem;
        font-weight: 600;
        text-transform: uppercase;
        letter-spacing: 0.04em;
    }}
    div[data-testid="stMetricValue"] {{
        color: {THEME_COLORS["text_primary"]};
        font-size: 1.65rem;
        font-weight: 700;
    }}
    .enterprise-card {{
        background-color: {THEME_COLORS["bg_surface"]};
        border: 1px solid {THEME_COLORS["border"]};
        border-radius: 10px;
        padding: 18px 20px;
        margin-bottom: 14px;
    }}
    .worker-card {{
        background-color: {THEME_COLORS["bg_surface"]};
        border: 1px solid {THEME_COLORS["border"]};
        border-radius: 10px;
        padding: 16px 18px;
        margin-bottom: 14px;
    }}
    .card-header-row {{
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 10px;
    }}
    .worker-title {{
        font-size: 1.05rem;
        font-weight: 700;
        color: {THEME_COLORS["text_primary"]};
        margin: 0;
    }}
    .status-badge {{
        display: inline-block;
        padding: 3px 10px;
        border-radius: 6px;
        font-size: 0.76rem;
        font-weight: 600;
        letter-spacing: 0.03em;
    }}
    .badge-running {{
        background-color: rgba(6, 182, 212, 0.16);
        color: #22D3EE;
        border: 1px solid rgba(6, 182, 212, 0.45);
    }}
    .badge-waiting {{
        background-color: rgba(245, 158, 11, 0.16);
        color: #FBBF24;
        border: 1px solid rgba(245, 158, 11, 0.45);
    }}
    .badge-completed, .badge-terminated {{
        background-color: rgba(16, 185, 129, 0.16);
        color: #34D399;
        border: 1px solid rgba(16, 185, 129, 0.45);
    }}
    .badge-idle, .badge-pending {{
        background-color: rgba(148, 163, 184, 0.14);
        color: #CBD5E1;
        border: 1px solid rgba(148, 163, 184, 0.35);
    }}
    .badge-failed {{
        background-color: rgba(239, 68, 68, 0.16);
        color: #F87171;
        border: 1px solid rgba(239, 68, 68, 0.45);
    }}
    .meta-line {{
        color: {THEME_COLORS["text_secondary"]};
        font-size: 0.86rem;
        margin: 4px 0;
    }}
    .meta-value {{
        color: {THEME_COLORS["text_primary"]};
        font-weight: 600;
    }}
    .section-subtitle {{
        color: {THEME_COLORS["text_secondary"]};
        font-size: 0.94rem;
        margin-top: -8px;
        margin-bottom: 18px;
    }}
    .divider-line {{
        border-top: 1px solid {THEME_COLORS["border"]};
        margin: 14px 0;
    }}
    .formula-box {{
        background-color: {THEME_COLORS["bg_elevated"]};
        border-left: 3px solid {THEME_COLORS["accent_cyan"]};
        border-radius: 6px;
        padding: 12px 16px;
        font-family: monospace;
        font-size: 0.9rem;
        color: {THEME_COLORS["text_primary"]};
        margin: 10px 0;
    }}
</style>
"""

st.markdown(CUSTOM_CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# Session State Initialization (Safe across Streamlit reruns)
# ---------------------------------------------------------------------------
def get_controller() -> ExecutionController:
    """Return the singleton ExecutionController stored in st.session_state."""
    if "controller" not in st.session_state:
        logger = ActivityLogger(log_file=EXECUTION_LOG_PATH, write_to_file=True)
        controller = ExecutionController(logger=logger)
        if SAMPLE_CSV_PATH.exists():
            try:
                sample_jobs = load_jobs_from_csv(SAMPLE_CSV_PATH)
                controller.add_jobs_to_catalog(sample_jobs, replace=True)
            except JobValidationError:
                pass
        st.session_state["controller"] = controller

    st.session_state.setdefault("confirm_clear_queue", False)
    st.session_state.setdefault("confirm_reset_execution", False)
    st.session_state.setdefault("selected_mode", MODE_MULTITHREADED)
    st.session_state.setdefault("configured_workers", DEFAULT_WORKER_COUNT)
    st.session_state.setdefault("configured_slots", DEFAULT_SEMAPHORE_SLOTS)
    st.session_state.setdefault("auto_refresh", True)
    return st.session_state["controller"]


def status_badge_html(status: str) -> str:
    lowered = status.lower()
    if "running" in lowered:
        css_class = "badge-running"
    elif "waiting" in lowered:
        css_class = "badge-waiting"
    elif "completed" in lowered or "terminated" in lowered:
        css_class = "badge-completed"
    elif "failed" in lowered:
        css_class = "badge-failed"
    else:
        css_class = "badge-idle"
    return f'<span class="status-badge {css_class}">{status}</span>'


def style_plotly_figure(fig: go.Figure) -> go.Figure:
    fig.update_layout(
        paper_bgcolor=THEME_COLORS["bg_surface"],
        plot_bgcolor=THEME_COLORS["bg_primary"],
        font=dict(color=THEME_COLORS["text_primary"], family="sans-serif"),
        margin=dict(l=24, r=24, t=48, b=36),
        xaxis=dict(gridcolor="#1B2A44", zerolinecolor="#1B2A44"),
        yaxis=dict(gridcolor="#1B2A44", zerolinecolor="#1B2A44"),
        legend=dict(bgcolor="rgba(0,0,0,0)"),
    )
    return fig


def handle_live_polling(controller: ExecutionController) -> None:
    """Safely trigger periodic rerun ONLY while background worker threads are active."""
    if controller.is_running and st.session_state.get("auto_refresh", True):
        time.sleep(0.45)
        st.rerun()


# ---------------------------------------------------------------------------
# Sidebar Navigation
# ---------------------------------------------------------------------------
controller = get_controller()
snapshot = controller.get_live_snapshot()

with st.sidebar:
    st.markdown(
        f"""
        <div style="margin-bottom: 0.35rem;">
            <div style="font-size: 1.65rem; font-weight: 700; line-height: 1.25; color: {THEME_COLORS['text_primary']};">
                Multithreaded Job System
            </div>
            <div style="font-size: 0.98rem; font-weight: 500; margin-top: 0.35rem; color: {THEME_COLORS['text_secondary']};">
                OS Capstone • Python + Streamlit
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.markdown('<div class="divider-line"></div>', unsafe_allow_html=True)

    page = st.radio(
        "Navigation",
        options=[
            "Dashboard",
            "Job Queue",
            "Worker Threads",
            "Execution",
            "Performance Comparison",
            "Activity Logs",
            "About Project",
        ],
        label_visibility="collapsed",
    )

    st.markdown('<div class="divider-line"></div>', unsafe_allow_html=True)
    st.markdown("**Runtime Summary**")
    counts = snapshot["counts"]
    assert isinstance(counts, dict)
    state_label = "Running" if snapshot["is_running"] else "Idle"
    st.markdown(
        f"""
        <div class="enterprise-card" style="padding: 12px 14px;">
            <div class="meta-line">State: {status_badge_html(state_label)}</div>
            <div class="meta-line">Mode: <span class="meta-value">{snapshot["mode"]}</span></div>
            <div class="meta-line">Queued Jobs: <span class="meta-value">{counts["total"]}</span></div>
            <div class="meta-line">Completed: <span class="meta-value">{counts["completed"]} / {counts["total"]}</span></div>
            <div class="meta-line">Active Workers: <span class="meta-value">{snapshot["active_workers"]}</span></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if st.button("Refresh View", use_container_width=True):
        st.rerun()


# ---------------------------------------------------------------------------
# PAGE 1: DASHBOARD
# ---------------------------------------------------------------------------
def render_dashboard(ctrl: ExecutionController, snap: dict[str, object]) -> None:
    st.title("System Dashboard")
    st.markdown(
        '<p class="section-subtitle">Real-time overview of shared job queue throughput, worker threads, mutex locks, and semaphore slot allocation.</p>',
        unsafe_allow_html=True,
    )

    counts_map = snap["counts"]
    assert isinstance(counts_map, dict)
    sem_snap = snap["semaphore"]
    assert isinstance(sem_snap, dict)
    mutex_snap = snap["mutex"]
    assert isinstance(mutex_snap, dict)

    if snap["is_running"]:
        phase_text = snap["phase"] or snap["mode"]
        st.info(f"Execution in progress — **{phase_text}** ({snap['active_workers']} active worker thread(s)).")
    elif snap["last_error"]:
        st.error(f"Last execution error: {snap['last_error']}")

    # Top KPI row
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Total Jobs", counts_map["total"])
    c2.metric("Pending Jobs", counts_map["pending"])
    c3.metric("Running Jobs", counts_map["running"])
    c4.metric("Completed Jobs", counts_map["completed"])

    c5, c6, c7, c8 = st.columns(4)
    c5.metric("Failed Jobs", counts_map["failed"])
    c6.metric("Active Workers", snap["active_workers"])
    c7.metric("Execution Mode", str(snap["mode"]))
    c8.metric(
        "Semaphore Slots Free",
        f"{sem_snap['available_slots']} / {sem_snap['max_slots']}",
    )

    # Overall completion progress bar
    total_jobs = int(counts_map["total"])
    finished_jobs = int(counts_map["completed"]) + int(counts_map["failed"])
    progress_ratio = (finished_jobs / total_jobs) if total_jobs > 0 else 0.0
    st.progress(
        progress_ratio,
        text=f"Completion Progress: {finished_jobs} of {total_jobs} jobs processed ({progress_ratio * 100:.1f}%)",
    )

    st.markdown("### Live Job Processing Activity")
    left_col, right_col = st.columns([1.65, 1.0], gap="medium")

    with left_col:
        jobs_rows = snap["jobs"]
        assert isinstance(jobs_rows, list)
        if jobs_rows:
            df_jobs = pd.DataFrame(jobs_rows)[
                ["Job ID", "Job Name", "Configured Duration (s)", "Status", "Assigned Worker", "Actual Duration (s)"]
            ]
            st.dataframe(df_jobs, use_container_width=True, hide_index=True, height=340)
        else:
            st.info("No jobs in the shared queue. Visit the Job Queue page to add jobs or load a CSV dataset.")

    with right_col:
        st.markdown(
            f"""
            <div class="enterprise-card">
                <div class="card-header-row">
                    <span class="worker-title">Synchronization Telemetry</span>
                    {status_badge_html("Active" if snap["is_running"] else "Idle")}
                </div>
                <div class="meta-line">Mutex Lock: <span class="meta-value">{mutex_snap.get("mutex_name", "CompletionMutex")}</span></div>
                <div class="meta-line">Mutex Acquisitions: <span class="meta-value">{mutex_snap.get("acquisitions", 0)}</span></div>
                <div class="meta-line">Mutex Releases: <span class="meta-value">{mutex_snap.get("releases", 0)}</span></div>
                <div class="divider-line"></div>
                <div class="meta-line">Semaphore Slots Available: <span class="meta-value">{sem_snap.get("available_slots", 0)} / {sem_snap.get("max_slots", 0)}</span></div>
                <div class="meta-line">Peak Concurrent Holders: <span class="meta-value">{sem_snap.get("peak_active", 0)}</span></div>
                <div class="meta-line">Total Resource Acquisitions: <span class="meta-value">{sem_snap.get("total_acquisitions", 0)}</span></div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        st.markdown("**Recent Activity Events**")
        recent_events = ctrl.logger.get_events_as_dicts(limit=8)
        if recent_events:
            df_recent = pd.DataFrame(reversed(recent_events))[["Timestamp", "Event", "Actor", "Job ID"]]
            st.dataframe(df_recent, use_container_width=True, hide_index=True, height=205)
        else:
            st.caption("No activity events recorded yet.")

    handle_live_polling(ctrl)


# ---------------------------------------------------------------------------
# PAGE 2: JOB QUEUE
# ---------------------------------------------------------------------------
def render_job_queue(ctrl: ExecutionController, snap: dict[str, object]) -> None:
    st.title("Shared Job Queue")
    st.markdown(
        '<p class="section-subtitle">Manage jobs in Python\'s thread-safe queue.Queue via manual creation or validated CSV upload.</p>',
        unsafe_allow_html=True,
    )

    is_running = bool(snap["is_running"])
    if is_running:
        st.warning("Queue edits are disabled while worker threads are actively processing jobs.")

    col_manual, col_csv = st.columns([1.0, 1.0], gap="large")

    # Manual Job Creation Form
    with col_manual:
        st.markdown("#### Add Job Manually")
        with st.form("manual_job_form", clear_on_submit=True):
            suggested_num = len(ctrl.get_catalog_ids()) + 1
            job_id_input = st.text_input("Job ID", value=f"J{suggested_num}", placeholder="e.g. J25")
            job_name_input = st.text_input("Job Name", placeholder="e.g. Database Backup Sync")
            duration_input = st.number_input(
                "Simulated I/O Duration (seconds)",
                min_value=float(MIN_JOB_DURATION),
                max_value=float(MAX_JOB_DURATION),
                value=1.0,
                step=0.1,
            )
            add_submitted = st.form_submit_button("Add Job to Queue", disabled=is_running, use_container_width=True)

            if add_submitted:
                try:
                    new_job = create_job(
                        job_id=job_id_input,
                        job_name=job_name_input,
                        duration=duration_input,
                        existing_ids=ctrl.get_catalog_ids(),
                    )
                    ctrl.add_job_to_catalog(new_job)
                    st.success(f"Added job **{new_job.job_id} — {new_job.job_name}** ({new_job.duration}s) to shared queue.")
                    st.rerun()
                except (JobValidationError, RuntimeError) as exc:
                    st.error(str(exc))

    # CSV Upload & Sample Dataset Controls
    with col_csv:
        st.markdown("#### Upload Jobs via CSV")
        st.caption("Required CSV headers: `job_id, job_name, duration` (validated for duplicates, missing columns, empty files, and invalid types).")
        replace_existing = st.checkbox("Replace existing queue on CSV load", value=True, disabled=is_running)
        uploaded_file = st.file_uploader("Select CSV File", type=["csv"], disabled=is_running)

        if uploaded_file is not None:
            if st.button("Import Uploaded CSV", type="primary", disabled=is_running, use_container_width=True):
                try:
                    raw_text = uploaded_file.getvalue().decode("utf-8-sig")
                    existing = set() if replace_existing else ctrl.get_catalog_ids()
                    parsed_jobs = parse_jobs_from_csv_text(raw_text, existing_ids=existing)
                    count = ctrl.add_jobs_to_catalog(parsed_jobs, replace=replace_existing)
                    st.success(f"Successfully validated and loaded **{count}** job(s) from `{uploaded_file.name}`.")
                    st.rerun()
                except UnicodeDecodeError:
                    st.error("Unable to decode file as UTF-8 text. Please upload a valid UTF-8 CSV file.")
                except (JobValidationError, RuntimeError) as exc:
                    st.error(f"CSV Validation Error: {exc}")

        btn_col1, btn_col2 = st.columns(2)
        with btn_col1:
            if st.button("Load Sample Dataset (24 Jobs)", disabled=is_running, use_container_width=True):
                try:
                    sample_jobs = load_jobs_from_csv(SAMPLE_CSV_PATH)
                    count = ctrl.add_jobs_to_catalog(sample_jobs, replace=True)
                    st.success(f"Loaded {count} sample I/O-bound jobs from `data/sample_jobs.csv`.")
                    st.rerun()
                except (JobValidationError, RuntimeError) as exc:
                    st.error(str(exc))
        with btn_col2:
            if SAMPLE_CSV_PATH.exists():
                st.download_button(
                    label="Download Sample CSV",
                    data=SAMPLE_CSV_PATH.read_text(encoding="utf-8"),
                    file_name="sample_jobs.csv",
                    mime="text/csv",
                    use_container_width=True,
                )

    st.markdown('<div class="divider-line"></div>', unsafe_allow_html=True)

    # Queue Table Header & Clear Queue Confirmation
    header_l, header_r = st.columns([3, 1])
    with header_l:
        counts_map = snap["counts"]
        assert isinstance(counts_map, dict)
        st.markdown(f"#### Queued Jobs ({counts_map['total']} Total)")
    with header_r:
        if not st.session_state["confirm_clear_queue"]:
            if st.button("Clear Queue", disabled=is_running or counts_map["total"] == 0, use_container_width=True):
                st.session_state["confirm_clear_queue"] = True
                st.rerun()
        else:
            st.warning("Confirm clearing all jobs?")
            cc1, cc2 = st.columns(2)
            if cc1.button("Confirm Clear", type="primary", use_container_width=True):
                try:
                    ctrl.clear_catalog()
                    st.session_state["confirm_clear_queue"] = False
                    st.success("Shared job queue cleared.")
                    st.rerun()
                except RuntimeError as exc:
                    st.error(str(exc))
            if cc2.button("Cancel", use_container_width=True):
                st.session_state["confirm_clear_queue"] = False
                st.rerun()

    jobs_rows = snap["jobs"]
    assert isinstance(jobs_rows, list)
    if jobs_rows:
        df_queue = pd.DataFrame(jobs_rows)
        st.dataframe(df_queue, use_container_width=True, hide_index=True, height=400)
    else:
        st.info("The shared job queue is currently empty. Add a job manually or load a CSV file above.")


# ---------------------------------------------------------------------------
# PAGE 3: WORKER THREADS
# ---------------------------------------------------------------------------
def render_worker_threads(ctrl: ExecutionController, snap: dict[str, object]) -> None:
    st.title("Worker Threads")
    st.markdown(
        '<p class="section-subtitle">Inspect individual Python threading.Thread worker states, assigned jobs, and execution statistics.</p>',
        unsafe_allow_html=True,
    )

    workers = snap["workers"]
    assert isinstance(workers, list)
    total_processed = sum(int(w["jobs_processed"]) for w in workers)
    sem_snap = snap["semaphore"]
    assert isinstance(sem_snap, dict)

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Configured Workers", snap["configured_workers"])
    m2.metric("Active Threads", snap["active_workers"])
    m3.metric("Total Jobs Processed", total_processed)
    m4.metric("Semaphore Capacity", f"{sem_snap['max_slots']} slot(s)")

    if not workers:
        st.info("No worker threads configured yet. Configure and start execution from the Execution page.")
        return

    st.markdown("### Individual Worker Cards")
    cols_per_row = 3 if len(workers) >= 3 else max(1, len(workers))
    for start_idx in range(0, len(workers), cols_per_row):
        row_slice = workers[start_idx : start_idx + cols_per_row]
        cols = st.columns(cols_per_row)
        for col, worker in zip(cols, row_slice):
            processed_ids = worker.get("processed_job_ids", [])
            assert isinstance(processed_ids, list)
            processed_preview = ", ".join(processed_ids[-6:]) if processed_ids else "None yet"
            if len(processed_ids) > 6:
                processed_preview = f"... {processed_preview}"

            current_job_display = (
                f"{worker['current_job_id']} — {worker['current_job_name']}"
                if worker["current_job_id"] != "None"
                else "None"
            )
            with col:
                st.markdown(
                    f"""
                    <div class="worker-card">
                        <div class="card-header-row">
                            <p class="worker-title">{worker["worker_id"]}</p>
                            {status_badge_html(str(worker["status"]))}
                        </div>
                        <div class="meta-line">Current Job: <span class="meta-value">{current_job_display}</span></div>
                        <div class="meta-line">Jobs Processed: <span class="meta-value">{worker["jobs_processed"]}</span> (Failed: {worker["jobs_failed"]})</div>
                        <div class="meta-line">Cumulative Work Time: <span class="meta-value">{float(worker["total_work_time"]):.3f}s</span></div>
                        <div class="meta-line">Started / Terminated: <span class="meta-value">{worker["started_at"]} / {worker["terminated_at"]}</span></div>
                        <div class="meta-line">Recent Jobs: <span class="meta-value">{processed_preview}</span></div>
                        <div class="divider-line"></div>
                        <div class="meta-line">Execution Info: <span class="meta-value">{worker["last_activity"]}</span></div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    handle_live_polling(ctrl)


# ---------------------------------------------------------------------------
# PAGE 4: EXECUTION
# ---------------------------------------------------------------------------
def render_execution(ctrl: ExecutionController, snap: dict[str, object]) -> None:
    st.title("Job Execution & Synchronization Control")
    st.markdown(
        '<p class="section-subtitle">Configure execution mode, worker thread pool size, and semaphore slots to run real Python backend threads.</p>',
        unsafe_allow_html=True,
    )

    is_running = bool(snap["is_running"])
    counts_map = snap["counts"]
    assert isinstance(counts_map, dict)
    total_jobs = int(counts_map["total"])

    cfg_col1, cfg_col2, cfg_col3 = st.columns(3)
    with cfg_col1:
        selected_mode = st.selectbox(
            "Execution Mode",
            options=[MODE_SINGLE_THREADED, MODE_MULTITHREADED],
            index=0 if st.session_state["selected_mode"] == MODE_SINGLE_THREADED else 1,
            disabled=is_running,
        )
        st.session_state["selected_mode"] = selected_mode

    with cfg_col2:
        if selected_mode == MODE_SINGLE_THREADED:
            worker_count = 1
            st.number_input("Worker Threads (Fixed in Single-Threaded Mode)", min_value=1, max_value=1, value=1, disabled=True)
        else:
            worker_count = st.slider(
                "Worker Threads",
                min_value=MIN_WORKER_COUNT,
                max_value=MAX_WORKER_COUNT,
                value=int(st.session_state["configured_workers"]),
                disabled=is_running,
            )
            st.session_state["configured_workers"] = worker_count

    with cfg_col3:
        sem_slots = st.slider(
            "Semaphore Resource Slots",
            min_value=MIN_SEMAPHORE_SLOTS,
            max_value=MAX_SEMAPHORE_SLOTS,
            value=int(st.session_state["configured_slots"]),
            disabled=is_running,
            help="Limits how many worker threads may simultaneously hold the shared resource via threading.Semaphore.",
        )
        st.session_state["configured_slots"] = sem_slots

    # Control Action Buttons
    b1, b2, b3, b4 = st.columns([1.2, 1.35, 1.0, 0.9])
    with b1:
        if st.button(
            f"Start {selected_mode} Run",
            type="primary",
            disabled=is_running or total_jobs == 0,
            use_container_width=True,
        ):
            try:
                started = ctrl.start_execution(
                    mode=selected_mode,
                    num_workers=worker_count,
                    semaphore_slots=sem_slots,
                )
                if started:
                    st.rerun()
            except JobValidationError as exc:
                st.error(str(exc))

    with b2:
        benchmark_workers = max(2, int(st.session_state["configured_workers"]))
        if st.button(
            f"Run Both Modes (1 vs {benchmark_workers} Workers)",
            disabled=is_running or total_jobs == 0,
            use_container_width=True,
            help="Executes Single-Threaded then Multithreaded sequentially on the exact same dataset for Performance Comparison.",
        ):
            try:
                started = ctrl.start_full_benchmark(
                    num_workers=benchmark_workers,
                    semaphore_slots=sem_slots,
                )
                if started:
                    st.rerun()
            except JobValidationError as exc:
                st.error(str(exc))

    with b3:
        if not st.session_state["confirm_reset_execution"]:
            if st.button("Reset Execution", disabled=is_running, use_container_width=True):
                st.session_state["confirm_reset_execution"] = True
                st.rerun()
        else:
            r1, r2 = st.columns(2)
            if r1.button("Confirm", type="primary", use_container_width=True):
                try:
                    ctrl.reset_execution(clear_comparison=False)
                    st.session_state["confirm_reset_execution"] = False
                    st.success("Execution reset to Pending.")
                    st.rerun()
                except RuntimeError as exc:
                    st.error(str(exc))
            if r2.button("Cancel", use_container_width=True):
                st.session_state["confirm_reset_execution"] = False
                st.rerun()

    with b4:
        st.session_state["auto_refresh"] = st.checkbox(
            "Live Refresh",
            value=st.session_state["auto_refresh"],
        )

    if total_jobs == 0:
        st.warning("No jobs are currently queued. Go to **Job Queue** to add jobs or load `sample_jobs.csv`.")

    if is_running:
        phase_label = snap["phase"] or selected_mode
        st.info(f"Running **{phase_label}** — Background threads are actively consuming jobs from `queue.Queue`.")
    elif ctrl.latest_result is not None:
        latest = ctrl.latest_result
        st.success(
            f"Last completed run: **{latest.mode}** ({latest.num_workers} worker(s), "
            f"{latest.semaphore_slots} semaphore slot(s)) finished **{latest.completed_count}/{latest.total_jobs}** jobs "
            f"in **{latest.total_execution_time:.4f}s**."
        )

    # Progress Indicator
    finished = int(counts_map["completed"]) + int(counts_map["failed"])
    pct = (finished / total_jobs) if total_jobs > 0 else 0.0
    st.progress(pct, text=f"Job Execution Progress: {finished}/{total_jobs} completed ({pct * 100:.1f}%)")

    # Live Worker Activity + Semaphore Resource Monitor
    act_col, sem_col = st.columns([1.15, 1.0], gap="medium")

    with act_col:
        st.markdown("#### Worker Activity")
        workers_list = snap["workers"]
        assert isinstance(workers_list, list)
        if workers_list:
            df_workers = pd.DataFrame(
                [
                    {
                        "Worker ID": w["worker_id"],
                        "Status": w["status"],
                        "Current Job": w["current_job_id"],
                        "Jobs Done": w["jobs_processed"],
                        "Work Time (s)": round(float(w["total_work_time"]), 3),
                        "Last Activity": w["last_activity"],
                    }
                    for w in workers_list
                ]
            )
            st.dataframe(df_workers, use_container_width=True, hide_index=True, height=260)

    with sem_col:
        st.markdown("#### Semaphore Resource Monitor (`threading.Semaphore`)")
        sem_snap = snap["semaphore"]
        assert isinstance(sem_snap, dict)
        s1, s2, s3 = st.columns(3)
        s1.metric("Available Slots", f"{sem_snap['available_slots']} / {sem_snap['max_slots']}")
        s2.metric("In Use", sem_snap["in_use_slots"])
        s3.metric("Peak Active", sem_snap["peak_active"])

        active_holders = sem_snap.get("active_holders", [])
        assert isinstance(active_holders, list)
        if active_holders:
            st.caption("Workers currently holding a semaphore slot:")
            st.dataframe(pd.DataFrame(active_holders), use_container_width=True, hide_index=True, height=130)
        else:
            st.caption("No workers currently holding a semaphore slot.")

    # Semaphore Acquire / Release Trace Table
    sem_events = sem_snap.get("recent_events", [])
    assert isinstance(sem_events, list)
    if sem_events:
        st.markdown("#### Recent Semaphore Acquire / Release Trace")
        st.dataframe(pd.DataFrame(reversed(sem_events)), use_container_width=True, hide_index=True, height=220)

    handle_live_polling(ctrl)


# ---------------------------------------------------------------------------
# PAGE 5: PERFORMANCE COMPARISON
# ---------------------------------------------------------------------------
def render_performance_comparison(ctrl: ExecutionController, snap: dict[str, object]) -> None:
    st.title("Performance Comparison")
    st.markdown(
        '<p class="section-subtitle">Actual measured speedup, time saved, and worker contribution comparing Single-Threaded vs Multithreaded execution.</p>',
        unsafe_allow_html=True,
    )

    comparison: PerformanceComparison | None = ctrl.get_performance_comparison()

    if comparison is None:
        missing = []
        if ctrl.single_result is None:
            missing.append("Single-Threaded")
        if ctrl.multi_result is None:
            missing.append("Multithreaded")

        st.info(
            f"Waiting for real measured results from: **{', '.join(missing)}**. "
            "No metrics are fabricated—run both modes on the same dataset to inspect measured performance."
        )
        if not snap["is_running"] and len(ctrl.get_catalog_ids()) > 0:
            workers_to_use = max(2, int(st.session_state["configured_workers"]))
            slots_to_use = int(st.session_state["configured_slots"])
            if st.button(
                f"Run Both Modes Now (1 vs {workers_to_use} Workers, {slots_to_use} Semaphore Slots)",
                type="primary",
            ):
                ctrl.start_full_benchmark(num_workers=workers_to_use, semaphore_slots=slots_to_use)
                st.rerun()
        elif snap["is_running"]:
            st.info(f"Benchmark currently running: **{snap['phase'] or snap['mode']}**...")
            handle_live_polling(ctrl)

        with st.expander("Why Threading Speeds Up I/O-Bound Jobs (Python GIL Explanation)", expanded=True):
            st.write(GIL_EXPLANATION)
        return

    if not comparison.identical_dataset:
        st.warning(
            "The stored Single-Threaded and Multithreaded runs used different job lists. "
            "Run both modes on the same dataset from the Execution page for a controlled comparison."
        )

    # Key Measured Metrics Row
    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Single-Threaded Time", f"{comparison.single_time:.3f} s")
    k2.metric("Multithreaded Time", f"{comparison.multi_time:.3f} s")
    k3.metric("Time Saved", f"{comparison.time_saved:.3f} s")
    k4.metric("Speedup", f"{comparison.speedup:.2f}x")
    k5.metric("Improvement", f"{comparison.improvement_percent:.1f}%")

    # Row 1 Charts: Execution Time Bar Chart & Worker Contribution Chart
    chart_l, chart_r = st.columns(2, gap="medium")

    with chart_l:
        df_time = pd.DataFrame(
            {
                "Execution Mode": [
                    f"Single-Threaded (1 worker)",
                    f"Multithreaded ({comparison.multi_result.num_workers} workers)",
                ],
                "Total Execution Time (s)": [comparison.single_time, comparison.multi_time],
            }
        )
        fig_bar = px.bar(
            df_time,
            x="Execution Mode",
            y="Total Execution Time (s)",
            color="Execution Mode",
            text="Total Execution Time (s)",
            title="Total Execution Time Comparison (Lower is Better)",
            color_discrete_sequence=[THEME_COLORS["accent_blue"], THEME_COLORS["accent_cyan"]],
        )
        fig_bar.update_traces(texttemplate="%{text:.3f}s", textposition="outside")
        fig_bar.update_layout(showlegend=False)
        st.plotly_chart(style_plotly_figure(fig_bar), use_container_width=True)

    with chart_r:
        worker_counts = comparison.multi_result.worker_job_counts
        df_contrib = pd.DataFrame(
            {
                "Worker": list(worker_counts.keys()),
                "Jobs Processed": list(worker_counts.values()),
            }
        )
        fig_workers = px.bar(
            df_contrib,
            x="Worker",
            y="Jobs Processed",
            text="Jobs Processed",
            title="Worker Contribution (Jobs Processed per Thread)",
            color_discrete_sequence=[THEME_COLORS["accent_cyan"]],
        )
        fig_workers.update_traces(textposition="outside")
        st.plotly_chart(style_plotly_figure(fig_workers), use_container_width=True)

    # Row 2 Chart: Job Completion Order & Cumulative Elapsed Time Comparison
    st.markdown("#### Job Completion Comparison")
    single_jobs = [j for j in comparison.single_result.completed_jobs if j.completion_timestamp is not None]
    multi_jobs = [j for j in comparison.multi_result.completed_jobs if j.completion_timestamp is not None]

    if single_jobs and multi_jobs:
        single_t0 = min(j.start_timestamp for j in single_jobs if j.start_timestamp is not None)
        multi_t0 = min(j.start_timestamp for j in multi_jobs if j.start_timestamp is not None)

        single_curve = sorted(
            [(j.completion_timestamp - single_t0, idx + 1, j.job_id) for idx, j in enumerate(single_jobs)],
            key=lambda x: x[0],
        )
        multi_curve = sorted(
            [(j.completion_timestamp - multi_t0, idx + 1, j.job_id) for idx, j in enumerate(multi_jobs)],
            key=lambda x: x[0],
        )

        fig_comp = go.Figure()
        fig_comp.add_trace(
            go.Scatter(
                x=[pt[0] for pt in single_curve],
                y=list(range(1, len(single_curve) + 1)),
                mode="lines+markers",
                name="Single-Threaded",
                text=[pt[2] for pt in single_curve],
                hovertemplate="Job %{text}<br>Elapsed: %{x:.3f}s<br>Completed: %{y}<extra></extra>",
                line=dict(color=THEME_COLORS["accent_blue"], width=2.5),
            )
        )
        fig_comp.add_trace(
            go.Scatter(
                x=[pt[0] for pt in multi_curve],
                y=list(range(1, len(multi_curve) + 1)),
                mode="lines+markers",
                name=f"Multithreaded ({comparison.multi_result.num_workers} workers)",
                text=[pt[2] for pt in multi_curve],
                hovertemplate="Job %{text}<br>Elapsed: %{x:.3f}s<br>Completed: %{y}<extra></extra>",
                line=dict(color=THEME_COLORS["accent_cyan"], width=2.5),
            )
        )
        fig_comp.update_layout(
            title="Cumulative Job Completions Over Elapsed Time",
            xaxis_title="Elapsed Wall-Clock Time (seconds)",
            yaxis_title="Cumulative Jobs Completed",
        )
        st.plotly_chart(style_plotly_figure(fig_comp), use_container_width=True)

    # Performance Results Summary Table
    st.markdown("#### Performance Results Table")
    df_summary = pd.DataFrame(comparison.summary_rows())
    st.dataframe(df_summary, use_container_width=True, hide_index=True)

    # Automatically Generated Observations
    st.markdown("#### Measured Observations")
    obs_html = "".join(f"<li style='margin-bottom:6px;'>{obs}</li>" for obs in comparison.observations)
    st.markdown(
        f"""
        <div class="enterprise-card">
            <ul style="margin: 0; padding-left: 20px; color: {THEME_COLORS["text_primary"]};">
                {obs_html}
            </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Python GIL Technical Context
    st.markdown("#### Understanding Python's Global Interpreter Lock (GIL)")
    st.markdown(
        f"""
        <div class="enterprise-card">
            <p style="margin:0; color:{THEME_COLORS["text_secondary"]}; line-height:1.6;">{GIL_EXPLANATION}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# PAGE 6: ACTIVITY LOGS
# ---------------------------------------------------------------------------
def render_activity_logs(ctrl: ExecutionController) -> None:
    st.title("Activity Logs")
    st.markdown(
        '<p class="section-subtitle">Timestamped execution trace covering job lifecycle, worker threads, mutex locks, and semaphore resource events.</p>',
        unsafe_allow_html=True,
    )

    events = ctrl.logger.get_events()

    f1, f2, f3, f4 = st.columns([1.4, 1.2, 0.9, 0.9])
    all_event_types = sorted({ev.event_type for ev in events})
    with f1:
        selected_types = st.multiselect(
            "Filter by Event Type",
            options=all_event_types,
            default=[],
            placeholder="All event types",
        )
    with f2:
        search_query = st.text_input("Search Actor / Job ID / Message", placeholder="e.g. Worker-1 or J5")
    with f3:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        raw_text = "\n".join(ev.to_log_line() for ev in events)
        st.download_button(
            "Download Log",
            data=raw_text,
            file_name="execution.log",
            mime="text/plain",
            disabled=len(events) == 0,
            use_container_width=True,
        )
    with f4:
        st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
        if st.button("Clear Logs", disabled=len(events) == 0, use_container_width=True):
            ctrl.logger.clear(truncate_file=True)
            st.success("Activity logs cleared.")
            st.rerun()

    filtered = events
    if selected_types:
        selected_set = set(selected_types)
        filtered = [ev for ev in filtered if ev.event_type in selected_set]
    if search_query.strip():
        needle = search_query.strip().lower()
        filtered = [
            ev
            for ev in filtered
            if needle in ev.actor.lower()
            or (ev.job_id and needle in ev.job_id.lower())
            or needle in ev.message.lower()
            or needle in ev.event_type.lower()
        ]

    st.caption(f"Showing {len(filtered)} of {len(events)} recorded events (persisted to `logs/execution.log`).")

    if filtered:
        df_logs = pd.DataFrame([ev.to_dict() for ev in reversed(filtered)])
        st.dataframe(df_logs, use_container_width=True, hide_index=True, height=440)
    else:
        st.info("No activity logs match the current filter. Execute jobs to generate trace events.")


# ---------------------------------------------------------------------------
# PAGE 7: ABOUT PROJECT
# ---------------------------------------------------------------------------
def render_about_project() -> None:
    st.title("About Project")
    st.markdown(
        '<p class="section-subtitle">Operating Systems Capstone Project — Multithreaded Job Processing System in Python & Streamlit.</p>',
        unsafe_allow_html=True,
    )

    st.markdown(
        """
        <div class="enterprise-card">
            <h4>1. Problem Statement</h4>
            <p style="color:#CBD5E1; line-height:1.6;">
                Processing batches of independent I/O-bound jobs sequentially on a single thread leaves system
                capacity idle while waiting for each task to complete. Conversely, introducing concurrent worker
                threads without proper synchronization leads to race conditions, corrupted completion counters,
                duplicate job processing, and uncontrolled contention over bounded shared resources.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    col_a, col_b = st.columns(2, gap="medium")
    with col_a:
        st.markdown(
            """
            <div class="enterprise-card">
                <h4>2. Core Objectives</h4>
                <ul style="color:#CBD5E1; line-height:1.7;">
                    <li>Demonstrate multithreaded job execution with dynamic worker thread creation using Python's <code>threading</code> module.</li>
                    <li>Coordinate workers cleanly through a single thread-safe shared FIFO job queue (<code>queue.Queue</code>).</li>
                    <li>Protect shared completion state and prevent race conditions with explicit mutex synchronization (<code>threading.Lock</code>).</li>
                    <li>Bound concurrent access to a limited shared resource using a configurable semaphore (<code>threading.Semaphore</code>).</li>
                    <li>Measure and compare single-threaded vs. multithreaded execution empirically on identical job datasets.</li>
                </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(
            """
            <div class="enterprise-card">
                <h4>4. Mutex &amp; Semaphore Synchronization</h4>
                <p style="color:#CBD5E1; line-height:1.6;">
                    <strong>Mutex (<code>threading.Lock</code>):</strong> Enforces mutual exclusion when workers update
                    shared completion counters, completion order lists, and per-worker totals. Only one thread enters
                    the critical section at a time, eliminating lost updates.<br><br>
                    <strong>Semaphore (<code>threading.Semaphore</code>):</strong> Enforces a configurable upper limit
                    <em>K</em> on how many workers can simultaneously access a bounded shared resource (such as a database
                    connection pool or external API quota). Excess workers block until a slot is released.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with col_b:
        st.markdown(
            """
            <div class="enterprise-card">
                <h4>3. Multithreading &amp; Shared Job Queue</h4>
                <p style="color:#CBD5E1; line-height:1.6;">
                    All submitted jobs enter a single shared <code>queue.Queue</code>. Each worker thread runs a loop
                    that atomically retrieves the next pending job, executes it concurrently, records actual start and
                    completion timestamps with <code>time.perf_counter()</code>, and terminates safely once the queue
                    is exhausted. Duplicate dispatch guards guarantee every job executes at most once.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.markdown(
            """
            <div class="enterprise-card">
                <h4>5. Single-Threaded vs. Multithreaded Execution</h4>
                <p style="color:#CBD5E1; line-height:1.6;">
                    <strong>Single-Threaded Mode</strong> processes jobs strictly one after another using 1 worker,
                    producing total runtime roughly equal to the sum of all job durations.<br><br>
                    <strong>Multithreaded Mode</strong> dispatches <em>N</em> workers concurrently (bounded by
                    <em>K</em> semaphore slots), allowing overlapping I/O waits and significantly reducing total
                    wall-clock turnaround time.
                </p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown(
        """
        <div class="enterprise-card">
            <h4>6. Performance Comparison Formulas</h4>
            <div class="formula-box">
                Speedup = Single-Threaded Execution Time / Multithreaded Execution Time<br>
                Time Saved = Single-Threaded Execution Time - Multithreaded Execution Time<br>
                Performance Improvement (%) = (Time Saved / Single-Threaded Execution Time) × 100
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown(
        f"""
        <div class="enterprise-card">
            <h4>7. Limitations &amp; Python GIL Scope</h4>
            <p style="color:#CBD5E1; line-height:1.6;">{GIL_EXPLANATION}</p>
            <p style="color:#94A3B8; line-height:1.6; margin-top:10px;">
                <strong>Strict Scope Notice:</strong> This capstone intentionally focuses exclusively on Operating Systems
                multithreading, shared queues, mutexes, semaphores, and empirical concurrency benchmarking. Unrelated OS
                subsystems (CPU scheduling simulators, virtual memory managers, deadlock detectors, or file-system emulators)
                are intentionally excluded.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Route to Active Page
# ---------------------------------------------------------------------------
if page == "Dashboard":
    render_dashboard(controller, snapshot)
elif page == "Job Queue":
    render_job_queue(controller, snapshot)
elif page == "Worker Threads":
    render_worker_threads(controller, snapshot)
elif page == "Execution":
    render_execution(controller, snapshot)
elif page == "Performance Comparison":
    render_performance_comparison(controller, snapshot)
elif page == "Activity Logs":
    render_activity_logs(controller)
elif page == "About Project":
    render_about_project()
