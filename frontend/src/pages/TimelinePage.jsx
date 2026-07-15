import React, { useState, useEffect } from 'react';
import { apiGet, formatTime, mediaUrl, tagForConf } from '../api';
import { CaseSelector, LoadingState, ErrorState } from '../components/common';

export default function TimelinePage({ cases, initialCaseId = '' }) {
  const [caseId, setCaseId] = useState(initialCaseId);
  const [data, setData] = useState({ note: '', matches: [] });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => { setCaseId(initialCaseId); }, [initialCaseId]);

  useEffect(() => {
    if (!caseId) { setData({ note: '', matches: [] }); return; }
    let cancelled = false;
    (async () => {
      setLoading(true); setError('');
      try {
        const d = await apiGet(`/cases/${caseId}/timeline`);
        if (!cancelled) setData(d);
      } catch (e) {
        if (!cancelled) setError(e.message);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => { cancelled = true; };
  }, [caseId]);

  return (
    <div className="page-grid">
      <div className="panel">
        <div className="panel-header">
          <div className="panel-title">
            <div className="panel-icon purple">📊</div>
            Multi-Camera Timeline
          </div>
        </div>
        <div className="panel-body">
          <CaseSelector cases={cases} value={caseId} onChange={setCaseId}
            label="Case" />
          <p className="text-muted" style={{ marginTop: 8 }}>
            Shows confirmed matches across all videos in the selected case, sorted by in-video timestamp.
          </p>
        </div>
      </div>

      <div className="panel">
        {!caseId ? (
          <div className="empty-state" style={{ padding: '48px 24px' }}>
            <div className="empty-glyph">📊</div>
            <div className="empty-title">Select a case</div>
            <div className="empty-sub">Choose a case above to view its cross-camera timeline.</div>
          </div>
        ) : loading ? (
          <LoadingState message="Loading timeline…" />
        ) : error ? (
          <ErrorState message={error} />
        ) : (
          <>
            {data.note && (
              <div style={{ padding: '12px 16px 0' }}>
                <div className="alert alert-warn">{data.note}</div>
              </div>
            )}
            <table className="timeline-table data-table">
              <thead>
                <tr>
                  <th>Camera / Video</th>
                  <th>Timestamp</th>
                  <th>Confidence</th>
                  <th>Verified By</th>
                  <th>Thumb</th>
                </tr>
              </thead>
              <tbody>
                {data.matches.length === 0 ? (
                  <tr><td colSpan="5" className="timeline-empty">No confirmed matches in this case yet.</td></tr>
                ) : data.matches.map((m, i) => (
                  <tr key={m.id ?? i}>
                    <td style={{ maxWidth: 180, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', color: 'var(--text-secondary)' }}>
                      {m.video_filename}
                    </td>
                    <td className="mono">{formatTime(m.frame_timestamp)}</td>
                    <td>
                      <span className={`tag tag-${tagForConf(m.confidence_pct)}`}>{m.confidence_pct}%</span>
                    </td>
                    <td className="text-muted">{m.verified_by || '—'}</td>
                    <td>
                      <img src={mediaUrl(m.thumbnail_url)} alt=""
                        style={{ height: 36, borderRadius: 4, border: '1px solid var(--border)' }} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </div>
    </div>
  );
}
