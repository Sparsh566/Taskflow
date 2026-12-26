import React, { useState, useEffect, useCallback } from 'react';
import {
  ShieldCheck,
  AlertCircle,
  Clock,
  HelpCircle,
  MinusCircle,
  CheckCircle2,
  XCircle,
  FileText,
  Download,
  GitBranch,
  Search,
  RefreshCw,
  Info,
} from 'lucide-react';
import { api } from '../services/api';

const STATE_STYLES = {
  verified: {
    label: 'Verified',
    className: 'bg-emerald-50 text-emerald-700 border-emerald-200',
    Icon: CheckCircle2,
  },
  failed: {
    label: 'Failed',
    className: 'bg-rose-50 text-rose-700 border-rose-200',
    Icon: XCircle,
  },
  pending: {
    label: 'Pending',
    className: 'bg-amber-50 text-amber-700 border-amber-200',
    Icon: Clock,
  },
  unknown: {
    label: 'Unknown',
    className: 'bg-slate-100 text-slate-600 border-slate-200',
    Icon: HelpCircle,
  },
  not_applicable: {
    label: 'N/A',
    className: 'bg-slate-50 text-slate-400 border-slate-200',
    Icon: MinusCircle,
  },
  requires_human_review: {
    label: 'Needs Review',
    className: 'bg-indigo-50 text-indigo-700 border-indigo-200',
    Icon: AlertCircle,
  },
};

function DimensionBadge({ state }) {
  const cfg = STATE_STYLES[state] || STATE_STYLES.unknown;
  const Icon = cfg.Icon;
  return (
    <span
      className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${cfg.className}`}
    >
      <Icon className="w-3 h-3" />
      {cfg.label}
    </span>
  );
}

const DIMENSION_LABELS = {
  evidence_authenticity: 'Evidence Authenticity',
  acceptance_criteria_satisfaction: 'Acceptance Criteria Satisfaction',
  pull_request_relevance: 'Pull Request Relevance',
  required_ci_check_status: 'Required CI Checks',
  required_test_results: 'Required Test Results',
  reviewer_approvals: 'Reviewer Approvals',
  deliverable_completeness: 'Deliverable Completeness',
  evidence_freshness: 'Evidence Freshness',
  security_findings: 'Security Findings',
  missing_or_inconclusive_info: 'Missing / Inconclusive Info',
};

export default function VerificationWorkbench({ tasks = [], currentUser, onRefresh }) {
  const [search, setSearch] = useState('');
  const [selectedTaskId, setSelectedTaskId] = useState(tasks[0]?.id || null);
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(false);
  const [feedback, setFeedback] = useState('');
  const [actionLoading, setActionLoading] = useState(false);
  const [message, setMessage] = useState(null);

  const filteredTasks = tasks.filter((t) =>
    (t.title || '').toLowerCase().includes(search.toLowerCase())
  );

  const activeTask =
    tasks.find((t) => t.id === selectedTaskId) || filteredTasks[0] || null;

  const loadSummary = useCallback(async (taskId) => {
    if (!taskId) {
      setSummary(null);
      return;
    }
    setLoading(true);
    setMessage(null);
    try {
      const data = await api.getVerificationSummary(taskId);
      setSummary(data);
    } catch (err) {
      setSummary(null);
      setMessage({ type: 'error', text: err.message || 'Could not load verification summary.' });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (activeTask?.id) {
      loadSummary(activeTask.id);
    }
  }, [activeTask?.id, loadSummary]);

  const handleDownloadDocument = async (taskId, doc) => {
    setMessage(null);
    try {
      const res = await api.getEvidenceDownloadUrl(taskId, doc.id);
      if (res?.signed_url) {
        window.open(res.signed_url, '_blank', 'noopener,noreferrer');
      } else {
        setMessage({ type: 'error', text: 'Download URL unavailable.' });
      }
    } catch (err) {
      setMessage({ type: 'error', text: `Download failed: ${err.message}` });
    }
  };

  const handleReview = async (verdict) => {
    if (!activeTask) return;
    setActionLoading(true);
    setMessage(null);
    try {
      await api.reviewTask(activeTask.id, {
        verdict,
        feedback_notes: feedback.trim() || null,
      });
      setFeedback('');
      setMessage({
        type: 'success',
        text:
          verdict === 'manager_approved'
            ? 'Task approved and recorded.'
            : 'Changes requested and contributor notified.',
      });
      await loadSummary(activeTask.id);
      if (onRefresh) await onRefresh();
    } catch (err) {
      setMessage({ type: 'error', text: err.message || 'Review submission failed.' });
    } finally {
      setActionLoading(false);
    }
  };

  const canReview =
    currentUser &&
    (currentUser.role === 'admin' || currentUser.role === 'manager') &&
    !(
      currentUser.role === 'manager' &&
      activeTask?.assignees?.some((a) => a.user_id === currentUser.id)
    );

  const evidenceDocs =
    activeTask?.evidence_submissions?.flatMap((ev) => ev.documents || []) || [];

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2">
        <div>
          <h1 className="text-3xl font-black tracking-tight text-slate-900 font-['Outfit']">
            Verification Workbench
          </h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Evidence-first verification across 10 explicit dimensions — human approval required.
          </p>
        </div>
        {summary?.overall_state && (
          <div className="flex items-center gap-2">
            <span className="text-xs font-semibold text-slate-500">Overall State:</span>
            <DimensionBadge state={summary.overall_state} />
          </div>
        )}
      </div>

      {message && (
        <div
          className={`p-3 rounded-xl border text-xs flex items-center gap-2 ${
            message.type === 'success'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-rose-50 border-rose-200 text-rose-700'
          }`}
        >
          {message.type === 'success' ? (
            <CheckCircle2 className="w-4 h-4 shrink-0" />
          ) : (
            <AlertCircle className="w-4 h-4 shrink-0" />
          )}
          <span>{message.text}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Left column: task selector */}
        <div className="lg:col-span-4 rounded-2xl bg-white border border-[#e8e4da] p-4 space-y-3 h-fit">
          <div className="relative">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search tasks..."
              className="w-full pl-8 pr-3 py-2 rounded-xl bg-slate-50 border border-slate-200 text-xs focus:outline-none focus:border-slate-800"
            />
          </div>

          {filteredTasks.length === 0 ? (
            <p className="text-xs text-slate-400 text-center py-8">
              No tasks match your search.
            </p>
          ) : (
            <div className="space-y-1.5 max-h-[60vh] overflow-y-auto pr-1">
              {filteredTasks.map((task) => {
                const isSelected = activeTask?.id === task.id;
                return (
                  <button
                    key={task.id}
                    type="button"
                    onClick={() => setSelectedTaskId(task.id)}
                    className={`w-full text-left p-3 rounded-xl border transition-colors ${
                      isSelected
                        ? 'bg-[#141518] text-white border-[#141518]'
                        : 'bg-slate-50 hover:bg-slate-100 text-slate-800 border-slate-200'
                    }`}
                  >
                    <div className="text-xs font-bold truncate">{task.title}</div>
                    <div
                      className={`text-[10px] mt-1 flex items-center justify-between ${
                        isSelected ? 'text-slate-300' : 'text-slate-500'
                      }`}
                    >
                      <span className="uppercase">{task.status?.replace('_', ' ')}</span>
                      <span>v{task.criteria_version || 1}</span>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {/* Right column: evidence-first workbench */}
        <div className="lg:col-span-8 space-y-4">
          {!activeTask ? (
            <div className="rounded-2xl bg-white border border-[#e8e4da] p-10 text-center text-xs text-slate-400">
              Select a task to inspect its verification evidence.
            </div>
          ) : loading ? (
            <div className="rounded-2xl bg-white border border-[#e8e4da] p-10 flex items-center justify-center gap-2 text-xs text-slate-500">
              <RefreshCw className="w-4 h-4 animate-spin" />
              Evaluating evidence dimensions...
            </div>
          ) : (
            <>
              {/* Task Overview */}
              <div className="rounded-2xl bg-white border border-[#e8e4da] p-5 space-y-3">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <h2 className="text-lg font-black text-slate-900 font-['Outfit']">
                      {activeTask.title}
                    </h2>
                    <p className="text-xs text-slate-600 mt-1">
                      {activeTask.description}
                    </p>
                  </div>
                  <span className="text-[10px] font-bold uppercase px-2 py-1 rounded-full bg-slate-100 text-slate-600 shrink-0">
                    Criteria v{activeTask.criteria_version || 1}
                  </span>
                </div>

                {activeTask.github_link?.branch_name && (
                  <div className="inline-flex items-center gap-1.5 text-[11px] font-mono text-slate-600 bg-slate-50 border border-slate-200 px-2.5 py-1 rounded-lg">
                    <GitBranch className="w-3.5 h-3.5" />
                    {activeTask.github_link.branch_name}
                  </div>
                )}
              </div>

              {/* 10 Verification Dimensions */}
              {summary?.dimensions && (
                <div className="rounded-2xl bg-white border border-[#e8e4da] p-5 space-y-3">
                  <div className="flex items-center gap-2">
                    <ShieldCheck className="w-4 h-4 text-slate-700" />
                    <h3 className="text-sm font-bold text-slate-900">
                      10 Verification Dimensions
                    </h3>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                    {Object.entries(summary.dimensions).map(([key, state]) => (
                      <div
                        key={key}
                        className="flex items-center justify-between gap-2 p-2.5 rounded-xl bg-slate-50 border border-slate-200"
                      >
                        <span className="text-xs font-medium text-slate-700">
                          {DIMENSION_LABELS[key] || key}
                        </span>
                        <DimensionBadge state={state} />
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Real CI Check Summary */}
              {summary?.multi_signals?.ci_summary && (
                <div className="rounded-2xl bg-white border border-[#e8e4da] p-5 space-y-2">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-bold text-slate-900">
                      CI Check Status (Genuine Webhook Data)
                    </h3>
                    <DimensionBadge state={summary.multi_signals.ci_status} />
                  </div>
                  <div className="grid grid-cols-3 gap-2 text-center">
                    <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                      <div className="text-lg font-black text-emerald-700">
                        {summary.multi_signals.ci_summary.checks_passed ?? 0}
                      </div>
                      <div className="text-[10px] text-slate-500">Passed</div>
                    </div>
                    <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                      <div className="text-lg font-black text-rose-700">
                        {summary.multi_signals.ci_summary.checks_failed ?? 0}
                      </div>
                      <div className="text-[10px] text-slate-500">Failed</div>
                    </div>
                    <div className="p-2.5 rounded-xl bg-slate-50 border border-slate-200">
                      <div className="text-lg font-black text-amber-700">
                        {summary.multi_signals.ci_summary.checks_pending ?? 0}
                      </div>
                      <div className="text-[10px] text-slate-500">Pending</div>
                    </div>
                  </div>
                  {summary.multi_signals.ci_summary.note && (
                    <p className="text-[11px] text-slate-500">
                      {summary.multi_signals.ci_summary.note}
                    </p>
                  )}
                </div>
              )}

              {/* Evidence Documents */}
              <div className="rounded-2xl bg-white border border-[#e8e4da] p-5 space-y-3">
                <h3 className="text-sm font-bold text-slate-900">
                  Submitted Evidence Documents
                </h3>
                {evidenceDocs.length === 0 ? (
                  <p className="text-xs text-slate-400">
                    No evidence documents uploaded for this task yet.
                  </p>
                ) : (
                  <div className="space-y-2">
                    {evidenceDocs.map((doc) => (
                      <div
                        key={doc.id}
                        className="flex items-center justify-between gap-3 p-3 rounded-xl bg-slate-50 border border-slate-200"
                      >
                        <div className="flex items-center gap-2.5 overflow-hidden">
                          <FileText className="w-4 h-4 text-slate-500 shrink-0" />
                          <div className="truncate">
                            <div className="text-xs font-semibold text-slate-800 truncate">
                              {doc.title}
                            </div>
                            <div className="text-[10px] text-slate-500 truncate">
                              {doc.sha256_hash
                                ? `Private • SHA-256: ${doc.sha256_hash.slice(0, 16)}...`
                                : doc.file_type}
                            </div>
                          </div>
                        </div>
                        <button
                          type="button"
                          onClick={() => handleDownloadDocument(activeTask.id, doc)}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 text-white text-[11px] font-semibold hover:bg-slate-800 shrink-0"
                        >
                          <Download className="w-3 h-3" />
                          Open
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              {/* AI Advisory (informational only, no fake confidence %) */}
              {summary?.ai_advisory && (
                <div className="rounded-2xl bg-slate-50 border border-slate-200 p-5 space-y-2">
                  <div className="flex items-center gap-2">
                    <Info className="w-4 h-4 text-slate-600" />
                    <h3 className="text-sm font-bold text-slate-900">
                      AI Advisory (Informational)
                    </h3>
                  </div>
                  <p className="text-xs text-slate-700">{summary.ai_advisory.summary}</p>
                  {summary.ai_advisory.cautions?.length > 0 && (
                    <ul className="list-disc pl-5 text-[11px] text-amber-800 space-y-0.5">
                      {summary.ai_advisory.cautions.map((c, idx) => (
                        <li key={idx}>{c}</li>
                      ))}
                    </ul>
                  )}
                  <p className="text-[10px] text-slate-500">
                    {summary.ai_advisory.disclaimer}
                  </p>
                </div>
              )}

              {/* Human-in-the-loop Review Actions */}
              {canReview && (
                <div className="rounded-2xl bg-white border border-[#e8e4da] p-5 space-y-3">
                  <h3 className="text-sm font-bold text-slate-900">
                    Human Review Decision
                  </h3>
                  <textarea
                    rows={2}
                    value={feedback}
                    onChange={(e) => setFeedback(e.target.value)}
                    placeholder="Provide review rationale or requested changes..."
                    className="w-full px-3 py-2 rounded-xl bg-slate-50 border border-slate-200 text-xs focus:outline-none focus:border-slate-800"
                  />
                  <div className="flex justify-end gap-2">
                    <button
                      type="button"
                      disabled={actionLoading}
                      onClick={() => handleReview('manager_rejected')}
                      className="px-4 py-2 rounded-xl border border-rose-200 bg-rose-50 text-rose-700 text-xs font-bold hover:bg-rose-100 disabled:opacity-50"
                    >
                      Request Changes
                    </button>
                    <button
                      type="button"
                      disabled={actionLoading}
                      onClick={() => handleReview('manager_approved')}
                      className="px-4 py-2 rounded-xl bg-emerald-600 text-white text-xs font-bold hover:bg-emerald-700 disabled:opacity-50"
                    >
                      Approve Deliverable
                    </button>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
