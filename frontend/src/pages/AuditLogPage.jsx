import React, { useState, useEffect, useCallback } from 'react';
import { apiGet } from '../api';
import { CaseSelector, LoadingState, ErrorState } from '../components/common';

const ACTION_LABELS = {
  match_confirmed:         'Match confirmed',
  match_rejected:          'Match rejected',
  match_decision_changed:  'Decision changed',
  threshold_adjusted:      'Threshold auto-adjusted',
  threshold_reset:         'Threshold manually reset',
  search_started:          'Search started',
  search_completed:        'Search completed',
  search_interrupted:      'Search interrupted by app shutdown',
  search_cancelled:        'Search cancelled',
  video_uploaded:          'Video uploaded',
  report_exported:         'PDF report exported',
  redacted_report_exported:'Redacted PDF exported',
  case_closed:             'Case closed',
  case_reopened:           'Case reopened',
  bulk_confirmed:          'Bulk confirm — all unverified',
  bulk_rejected:           'Bulk reject — all unverified',
};

function formatAction(action) {
  return ACTION_LABELS[action] || action.replace(/_/g, ' ');
}

function formatMeta(meta) {
  if (!meta) return '';
  try {
    const obj = typeof meta === 'string' ? JSON.parse(meta) : meta;
    return Object.entries(obj).map(([k, v]) => `${k}: ${v}`).join(' · ');
  } catch {
    return String(meta);
  }
}

const LIMIT = 100;

export default function AuditLogPage({ cases, initialCaseId = '' }) {
  const [caseId, setCaseId]   = useState(initialCaseId);
  const [logs, setLogs]       = useState([]);
  const [total, setTotal]     = useState(0);
  const [offset, setOffset]   = useState(0);
  const [loading, setLoading] = useState(false);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError]     = useState('');

  useEffect(() => { setCaseId(initialCaseId); }, [initialCaseId]);

  const loadLogs = useCallback(async (id, off, append = false) => {
    if (!id) return;
    if (append) setLoadingMore(true);
    else setLoading(true);
    setError('');
    try {
      const d = await apiGet(`/cases/${id}/audit-log?limit=${LIMIT}&offset=${off}`);
      const newLogs = d.audit_log || [];
      setLogs(prev => append ? [...prev, ...newLogs] : newLogs);
      setTotal(d.total || 0);
      setOffset(off);
    } catch (e) {
      setError(e.message);
    } finally {
      if (append) setLoadingMore(false);
      else setLoading(false);
    }
  }, []);

  useEffect(() => {
    setLogs([]); setOffset(0); setTotal(0);
    loadLogs(caseId, 0, false);
  }, [caseId, loadLogs]);

  return (
    <div className="page-grid">
      <div className="panel">
        <div className="panel-header">
          <div className="panel-title">
            <div className="panel-icon amber">📋</div>
            Chain of Custody — Audit Log
          </div>
          {total > 0 && <div className="tag tag-amber">{total} entries</div>}
        </div>
        <div className="panel-body">
          <CaseSelector cases={cases} value={caseId} onChange={setCaseId} label="Case" />
          <p className="text-muted" style={{ marginTop: 8 }}>
            Immutable record of all investigator actions for forensic integrity.
          </p>
        </div>
      </div>

      <div className="panel">
        {!caseId ? (
          <div className="empty-state" style={{ padding: '48px 24px' }}>
            <div className="empty-glyph">📋</div>
            <div className="empty-title">Select a case</div>
            <div className="empty-sub">Choose a case to view its audit trail.</div>
          </div>
        ) : loading ? (
          <LoadingState message="Loading audit log…" />
        ) : error ? (
          <ErrorState message={error} />
        ) : logs.length === 0 ? (
          <div className="empty-state" style={{ padding: '48px 24px' }}>
            <div className="empty-glyph">📋</div>
            <div className="empty-title">No audit entries</div>
            <div className="empty-sub">Actions will appear here as investigators work on this case.</div>
          </div>
        ) : (
          <>
            <div className="audit-log">
              {logs.map(log => (
                <div key={log.id} className="audit-entry fade-in">
                  <div className="audit-time mono">{log.timestamp ? new Date(log.timestamp).toLocaleString() : '—'}</div>
                  <div className="audit-body">
                    <div className="audit-action">{formatAction(log.action)}</div>
                    <div className="audit-meta">
                      <span className="tag tag-muted">{log.actor}</span>
                      {log.video_filename && <span className="text-muted">· {log.video_filename}</span>}
                    </div>
                    {log.metadata && <div className="audit-detail text-muted">{formatMeta(log.metadata)}</div>}
                  </div>
                </div>
              ))}
            </div>
            {logs.length < total && (
              <div style={{ padding: '12px 16px', textAlign: 'center', borderTop: '1px solid var(--border-faint)' }}>
                <button className="btn-secondary"
                  onClick={() => loadLogs(caseId, offset + LIMIT, true)}
                  disabled={loadingMore}>
                  {loadingMore ? 'Loading…' : `Load more (${total - logs.length} remaining)`}
                </button>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
