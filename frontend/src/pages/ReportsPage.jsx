import React, { useState, useEffect } from 'react';
import { API_BASE, apiGet } from '../api';
import { CaseSelector, DropZone } from '../components/common';

export default function ReportsPage({ cases }) {
  const [videos, setVideos] = useState([]);
  const [selectedVideo, setSelectedVideo] = useState('');
  const [filterCase, setFilterCase] = useState('');
  const [verifyResult, setVerifyResult] = useState(null);
  const [verifying, setVerifying] = useState(false);

  useEffect(() => {
    apiGet('/videos').then(d => setVideos(d.videos || [])).catch(() => {});
  }, []);

  const doneVideos = videos.filter(v => {
    if (v.status !== 'done') return false;
    if (filterCase && String(v.case_id) !== filterCase) return false;
    return true;
  });

  const handleVerify = async (file) => {
    if (!file) return;
    setVerifying(true); setVerifyResult(null);
    try {
      const form = new FormData();
      form.append('file', file);
      const r = await fetch(`${API_BASE}/reports/verify`, { method: 'POST', body: form });
      const d = await r.json();
      setVerifyResult(d);
    } catch (e) {
      setVerifyResult({ verified: false, reason: e.message });
    } finally {
      setVerifying(false);
    }
  };

  return (
    <div className="page-grid">
      <div className="panel">
        <div className="panel-header">
          <div className="panel-title">
            <div className="panel-icon blue">📄</div>
            Export PDF Reports
          </div>
        </div>
        <div className="panel-body">
          <CaseSelector cases={cases} value={filterCase} onChange={v => { setFilterCase(v); setSelectedVideo(''); }}
            label="Filter by case (optional)" />
          <div className="field" style={{ marginTop: 12 }}>
            <label className="field-label">Completed Video</label>
            <select className="field-input" value={selectedVideo} onChange={e => setSelectedVideo(e.target.value)}>
              <option value="">— Select a video —</option>
              {doneVideos.map(v => (
                <option key={v.id} value={v.id}>{v.filename}{v.case_name ? ` (${v.case_name})` : ''}</option>
              ))}
            </select>
          </div>
          <div className="row-actions" style={{ marginTop: 16 }}>
            <button className="btn-pdf" disabled={!selectedVideo}
              onClick={() => window.open(`${API_BASE}/videos/${selectedVideo}/report`, '_blank')}>
              📄 Full Report
            </button>
            <button className="btn-secondary" disabled={!selectedVideo}
              onClick={() => window.open(`${API_BASE}/videos/${selectedVideo}/report?redacted=true`, '_blank')}>
              🔒 Redacted Report
            </button>
          </div>
          <p className="text-muted" style={{ marginTop: 12 }}>
            Full reports include all match thumbnails. Redacted reports blur bystander faces and include only confirmed matches.
          </p>
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <div className="panel-title">
            <div className="panel-icon green">🔐</div>
            Verify Report Integrity
          </div>
        </div>
        <div className="panel-body">
          <p className="text-muted" style={{ marginBottom: 16 }}>
            Upload a FaceTrack PDF to verify its HMAC-SHA256 signature and detect tampering.
          </p>
          <DropZone accept="application/pdf,.pdf" onFile={handleVerify} selectedName={null}
            icon="📄" title="Drop PDF report here" subtitle="Or click to browse"
            disabled={verifying} />
          {verifying && <div className="text-muted" style={{ marginTop: 12, textAlign: 'center' }}>Verifying signature…</div>}
          {verifyResult && (
            <div className={`alert ${verifyResult.verified ? 'alert-success' : 'alert-error'}`} style={{ marginTop: 16 }}>
              {verifyResult.verified
                ? '✓ Signature valid — report has not been tampered with.'
                : `✗ Verification failed: ${verifyResult.reason || 'Unknown error'}`}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
