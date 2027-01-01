import React, { useState, useEffect, useCallback } from 'react';
import { API_BASE, apiGet, apiPost } from '../api';
import { LoadingState, ErrorState } from '../components/common';

async function apiFetch(path, opts = {}) {
  const r = await fetch(`${API_BASE}${path}`, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || `Request failed (${r.status})`);
  return data;
}

export default function CasesPage({ cases, currentUser = 'investigator', onCasesChange, onViewTimeline, onViewAudit }) {
  const [loading, setLoading]       = useState(false);
  const [error, setError]           = useState('');
  const [newName, setNewName]       = useState('');
  const [creating, setCreating]     = useState(false);
  const [expandedId, setExpandedId] = useState(null);
  const [caseDetails, setCaseDetails] = useState({});
  const [editingId, setEditingId]   = useState(null);
  const [editName, setEditName]     = useState('');
  const [busy, setBusy]             = useState({});  // { [caseId]: true } for in-flight actions

  const setBusyFor = (id, val) => setBusy(b => ({ ...b, [id]: val }));

  const refresh = useCallback(async () => {
    setLoading(true); setError('');
    try {
      const d = await apiGet('/cases');
      onCasesChange(d.cases || []);
    } catch (e) { setError(e.message); }
    finally { setLoading(false); }
  }, [onCasesChange]);

  useEffect(() => { refresh(); }, [refresh]);

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!newName.trim()) return;
    setCreating(true);
    try {
      await apiPost('/cases', { name: newName.trim(), created_by: currentUser });
      setNewName('');
      await refresh();
    } catch (err) { alert(err.message); }
    finally { setCreating(false); }
  };

  const toggleExpand = async (caseId) => {
    if (expandedId === caseId) { setExpandedId(null); return; }
    setExpandedId(caseId);
    if (!caseDetails[caseId]) {
      try {
        const d = await apiGet(`/cases/${caseId}`);
        setCaseDetails(p => ({ ...p, [caseId]: d }));
      } catch (err) { alert(err.message); }
    }
  };

  const handleRename = async (caseId) => {
    if (!editName.trim()) return;
    setBusyFor(caseId, true);
    try {
      await apiFetch(`/cases/${caseId}`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: editName.trim() }),
      });
      setEditingId(null);
      await refresh();
    } catch (err) { alert(err.message); }
    finally { setBusyFor(caseId, false); }
  };

  const handleClose = async (caseId) => {
    setBusyFor(caseId, true);
    try {
      await apiFetch(`/cases/${caseId}/close`, { method: 'POST' });
      await refresh();
    } catch (err) { alert(err.message); }
    finally { setBusyFor(caseId, false); }
  };

  const handleReopen = async (caseId) => {
    setBusyFor(caseId, true);
    try {
      await apiFetch(`/cases/${caseId}/reopen`, { method: 'POST' });
      await refresh();
    } catch (err) { alert(err.message); }
    finally { setBusyFor(caseId, false); }
  };

  const handleDelete = async (caseId, caseName) => {
    if (!window.confirm(`Delete case "${caseName}"? This cannot be undone.`)) return;
    setBusyFor(caseId, true);
    try {
      await apiFetch(`/cases/${caseId}`, { method: 'DELETE' });
      setExpandedId(null);
      await refresh();
    } catch (err) { alert(err.message); }
    finally { setBusyFor(caseId, false); }
  };

  const handleResetThreshold = async (caseId) => {
    if (!window.confirm('Reset this case\'s match threshold back to τ 0.45?')) return;
    setBusyFor(caseId, true);
    try {
      await apiFetch(`/cases/${caseId}/reset-threshold`, { method: 'POST' });
      await refresh();
    } catch (err) { alert(err.message); }
    finally { setBusyFor(caseId, false); }
  };

  const handleExport = async (caseId) => {
    try {
      const response = await fetch(`${API_BASE}/cases/${caseId}/matches.csv`);
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.detail || `Export failed (${response.status})`);
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `facetrack-case-${caseId}-matches.csv`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (err) {
      alert(err.message);
    }
  };

  if (loading && cases.length === 0) return <LoadingState message="Loading cases…" />;
  if (error && cases.length === 0) return <ErrorState message={error} onRetry={refresh} />;

  return (
    <div className="page-grid">
      <div className="panel">
        <div className="panel-header">
          <div className="panel-title">
            <div className="panel-icon blue">📁</div>
            Investigation Cases
          </div>
          <div className="tag tag-blue">{cases.length} case{cases.length !== 1 ? 's' : ''}</div>
        </div>
        <div className="panel-body">
          <form onSubmit={handleCreate} className="inline-form">
            <input className="field-input" type="text" placeholder="New case name…"
              value={newName} onChange={e => setNewName(e.target.value)} />
            <button className="btn-primary" type="submit" disabled={creating || !newName.trim()}>
              {creating ? 'Creating…' : '＋ Create Case'}
            </button>
          </form>
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <div className="panel-title">
            <div className="panel-icon purple">📋</div>
            All Cases
          </div>
        </div>
        {cases.length === 0 ? (
          <div className="empty-state" style={{ padding: '48px 24px' }}>
            <div className="empty-glyph">📁</div>
            <div className="empty-title">No cases yet</div>
            <div className="empty-sub">Create a case to organize videos and track investigations.</div>
          </div>
        ) : (
          <div className="data-list">
            {cases.map(c => {
              const expanded = expandedId === c.id;
              const detail = caseDetails[c.id];
              const isBusy = busy[c.id];
              const isEditing = editingId === c.id;
              const isClosed = c.status === 'closed';
              const threshold = c.match_threshold ?? 0.45;

              return (
                <div key={c.id} className={`data-row${expanded ? ' expanded' : ''}`}>
                  <button type="button" className="data-row-main" onClick={() => toggleExpand(c.id)}>
                    <div className="data-row-icon">📁</div>
                    <div className="data-row-body">
                      <div className="data-row-title">
                        {c.name}
                        {isClosed
                          ? <span className="tag-closed" style={{ marginLeft: 8 }}>CLOSED</span>
                          : <span className="tag-open"   style={{ marginLeft: 8 }}>OPEN</span>}
                      </div>
                      <div className="data-row-meta">
                        {c.video_count} video{c.video_count !== 1 ? 's' : ''} · Threshold τ {threshold.toFixed(2)}
                      </div>
                    </div>
                    <span className="data-row-chevron">{expanded ? '▾' : '▸'}</span>
                  </button>

                  {expanded && (
                    <div className="data-row-detail fade-in">

                      {/* ── Rename ───────────────────────────────── */}
                      {isEditing ? (
                        <div className="inline-edit" style={{ marginBottom: 12 }}>
                          <input className="field-input" value={editName}
                            onChange={e => setEditName(e.target.value)}
                            onKeyDown={e => e.key === 'Enter' && handleRename(c.id)}
                            autoFocus />
                          <button className="btn-primary" onClick={() => handleRename(c.id)} disabled={isBusy}>Save</button>
                          <button className="btn-ghost" onClick={() => setEditingId(null)}>Cancel</button>
                        </div>
                      ) : null}

                      {/* ── Stats row ────────────────────────────── */}
                      <div className="stats-row" style={{ marginBottom: 12 }}>
                        <div className="stat-chip">Status <span className="stat-val">{c.status || 'open'}</span></div>
                        <div className="stat-chip">Videos <span className="stat-val">{detail?.videos?.length ?? c.video_count}</span></div>
                        <div className="stat-chip">τ <span className="stat-val">{threshold.toFixed(2)}</span></div>
                      </div>

                      {/* ── Videos mini-table ────────────────────── */}
                      {detail?.videos?.length > 0 ? (
                        <table className="timeline-table" style={{ marginBottom: 12 }}>
                          <thead><tr><th>Video</th><th>Status</th><th>Uploaded</th></tr></thead>
                          <tbody>
                            {detail.videos.map(v => (
                              <tr key={v.id}>
                                <td style={{ maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{v.filename}</td>
                                <td><span className={`tag tag-${v.status === 'done' ? 'green' : v.status === 'processing' ? 'amber' : 'muted'}`}>{v.status}</span></td>
                                <td className="mono text-muted">{v.uploaded_at ? new Date(v.uploaded_at).toLocaleDateString() : '—'}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      ) : detail ? (
                        <div className="text-muted" style={{ marginBottom: 12 }}>No videos assigned to this case yet.</div>
                      ) : null}

                      {/* ── Action buttons ───────────────────────── */}
                      <div className="row-actions" style={{ flexWrap: 'wrap', gap: 6 }}>
                        <button className="btn-secondary" onClick={() => onViewTimeline(c.id)}>📊 Timeline</button>
                        <button className="btn-ghost" onClick={() => onViewAudit(c.id)}>📋 Audit Log</button>
                        <button className="btn-ghost" onClick={() => handleExport(c.id)}>⬇ CSV Results</button>
                        <button className="btn-ghost" onClick={() => { setEditingId(c.id); setEditName(c.name); }}>✏️ Rename</button>
                        {isClosed
                          ? <button className="btn-ghost" disabled={isBusy} onClick={() => handleReopen(c.id)}>🔓 Reopen</button>
                          : <button className="btn-ghost" disabled={isBusy} onClick={() => handleClose(c.id)}>🔒 Close</button>
                        }
                        {threshold > 0.45 && (
                          <button className="btn-ghost" disabled={isBusy} onClick={() => handleResetThreshold(c.id)}
                            title="Reset match threshold back to 0.45">
                            ↩ Reset τ
                          </button>
                        )}
                        {c.video_count === 0 && (
                          <button className="btn-danger" style={{ padding: '5px 10px', fontSize: '0.75rem' }}
                            disabled={isBusy} onClick={() => handleDelete(c.id, c.name)}>
                            🗑 Delete
                          </button>
                        )}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
