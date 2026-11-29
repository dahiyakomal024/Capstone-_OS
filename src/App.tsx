import { useState } from 'react';
import {
  CheckCircle2,
  Code2,
  Copy,
  Check,
  FileCode2,
  FileText,
  FolderTree,
  Image as ImageIcon,
  Terminal,
  Activity,
} from 'lucide-react';

import appPy from '../multithreaded-job-processing-system/app.py?raw';
import configPy from '../multithreaded-job-processing-system/config.py?raw';
import requirementsTxt from '../multithreaded-job-processing-system/requirements.txt?raw';
import streamlitConfig from '../multithreaded-job-processing-system/.streamlit/config.toml?raw';
import readmeMd from '../multithreaded-job-processing-system/README.md?raw';
import reportMd from '../multithreaded-job-processing-system/report/capstone_report.md?raw';
import sampleCsv from '../multithreaded-job-processing-system/data/sample_jobs.csv?raw';
import executionLog from '../multithreaded-job-processing-system/logs/execution.log?raw';
import coreInitPy from '../multithreaded-job-processing-system/core/__init__.py?raw';
import jobPy from '../multithreaded-job-processing-system/core/job.py?raw';
import jobQueuePy from '../multithreaded-job-processing-system/core/job_queue.py?raw';
import workerPy from '../multithreaded-job-processing-system/core/worker.py?raw';
import workerManagerPy from '../multithreaded-job-processing-system/core/worker_manager.py?raw';
import syncPy from '../multithreaded-job-processing-system/core/synchronization.py?raw';
import execInitPy from '../multithreaded-job-processing-system/execution/__init__.py?raw';
import singleThreadPy from '../multithreaded-job-processing-system/execution/single_thread.py?raw';
import multiThreadPy from '../multithreaded-job-processing-system/execution/multi_thread.py?raw';
import performancePy from '../multithreaded-job-processing-system/execution/performance.py?raw';
import testJobsPy from '../multithreaded-job-processing-system/tests/test_jobs.py?raw';
import testQueuePy from '../multithreaded-job-processing-system/tests/test_queue.py?raw';
import testWorkersPy from '../multithreaded-job-processing-system/tests/test_workers.py?raw';
import testSyncPy from '../multithreaded-job-processing-system/tests/test_synchronization.py?raw';
import testPerfPy from '../multithreaded-job-processing-system/tests/test_performance.py?raw';

interface ProjectFile {
  path: string;
  group: string;
  content: string;
}

const PROJECT_FILES: ProjectFile[] = [
  { path: 'app.py', group: 'Application', content: appPy },
  { path: 'config.py', group: 'Application', content: configPy },
  { path: 'requirements.txt', group: 'Application', content: requirementsTxt },
  { path: '.streamlit/config.toml', group: 'Application', content: streamlitConfig },
  { path: 'core/__init__.py', group: 'Core Backend', content: coreInitPy },
  { path: 'core/job.py', group: 'Core Backend', content: jobPy },
  { path: 'core/job_queue.py', group: 'Core Backend', content: jobQueuePy },
  { path: 'core/worker.py', group: 'Core Backend', content: workerPy },
  { path: 'core/worker_manager.py', group: 'Core Backend', content: workerManagerPy },
  { path: 'core/synchronization.py', group: 'Core Backend', content: syncPy },
  { path: 'execution/__init__.py', group: 'Execution & Performance', content: execInitPy },
  { path: 'execution/single_thread.py', group: 'Execution & Performance', content: singleThreadPy },
  { path: 'execution/multi_thread.py', group: 'Execution & Performance', content: multiThreadPy },
  { path: 'execution/performance.py', group: 'Execution & Performance', content: performancePy },
  { path: 'tests/test_jobs.py', group: 'Pytest Suite', content: testJobsPy },
  { path: 'tests/test_queue.py', group: 'Pytest Suite', content: testQueuePy },
  { path: 'tests/test_workers.py', group: 'Pytest Suite', content: testWorkersPy },
  { path: 'tests/test_synchronization.py', group: 'Pytest Suite', content: testSyncPy },
  { path: 'tests/test_performance.py', group: 'Pytest Suite', content: testPerfPy },
  { path: 'data/sample_jobs.csv', group: 'Data & Logs', content: sampleCsv },
  { path: 'logs/execution.log', group: 'Data & Logs', content: executionLog },
  { path: 'README.md', group: 'Documentation', content: readmeMd },
  { path: 'report/capstone_report.md', group: 'Documentation', content: reportMd },
];

const SCREENSHOTS = [
  {
    title: 'System Dashboard & Synchronization Telemetry',
    file: 'screenshots/01_dashboard.jpg',
    src: '/src/assets/images/streamlit_dashboard_overview_1795857309565.jpg',
  },
  {
    title: 'Worker Threads & Semaphore Resource Monitor',
    file: 'screenshots/02_worker_threads.jpg',
    src: '/src/assets/images/streamlit_workers_execution_1795857312546.jpg',
  },
  {
    title: 'Performance Comparison & Plotly Visualizations',
    file: 'screenshots/03_performance_comparison.jpg',
    src: '/src/assets/images/streamlit_performance_charts_1795857312611.jpg',
  },
];

const GROUPS = Array.from(new Set(PROJECT_FILES.map((f) => f.group)));

type TabId = 'overview' | 'code' | 'screenshots';

export default function App() {
  const [activeTab, setActiveTab] = useState<TabId>('overview');
  const [selectedPath, setSelectedPath] = useState<string>('app.py');
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const selectedFile = PROJECT_FILES.find((f) => f.path === selectedPath) ?? PROJECT_FILES[0];

  const copyText = (key: string, text: string) => {
    navigator.clipboard?.writeText(text);
    setCopiedKey(key);
    window.setTimeout(() => setCopiedKey(null), 1800);
  };

  const windowsCommands = `cd multithreaded-job-processing-system
pip install -r requirements.txt
pytest -v
streamlit run app.py`;

  return (
    <div className="min-h-screen bg-[#0B1120] text-[#F1F5F9]">
      {/* Top Header */}
      <header className="border-b border-[#1F304D] bg-[#111B2E]">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-6 py-4">
          <div>
            <div className="flex items-center gap-2.5">
              <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-[#06B6D4]/40 bg-[#06B6D4]/15 text-[#22D3EE]">
                <FolderTree className="h-4 w-4" />
              </span>
              <h1 className="text-lg font-semibold tracking-tight text-slate-100">
                Multithreaded Job Processing System
              </h1>
            </div>
            <p className="mt-1 text-xs text-slate-400">
              Pure Python 3.11+ &amp; Streamlit OS Capstone Deliverable Viewer — Source located in{' '}
              <code className="rounded bg-[#0B1120] px-1.5 py-0.5 text-[#22D3EE]">
                multithreaded-job-processing-system/
              </code>
            </p>
          </div>

          <nav className="flex items-center gap-2">
            {(
              [
                { id: 'overview', label: 'Deliverables & Benchmark', icon: Activity },
                { id: 'code', label: 'Python Source Explorer', icon: Code2 },
                { id: 'screenshots', label: 'Streamlit Screenshots', icon: ImageIcon },
              ] as const
            ).map((tab) => {
              const Icon = tab.icon;
              const active = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`inline-flex items-center gap-2 rounded-lg border px-3.5 py-2 text-xs font-medium transition ${
                    active
                      ? 'border-[#06B6D4] bg-[#06B6D4]/15 text-[#22D3EE]'
                      : 'border-[#1F304D] bg-[#0B1120] text-slate-300 hover:border-[#3B82F6]/60 hover:text-white'
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {tab.label}
                </button>
              );
            })}
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-6 py-6">
        {activeTab === 'overview' && (
          <div className="space-y-6">
            {/* Measured Benchmark Metrics */}
            <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
              {[
                { label: 'Single-Threaded (24 Jobs)', value: '29.601 s', sub: '1 Worker • FIFO Order' },
                { label: 'Multithreaded (4 Workers)', value: '7.768 s', sub: '4 Semaphore Slots' },
                { label: 'Measured Speedup', value: '3.81x', sub: '21.833 s Time Saved' },
                { label: 'Performance Gain', value: '73.76%', sub: 'Verified on Python 3.11' },
                { label: 'Pytest Suite', value: '31 / 31', sub: 'Zero Race Conditions' },
              ].map((kpi) => (
                <div
                  key={kpi.label}
                  className="rounded-xl border border-[#1F304D] bg-[#111B2E] p-4"
                >
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-400">
                    {kpi.label}
                  </div>
                  <div className="mt-1.5 text-2xl font-bold text-white">{kpi.value}</div>
                  <div className="mt-1 text-xs text-[#22D3EE]">{kpi.sub}</div>
                </div>
              ))}
            </section>

            {/* Run on Windows + Stack Compliance */}
            <section className="grid grid-cols-1 gap-6 lg:grid-cols-2">
              <div className="rounded-xl border border-[#1F304D] bg-[#111B2E] p-5">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <Terminal className="h-4 w-4 text-[#22D3EE]" />
                    <h2 className="text-sm font-semibold text-white">
                      Run Locally on Windows (Python + Streamlit)
                    </h2>
                  </div>
                  <button
                    onClick={() => copyText('win-cmd', windowsCommands)}
                    className="inline-flex items-center gap-1.5 rounded-md border border-[#1F304D] bg-[#0B1120] px-2.5 py-1 text-xs text-slate-300 hover:border-[#06B6D4] hover:text-white"
                  >
                    {copiedKey === 'win-cmd' ? (
                      <>
                        <Check className="h-3.5 w-3.5 text-emerald-400" /> Copied
                      </>
                    ) : (
                      <>
                        <Copy className="h-3.5 w-3.5" /> Copy Commands
                      </>
                    )}
                  </button>
                </div>
                <pre className="mt-3 overflow-x-auto rounded-lg border border-[#1F304D] bg-[#0B1120] p-4 font-mono text-xs leading-6 text-[#22D3EE]">
                  {windowsCommands}
                </pre>
                <p className="mt-3 text-xs leading-relaxed text-slate-400">
                  The entire capstone application inside{' '}
                  <code className="text-slate-200">multithreaded-job-processing-system/</code> uses
                  exclusively Python 3.11+, Streamlit, <code className="text-slate-200">threading</code>,{' '}
                  <code className="text-slate-200">queue.Queue</code>,{' '}
                  <code className="text-slate-200">threading.Lock</code>,{' '}
                  <code className="text-slate-200">threading.Semaphore</code>, Pandas, Plotly, and Pytest.
                </p>
              </div>

              <div className="rounded-xl border border-[#1F304D] bg-[#111B2E] p-5">
                <h2 className="text-sm font-semibold text-white">Verified Capstone Deliverables</h2>
                <div className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-2">
                  {[
                    '7-Page Streamlit Dashboard (app.py)',
                    'Dark Navy Theme (.streamlit/config.toml)',
                    'Job & CSV Validator (core/job.py)',
                    'Shared Queue (core/job_queue.py)',
                    'Worker Pool (core/worker*.py)',
                    'Mutex & Semaphore (core/synchronization.py)',
                    'Single & Multi Executors (execution/)',
                    'Performance Analyzer + GIL Note',
                    '24-Job Dataset (data/sample_jobs.csv)',
                    '402-Line Trace (logs/execution.log)',
                    '31 Passing Tests (tests/test_*.py)',
                    'README.md + 12-Section Capstone Report',
                  ].map((item) => (
                    <div
                      key={item}
                      className="flex items-center gap-2 rounded-lg border border-[#1F304D]/80 bg-[#0B1120] px-3 py-2 text-xs text-slate-200"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                      <span>{item}</span>
                    </div>
                  ))}
                </div>
              </div>
            </section>

            {/* Quick File Jump */}
            <section className="rounded-xl border border-[#1F304D] bg-[#111B2E] p-5">
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-semibold text-white">
                  Project Directory ({PROJECT_FILES.length} Source &amp; Documentation Files + 3 Screenshots)
                </h2>
                <button
                  onClick={() => setActiveTab('code')}
                  className="text-xs font-medium text-[#22D3EE] hover:underline"
                >
                  Open Full Code Explorer →
                </button>
              </div>
              <div className="mt-4 grid grid-cols-1 gap-4 md:grid-cols-3">
                {GROUPS.map((group) => (
                  <div
                    key={group}
                    className="rounded-lg border border-[#1F304D] bg-[#0B1120] p-3.5"
                  >
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-[#3B82F6]">
                      {group}
                    </div>
                    <ul className="mt-2 space-y-1">
                      {PROJECT_FILES.filter((f) => f.group === group).map((file) => (
                        <li key={file.path}>
                          <button
                            onClick={() => {
                              setSelectedPath(file.path);
                              setActiveTab('code');
                            }}
                            className="flex w-full items-center gap-2 rounded px-2 py-1 text-left font-mono text-xs text-slate-300 hover:bg-[#111B2E] hover:text-[#22D3EE]"
                          >
                            {file.path.endsWith('.py') ? (
                              <FileCode2 className="h-3.5 w-3.5 shrink-0 text-[#06B6D4]" />
                            ) : (
                              <FileText className="h-3.5 w-3.5 shrink-0 text-slate-400" />
                            )}
                            <span className="truncate">{file.path}</span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  </div>
                ))}
              </div>
            </section>
          </div>
        )}

        {activeTab === 'code' && (
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-[270px_1fr]">
            {/* File Sidebar */}
            <aside className="rounded-xl border border-[#1F304D] bg-[#111B2E] p-3.5">
              <div className="mb-3 px-2 text-xs font-semibold uppercase tracking-wider text-slate-400">
                multithreaded-job-processing-system/
              </div>
              <div className="space-y-4">
                {GROUPS.map((group) => (
                  <div key={group}>
                    <div className="px-2 text-[10px] font-semibold uppercase tracking-wider text-[#3B82F6]">
                      {group}
                    </div>
                    <div className="mt-1 space-y-0.5">
                      {PROJECT_FILES.filter((f) => f.group === group).map((file) => {
                        const isSelected = file.path === selectedFile.path;
                        return (
                          <button
                            key={file.path}
                            onClick={() => setSelectedPath(file.path)}
                            className={`flex w-full items-center gap-2 rounded-md px-2 py-1.5 text-left font-mono text-xs transition ${
                              isSelected
                                ? 'bg-[#06B6D4]/15 text-[#22D3EE]'
                                : 'text-slate-300 hover:bg-[#0B1120] hover:text-white'
                            }`}
                          >
                            <FileCode2 className="h-3.5 w-3.5 shrink-0 opacity-75" />
                            <span className="truncate">{file.path}</span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ))}
              </div>
            </aside>

            {/* File Content Viewer */}
            <section className="flex min-w-0 flex-col overflow-hidden rounded-xl border border-[#1F304D] bg-[#111B2E]">
              <div className="flex items-center justify-between border-b border-[#1F304D] px-4 py-3">
                <div className="font-mono text-xs font-semibold text-[#22D3EE]">
                  multithreaded-job-processing-system/{selectedFile.path}
                </div>
                <button
                  onClick={() => copyText(selectedFile.path, selectedFile.content)}
                  className="inline-flex items-center gap-1.5 rounded-md border border-[#1F304D] bg-[#0B1120] px-2.5 py-1 text-xs text-slate-300 hover:border-[#06B6D4] hover:text-white"
                >
                  {copiedKey === selectedFile.path ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-emerald-400" /> Copied
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5" /> Copy File
                    </>
                  )}
                </button>
              </div>
              <pre className="max-h-[72vh] overflow-auto bg-[#0B1120] p-4 font-mono text-xs leading-relaxed text-slate-200">
                <code>{selectedFile.content}</code>
              </pre>
            </section>
          </div>
        )}

        {activeTab === 'screenshots' && (
          <div className="space-y-6">
            {SCREENSHOTS.map((shot) => (
              <div
                key={shot.file}
                className="overflow-hidden rounded-xl border border-[#1F304D] bg-[#111B2E]"
              >
                <div className="flex items-center justify-between border-b border-[#1F304D] px-5 py-3">
                  <h2 className="text-sm font-semibold text-white">{shot.title}</h2>
                  <code className="rounded bg-[#0B1120] px-2 py-0.5 font-mono text-xs text-[#22D3EE]">
                    multithreaded-job-processing-system/{shot.file}
                  </code>
                </div>
                <div className="bg-[#0B1120] p-4">
                  <img
                    src={shot.src}
                    alt={shot.title}
                    className="w-full rounded-lg border border-[#1F304D]"
                  />
                </div>
              </div>
            ))}
          </div>
        )}
      </main>
    </div>
  );
}
