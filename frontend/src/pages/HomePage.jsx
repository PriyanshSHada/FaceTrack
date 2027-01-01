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

  const processing = videos.filter(video => video.status === 'processing').length;
  const completed = videos.filter(video => video.status === 'done').length;
  const recentCases = cases.slice(0, 5);

  return (
    <div className="dashboard">
      <section className="dashboard-hero" aria-labelledby="welcome-title">
        <div className="hero-copy">
          <div className="eyebrow"><span className="status-indicator" /> Offline · This PC</div>
          <h1 id="welcome-title">Welcome to FaceTrack</h1>
          <p>From footage to findings, keep your searches and case work together in one local workspace.</p>
          <div className="hero-actions">
            <button className="btn-primary" onClick={() => onNavigate('search')}>Start a face search <span aria-hidden="true">→</span></button>
            <button className="hero-link" onClick={() => onNavigate('cases')}>Explore cases <span aria-hidden="true">↗</span></button>
          </div>
        </div>
        <div className="hero-aside" aria-hidden="true">
          <div className="scan-frame"><span /><span /><span /><span /><div className="scan-mark">◎</div></div>
          <div className="hero-aside-label">YOUR LOCAL WORKSPACE</div>
        </div>
      </section>

      <section className="dashboard-overview" aria-labelledby="overview-title">
        <div className="dashboard-section-heading">
          <div><div className="eyebrow muted">AT A GLANCE</div><h2 id="overview-title">Workspace overview</h2></div>
          <button className="btn-ghost" onClick={() => { setLoading(true); setError(''); setRefreshKey(key => key + 1); }}>↻ Refresh</button>
        </div>
        <div className="dashboard-stats">
          <div className="dashboard-stat"><span className="dashboard-stat-label">Total cases</span><strong>{cases.length}</strong><span>In your workspace</span></div>
          <div className="dashboard-stat"><span className="dashboard-stat-label">Total videos</span><strong>{videoTotal}</strong><span>Added to this PC</span></div>
          <div className="dashboard-stat"><span className="dashboard-stat-label">Processing</span><strong>{processing}</strong><span>In the last 8 videos</span></div>
          <div className="dashboard-stat"><span className="dashboard-stat-label">Completed</span><strong>{completed}</strong><span>In the last 8 videos</span></div>
        </div>
      </section>

      <div className="dashboard-columns">
        <section className="panel dashboard-panel" aria-labelledby="recent-cases-title">
          <div className="dashboard-panel-heading"><div><div className="eyebrow muted">YOUR WORK</div><h2 id="recent-cases-title">Recent cases</h2></div><button className="btn-ghost" onClick={() => onNavigate('cases')}>View all →</button></div>
          {recentCases.length === 0 ? (
            <div className="dashboard-empty"><div className="dashboard-empty-icon">▱</div><h3>No cases yet</h3><p>Create a case to keep your searches organized.</p><button className="btn-secondary" onClick={() => onNavigate('cases')}>Create a case</button></div>
          ) : (
            <div className="dashboard-list">
              {recentCases.map(item => (
                <div key={item.id} className="dashboard-row">
                  <div className="dashboard-row-icon" aria-hidden="true">▱</div>
                  <div className="dashboard-row-copy"><strong>{item.name}</strong><span>{item.video_count || 0} videos · {item.status || 'open'}</span></div>
                  <button className="btn-ghost" onClick={() => onViewTimeline(item.id)} aria-label={`View timeline for ${item.name}`}>Timeline →</button>
                </div>
              ))}
            </div>
          )}
        </section>
        <section className="panel dashboard-panel" aria-labelledby="recent-videos-title">
          <div className="dashboard-panel-heading"><div><div className="eyebrow muted">LATEST ACTIVITY</div><h2 id="recent-videos-title">Recent videos</h2></div><button className="btn-ghost" onClick={() => onNavigate('videos')}>View all →</button></div>
          {videos.length === 0 ? (
            <div className="dashboard-empty"><div className="dashboard-empty-icon">▷</div><h3>No videos yet</h3><p>Add footage to start your first face search.</p><button className="btn-secondary" onClick={() => onNavigate('search')}>Add videos</button></div>
          ) : (
            <div className="dashboard-list">
              {videos.slice(0, 5).map(video => (
                <div key={video.id} className="dashboard-row">
                  <div className="dashboard-row-icon" aria-hidden="true">▷</div>
                  <div className="dashboard-row-copy"><strong title={video.filename}>{video.filename}</strong><span>{video.case_name || 'Unassigned'} · {video.match_count || 0} matches</span></div>
                  <span className={`tag tag-${video.status === 'done' ? 'green' : video.status === 'processing' ? 'amber' : 'muted'}`}>{video.status}</span>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
