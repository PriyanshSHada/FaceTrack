import React, { useEffect, useState } from 'react';
import { apiGet } from '../api';
import { ErrorState, LoadingState } from '../components/common';

export default function HomePage({ cases, onNavigate, onViewTimeline }) {
  const [videos, setVideos] = useState([]);
  const [videoTotal, setVideoTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    let cancelled = false;
    apiGet('/videos?limit=8')
      .then(data => {
        if (!cancelled) {
          setVideos(data.videos || []);
          setVideoTotal(data.total || 0);
        }
      })
      .catch(err => { if (!cancelled) setError(err.message); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [refreshKey]);

  if (loading) return <LoadingState message="Loading your workspace…" />;
  if (error) return <ErrorState message={error} onRetry={() => {
    setLoading(true);
    setError('');
    setRefreshKey(key => key + 1);
  }} />;

  const processing = videos.filter(video => video.status === 'processing');
  const needsReview = videos.filter(video => video.status === 'done').length;
  const recentCases = cases.slice(0, 5);

  return (
    <div className="page-grid">
      <div className="panel">
        <div className="panel-header">
          <div className="panel-title">
            <div className="panel-icon blue">⌂</div>
            Local workspace
          </div>
          <div className="tag tag-muted">Offline · This PC</div>
        </div>
        <div className="panel-body">
          <h2 style={{ margin: '0 0 6px', color: 'var(--text-primary)' }}>Welcome to FaceTrack</h2>
          <div className="text-muted">Search local video files, review matches, and manage case results from this computer.</div>
          <button className="btn-primary" style={{ marginTop: 16 }} onClick={() => onNavigate('search')}>
            🔍 Start a face search
          </button>
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <div className="panel-title">
            <div className="panel-icon purple">▦</div>
            PC Activity
          </div>
          <button className="btn-ghost" onClick={() => {
            setLoading(true);
            setRefreshKey(key => key + 1);
          }}>↻ Refresh</button>
          <button className="btn-ghost" onClick={() => onNavigate('videos')}>All videos →</button>
        </div>
        <div className="panel-body">
          <div className="stats-row">
            <div className="stat-chip">Cases <span className="stat-val">{cases.length}</span></div>
            <div className="stat-chip">Videos <span className="stat-val">{videoTotal}</span></div>
            <div className="stat-chip amber">Processing <span className="stat-val">{processing.length}</span></div>
            <div className="stat-chip green">Ready to review <span className="stat-val">{needsReview}</span></div>
          </div>
          {processing.length > 0 && (
            <div style={{ marginTop: 16, display: 'grid', gap: 8 }}>
              {processing.map(video => (
                <div key={video.id} className="case-meta">
                  <div className="case-meta-icon">⚡</div>
                  <div className="case-meta-info" style={{ minWidth: 0 }}>
                    <div className="case-meta-name" title={video.filename}>{video.filename}</div>
                    <div className="case-meta-label">{video.case_name || 'Unassigned'} · Search running</div>
                  </div>
                  <span className="tag tag-amber">Processing</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <div className="panel-title">
            <div className="panel-icon blue">📁</div>
            Recent Cases
          </div>
          <button className="btn-ghost" onClick={() => onNavigate('cases')}>Manage cases →</button>
        </div>
        {recentCases.length === 0 ? (
          <div className="empty-state" style={{ padding: '28px 24px' }}>
            <div className="empty-title">No cases yet</div>
            <div className="empty-sub">Create a case to organize video searches.</div>
          </div>
        ) : (
          <div className="data-list">
            {recentCases.map(item => (
              <div key={item.id} className="data-row">
                <div className="data-row-main">
                  <div className="data-row-icon">📁</div>
                  <div className="data-row-body">
                    <div className="data-row-title">{item.name}</div>
                    <div className="data-row-meta">{item.video_count || 0} videos · {item.status || 'open'}</div>
                  </div>
                  <button className="btn-secondary" onClick={() => onViewTimeline(item.id)}>Timeline</button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="panel">
        <div className="panel-header">
          <div className="panel-title">
            <div className="panel-icon green">🎬</div>
            Recent Videos
          </div>
        </div>
        {videos.length === 0 ? (
          <div className="empty-state" style={{ padding: '28px 24px' }}>
            <div className="empty-title">No videos yet</div>
            <div className="empty-sub">Start a search to add videos to this PC.</div>
          </div>
        ) : (
          <div className="data-list">
            {videos.slice(0, 5).map(video => (
              <div key={video.id} className="data-row">
                <div className="data-row-main">
                  <div className="data-row-icon">🎞️</div>
                  <div className="data-row-body">
                    <div className="data-row-title" title={video.filename}>{video.filename}</div>
                    <div className="data-row-meta">{video.case_name || 'Unassigned'} · {video.match_count || 0} matches</div>
                  </div>
                  <span className={`tag tag-${video.status === 'done' ? 'green' : video.status === 'processing' ? 'amber' : 'muted'}`}>
                    {video.status}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
