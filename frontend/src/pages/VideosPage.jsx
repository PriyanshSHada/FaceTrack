import React, { useState, useEffect, useCallback } from 'react';
import { API_BASE, apiGet } from '../api';
import { LoadingState, ErrorState } from '../components/common';

const STATUS_TAG = {
  done: 'green',
  processing: 'amber',
  failed: 'red',
  cancelled: 'amber',
  uploaded: 'blue',
  pending: 'muted',
};

async function apiFetch(path, opts = {}) {
  const r = await fetch(`${API_BASE}${path}`, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || `Request failed (${r.status})`);
  return data;
}

export default function VideosPage() {
  const [videos, setVideos]   = useState([]);
  const [total, setTotal]     = useState(0);
  const [offset, setOffset]   = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError]     = useState('');
  const [filter, setFilter]   = useState('all');
  const [deleting, setDeleting] = useState({});
  const LIMIT = 50;

  const refresh = useCallback(async (off = 0) => {
    setLoading(true); setError('');
    try {
      const d = await apiGet(`/videos?limit=${LIMIT}&offset=${off}`);
      if (off === 0) {
        setVideos(d.videos || []);
      } else {
        setVideos(prev => [...prev, ...(d.videos || [])]);
      }
      setTotal(d.total || 0);
      setOffset(off);
    } catch (e) { setError(e.message); }
    finally { setLoading(false); }
  }, []);

  useEffect(() => { refresh(0); }, [refresh]);

  const handleDelete = async (v) => {
    if (!window.confirm(
      `Delete video "${v.filename}"?\n\nThis will permanently remove the video file and all ${v.match_count ?? 0} match thumbnails.`
    )) return;
    setDeleting(d => ({ ...d, [v.id]: true }));
    try {
      await apiFetch(`/videos/${v.id}`, { method: 'DELETE' });
      setVideos(prev => prev.filter(x => x.id !== v.id));
      setTotal(t => t - 1);
    } catch (err) { alert(err.message); }
    finally { setDeleting(d => ({ ...d, [v.id]: false })); }
  };

  const filtered = filter === 'all' ? videos : videos.filter(v => v.status === filter);
  const statuses = ['all', ...new Set(videos.map(v => v.status))];

  if (loading && videos.length === 0) return <LoadingState message="Loading videos…" />;
  if (error && videos.length === 0) return <ErrorState message={error} onRetry={() => refresh(0)} />;

  return (
    <div className="page-grid">
      <div className="panel">
        <div className="panel-header">
          <div className="panel-title">
            <div className="panel-icon green">🎬</div>
            Video Library
          </div>
          <div className="tag tag-blue">{total} total</div>
        </div>
        <div className="panel-body" style={{ paddingBottom: 0 }}>
          <div className="filter-row">
            {statuses.map(s => (
              <button key={s} type="button"
                className={`filter-chip${filter === s ? ' active' : ''}`}
                onClick={() => setFilter(s)}>
                {s === 'all' ? 'All' : s}
              </button>
            ))}
          </div>
        </div>
      </div>

      <div className="panel">
        {filtered.length === 0 ? (
          <div className="empty-state" style={{ padding: '48px 24px' }}>
            <div className="empty-glyph">🎬</div>
            <div className="empty-title">No videos found</div>
            <div className="empty-sub">Upload videos from the Face Search workflow to see them here.</div>
          </div>
        ) : (
          <>
            <table className="timeline-table data-table">
              <thead>
                <tr>
                  <th>Filename</th>
                  <th>Case</th>
                  <th>Status</th>
                  <th>Faces</th>
                  <th>Matches</th>
                  <th>Uploaded</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map(v => (
                  <tr key={v.id}>
                    <td style={{ maxWidth: 220, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{v.filename}</td>
                    <td className="text-muted">{v.case_name || 'Unassigned'}</td>
                    <td><span className={`tag tag-${STATUS_TAG[v.status] || 'muted'}`}>{v.status}</span></td>
                    <td className="mono">{v.faces_detected ?? '—'}</td>
                    <td className="mono">{v.match_count ?? '—'}</td>
                    <td className="mono text-muted">{v.uploaded_at ? new Date(v.uploaded_at).toLocaleString() : '—'}</td>
                    <td>
                      <div className="row-actions compact">
                        {v.status === 'done' && (
                          <>
                            <button className="btn-ghost" style={{ fontSize: '0.72rem', padding: '4px 8px' }}
                              onClick={() => window.open(`${API_BASE}/videos/${v.id}/report`, '_blank')}>📄 PDF</button>
                            <button className="btn-ghost" style={{ fontSize: '0.72rem', padding: '4px 8px' }}
                              onClick={() => window.open(`${API_BASE}/videos/${v.id}/report?redacted=true`, '_blank')}>🔒</button>
                          </>
                        )}
                        {v.status !== 'processing' && (
                          <button
                            className="btn-ghost"
                            style={{ fontSize: '0.72rem', padding: '4px 8px', color: 'var(--danger)' }}
                            disabled={deleting[v.id]}
                            onClick={() => handleDelete(v)}
                          >
                            {deleting[v.id] ? '…' : '🗑'}
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {videos.length < total && (
              <div style={{ padding: '12px 16px', textAlign: 'center' }}>
                <button className="btn-secondary" onClick={() => refresh(offset + LIMIT)} disabled={loading}>
                  {loading ? 'Loading…' : `Load more (${total - videos.length} remaining)`}
                </button>
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
