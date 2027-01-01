import React, { useState, useEffect, useRef, useCallback } from 'react';
import { API_BASE, wsUrl, formatTime, confClass, apiGet } from '../api';
import { DropZone, StepWizard } from '../components/common';

export default function FaceSearchPage({ cases, currentUser = 'investigator', onCasesChange, onViewTimeline, onMetaChange }) {
  const [videoFile, setVideoFile] = useState(null);
  const [videoFiles, setVideoFiles] = useState([]);
  const [batchItems, setBatchItems] = useState([]);
  const [batchIndex, setBatchIndex] = useState(0);
  const [status, setStatus] = useState('idle');
  const [cancelling, setCancelling] = useState(false);
  const [videoId, setVideoId] = useState(null);
  const [progress, setProgress] = useState(0);
  const [errorMsg, setErrorMsg] = useState('');
  const [matches, setMatches] = useState([]);
  const [serverVideoName, setServerVideoName] = useState(null);
  const [selectedCaseId, setSelectedCaseId] = useState('');
  const [newCaseName, setNewCaseName] = useState('');
  const [currentCaseName, setCurrentCaseName] = useState('');
  const [currentCaseId, setCurrentCaseId] = useState(null);
  const [caseThreshold, setCaseThreshold] = useState(0.45);
  const [facesDetected, setFacesDetected] = useState(0);
  const [facesRejected, setFacesRejected] = useState(0);
  const [uploadedRefs, setUploadedRefs] = useState([]);
  const [refUploading, setRefUploading] = useState(false);
  const [matchFilter, setMatchFilter] = useState('all'); // 'all'|'unverified'|'confirmed'|'rejected'
  const [bulkBusy, setBulkBusy] = useState(false);

  const videoRef = useRef(null);
  const batchTransitionRef = useRef(-1);
  const batchAutoAdvanceRef = useRef(false);

  const isIdle = ['idle', 'failed', 'cancelled'].includes(status);
  const isActive = !isIdle;
  const step = isIdle ? 1 : status === 'ref_upload' || status === 'uploading' ? 2 : 3;
  const caseIdForTimeline = currentCaseId || (selectedCaseId && selectedCaseId !== 'new' ? selectedCaseId : null);
  const displayCaseName = currentCaseName || (selectedCaseId === 'new' ? newCaseName : 'Legacy / Unassigned');

  const phaseLabel =
    progress === 0 ? 'Initializing…' :
    progress < 30 ? 'Extracting Frames' :
    progress < 70 ? 'Running Face Detection' :
    progress < 95 ? 'Matching References' : 'Finalizing';

  const finishSearch = useCallback((d) => {
    setStatus('done');
    setCurrentCaseName(d.case_name || '');
    if (d.case_match_threshold !== undefined) setCaseThreshold(d.case_match_threshold);
    setFacesDetected(d.faces_detected || 0);
    setFacesRejected(d.faces_rejected || 0);
  }, []);

  const fetchMatches = useCallback(async (vid) => {
    try {
      const d = await apiGet(`/videos/${vid}/matches`);
      setMatches(d.matches || []);
    } catch { /* polling fallback */ }
  }, []);

  useEffect(() => {
    let iId, ws;
    const poll = () => {
      if (iId) return;
      iId = setInterval(async () => {
        try {
          const d = await apiGet(`/videos/${videoId}/status`);
          if (d.status === 'processing') { setProgress(d.progress_pct); fetchMatches(videoId); }
          else if (d.status === 'done') {
            if (iId) clearInterval(iId);
            finishSearch(d);
            fetchMatches(videoId);
          }
          else if (d.status === 'failed') {
            if (iId) clearInterval(iId);
            batchAutoAdvanceRef.current = true;
            setBatchItems(current => current.map((item, i) =>
              i === batchIndex ? { ...item, status: 'failed', error: d.error_message || 'Processing failed' } : item
            ));
            setStatus('failed');
            setErrorMsg(d.error_message || 'Processing failed');
          }
          else if (d.status === 'cancelled') {
            if (iId) clearInterval(iId);
            batchAutoAdvanceRef.current = false;
            setBatchItems(current => current.map((item, i) =>
              i === batchIndex ? { ...item, status: 'cancelled' } : item
            ));
            setStatus('cancelled');
          }
        } catch { /* retry on next tick */ }
      }, 2500);
    };
    if (status === 'processing' && videoId) {
      poll();
      ws = new WebSocket(wsUrl(`/ws/videos/${videoId}`));
      ws.onmessage = (e) => {
        try {
          const d = JSON.parse(e.data);
          if (d.type === 'progress') setProgress(d.progress_pct);
          else if (d.type === 'match') setMatches(p => [...p, d.match]);
          else if (d.type === 'match_update') setMatches(p => p.map(m => m.id === d.match.id ? d.match : m));
          else if (d.type === 'done') { finishSearch(d); fetchMatches(videoId); }
          else if (d.type === 'failed') {
            batchAutoAdvanceRef.current = true;
            setBatchItems(current => current.map((item, i) =>
              i === batchIndex ? { ...item, status: 'failed', error: d.error_message || 'Processing failed' } : item
            ));
            setStatus('failed');
            setErrorMsg(d.error_message || 'Failed');
          }
          else if (d.type === 'cancelled') {
            batchAutoAdvanceRef.current = false;
            setBatchItems(current => current.map((item, i) =>
              i === batchIndex ? { ...item, status: 'cancelled' } : item
            ));
            setStatus('cancelled');
          }
        } catch { /* ignore malformed */ }
      };
      ws.onerror = ws.onclose = poll;
    }
    return () => { if (iId) clearInterval(iId); if (ws) ws.close(); };
  }, [status, videoId, batchIndex, finishSearch, fetchMatches]);

  const startBatchVideo = useCallback(async (index, items) => {
    const item = items[index];
    batchAutoAdvanceRef.current = true;
    setBatchIndex(index);
    setVideoId(item.videoId);
    setServerVideoName(item.serverVideoName);
    setMatches([]);
    setProgress(0);
    setFacesDetected(0);
    setFacesRejected(0);
    setStatus('uploading');
    setErrorMsg('');
    try {
      const r = await fetch(`${API_BASE}/videos/${item.videoId}/search`, { method: 'POST' });
      const d = await r.json();
      if (!r.ok) throw new Error(d.detail || `Could not start ${item.name}`);
      setBatchItems(current => current.map((entry, i) =>
        i === index ? { ...entry, status: 'processing', error: '' } : entry
      ));
      setStatus('processing');
    } catch (error) {
      setBatchItems(current => current.map((entry, i) =>
        i === index ? { ...entry, status: 'failed', error: error.message } : entry
      ));
      setStatus('failed');
      setErrorMsg(error.message);
    }
  }, []);

  useEffect(() => {
    if (!['done', 'failed'].includes(status) || batchItems.length === 0) return;
    if (status === 'failed' && !batchAutoAdvanceRef.current) return;
    if (batchTransitionRef.current === batchIndex) return;
    batchTransitionRef.current = batchIndex;
    if (status === 'done') {
      setBatchItems(current => current.map((entry, i) =>
        i === batchIndex ? { ...entry, status: 'done', error: '' } : entry
      ));
    }
    if (batchIndex < batchItems.length - 1) {
      startBatchVideo(batchIndex + 1, batchItems);
    }
  }, [status, batchIndex, batchItems, startBatchVideo]);

  const handleVerify = async (matchId, decision) => {
    const r = await fetch(`${API_BASE}/matches/${matchId}/verify`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ status: decision, verified_by: currentUser }),
    });
    if (r.ok) setMatches(m => m.map(x => x.id === matchId ? { ...x, verification_status: decision, isEditing: false } : x));
  };

  const handleAddRef = async (file) => {
    if (!file || !videoId) return;
    setRefUploading(true);
    const localUrl = URL.createObjectURL(file);
    try {
      const form = new FormData();
      form.append('file', file);
      const r = await fetch(`${API_BASE}/videos/${videoId}/reference`, { method: 'POST', body: form });
      const d = await r.json();
      if (!r.ok) { alert(d.detail || 'Failed to upload'); URL.revokeObjectURL(localUrl); return; }
      setUploadedRefs(p => [...p, { referenceId: d.reference_id, filename: file.name, localUrl, file }]);
    } catch (e) { alert('Network error: ' + e.message); URL.revokeObjectURL(localUrl); }
    finally { setRefUploading(false); }
  };

  const handleRemoveRef = async (ref) => {
    const r = await fetch(`${API_BASE}/videos/${videoId}/reference/${ref.referenceId}`, { method: 'DELETE' });
    if (r.ok) { URL.revokeObjectURL(ref.localUrl); setUploadedRefs(p => p.filter(x => x.referenceId !== ref.referenceId)); }
    else alert('Failed to remove reference');
  };

  const handleUploadAndProceed = async () => {
    const files = videoFiles.length ? videoFiles : videoFile ? [videoFile] : [];
    if (files.length === 0) { alert('Select at least one video first.'); return; }
    if (selectedCaseId === 'new' && !newCaseName.trim()) { alert('Enter a name for the new case first.'); return; }
    setStatus('uploading'); setErrorMsg(''); setUploadedRefs([]); setMatches([]);
    setBatchItems([]);
    batchAutoAdvanceRef.current = false;
    batchTransitionRef.current = -1;
    try {
      let finalCaseId = selectedCaseId;
      if (selectedCaseId === 'new' && newCaseName.trim()) {
        const cr = await fetch(`${API_BASE}/cases`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ name: newCaseName, created_by: currentUser }),
        });
        const cd = await cr.json();
        if (!cr.ok) throw new Error(cd.detail || 'Failed to create case');
        finalCaseId = cd.case_id;
        const all = await apiGet('/cases');
        onCasesChange(all.cases || []);
      }
      const uploaded = [];
      for (let i = 0; i < files.length; i += 1) {
        const form = new FormData();
        form.append('file', files[i]);
        if (finalCaseId && finalCaseId !== 'new') form.append('case_id', finalCaseId);
        const vr = await fetch(`${API_BASE}/videos/upload`, { method: 'POST', body: form });
        const vd = await vr.json();
        if (!vr.ok) throw new Error(`${files[i].name}: ${vd.detail || 'Upload failed'}`);
        uploaded.push({
          name: files[i].name,
          videoId: vd.video_id,
          serverVideoName: vd.filename || files[i].name,
          status: 'ready',
        });
      }
      setBatchItems(uploaded);
      setBatchIndex(0);
      setCurrentCaseId(finalCaseId && finalCaseId !== 'new' ? finalCaseId : null);
      setVideoId(uploaded[0].videoId);
      setServerVideoName(uploaded[0].serverVideoName);
      setStatus('ref_upload');
    } catch (e) { setStatus('failed'); setErrorMsg(e.message); }
  };

  const handleStartSearch = async () => {
    if (uploadedRefs.length === 0) { alert('Upload at least one reference photo.'); return; }
    try {
      for (const item of batchItems.slice(1)) {
        for (const reference of uploadedRefs) {
          const form = new FormData();
          form.append('file', reference.file);
          const response = await fetch(`${API_BASE}/videos/${item.videoId}/reference`, {
            method: 'POST',
            body: form,
          });
          const data = await response.json();
          if (!response.ok) {
            throw new Error(`${item.name}: ${data.detail || `Could not add ${reference.filename}`}`);
          }
        }
      }
      await startBatchVideo(0, batchItems);
    } catch (e) {
      batchAutoAdvanceRef.current = false;
      setStatus('failed');
      setErrorMsg(e.message);
    }
  };

  const handleCancel = async () => {
    if (!videoId) return;
    try {
      const response = await fetch(`${API_BASE}/videos/${videoId}/cancel`, { method: 'POST' });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Could not cancel the search');
      batchAutoAdvanceRef.current = false;
      setBatchItems(current => current.map((item, index) => {
        if (index === batchIndex) return { ...item, status: 'cancelling' };
        if (index > batchIndex && item.status === 'ready') return { ...item, status: 'skipped' };
        return item;
      }));
      setCancelling(true);
    } catch (error) {
      alert(error.message);
    }
  };

  const resetAll = useCallback(() => {
    uploadedRefs.forEach(r => URL.revokeObjectURL(r.localUrl));
    setStatus('idle'); setCancelling(false); setVideoFile(null); setVideoFiles([]); setBatchItems([]); setBatchIndex(0); setVideoId(null);
    setMatches([]); setServerVideoName(null); setUploadedRefs([]);
    setProgress(0); setFacesDetected(0); setFacesRejected(0);
    setCaseThreshold(0.45); setCurrentCaseId(null);
    batchAutoAdvanceRef.current = false;
    batchTransitionRef.current = -1;
  }, [uploadedRefs]);

  const seekTo = (ts) => { if (videoRef.current) { videoRef.current.currentTime = ts; videoRef.current.play(); } };

  useEffect(() => {
    onMetaChange?.({ status, isActive, matches, caseIdForTimeline, resetAll });
  }, [status, isActive, matches, caseIdForTimeline, onMetaChange, resetAll]);

  const MatchCard = ({ match }) => {
    const pct = parseFloat(match.confidence_pct);
    const cls = confClass(pct);
    const vstatus = match.verification_status || 'unverified';

    return (
      <div className={`match-card ${vstatus !== 'unverified' ? vstatus : ''}`}>
        <div className="match-thumb-wrap" onClick={() => seekTo(match.timestamp)}>
          <img src={`${API_BASE}${match.thumbnail_url}`} alt="thumb" className="match-thumb" loading="lazy" />
          <div className="match-play-overlay">▶</div>
        </div>
        <div className="match-info">
          <div className="match-ts">⏱ {formatTime(match.timestamp)}</div>
          <div className="match-conf-row">
            <span className={`match-conf-pct conf-${cls}`}>{pct.toFixed(1)}%</span>
            <div className="conf-mini-bar">
              <div className={`conf-mini-fill ${cls}`} style={{ width: `${pct}%` }} />
            </div>
          </div>
        </div>
        <div className="match-verify">
          {vstatus === 'unverified' || match.isEditing ? (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
              <div className="verify-row">
                <button className="vbtn vbtn-confirm" onClick={() => handleVerify(match.id, 'confirmed')}>✓ Confirm</button>
                <button className="vbtn vbtn-reject" onClick={() => handleVerify(match.id, 'rejected')}>✗ Reject</button>
              </div>
              {match.isEditing && (
                <button className="vbtn vbtn-cancel"
                  onClick={() => setMatches(m => m.map(x => x.id === match.id ? { ...x, isEditing: false } : x))}>
                  Cancel
                </button>
              )}
            </div>
          ) : (
            <div className={`verification-badge badge-${vstatus}`}
              onClick={() => setMatches(m => m.map(x => x.id === match.id ? { ...x, isEditing: true } : x))}
              title="Click to change">
              {vstatus === 'confirmed' ? '✓ Confirmed' : '✗ Rejected'}
              <span className="edit-hint">✎</span>
            </div>
          )}
        </div>
      </div>
    );
  };

  const RightPanel = () => {
    if (status === 'idle') return (
      <div className="panel fade-in">
        <div className="empty-state">
          <div className="empty-glyph">🔍</div>
          <div className="empty-title">No active search</div>
          <div className="empty-sub">Upload a video and reference photos on the left to start a face search.</div>
        </div>
      </div>
    );

    if (status === 'uploading') return (
      <div className="panel fade-in">
        <div className="processing-center">
          <div className="pulse-ring" />
          <div className="processing-phase">Uploading</div>
          <div className="processing-pct" style={{ fontSize: '1.4rem', marginTop: 4 }}>Validating video…</div>
          <div className="processing-sub">Checking file integrity and uploading to server</div>
        </div>
      </div>
    );

    if (status === 'ref_upload') return (
      <div className="panel fade-in">
        <div className="ready-panel">
          <div className="ready-icon">🖼️</div>
          <div className="ready-title">Add Reference Photos</div>
          <div className="ready-sub">
            Upload clear, front-facing photos of the subject using the panel on the left,
            then click <strong>Start Search</strong>.
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 10, width: '100%', marginTop: 8 }}>
            <button className="btn-primary" disabled={uploadedRefs.length === 0 || refUploading} onClick={handleStartSearch}>
              🔍 Start Search
              {uploadedRefs.length > 0 && <span className="tag tag-blue" style={{ marginLeft: 6 }}>{uploadedRefs.length} ref{uploadedRefs.length !== 1 ? 's' : ''}</span>}
            </button>
            <button className="btn-secondary" onClick={resetAll} style={{ width: '100%' }}>← Start Over</button>
          </div>
        </div>
      </div>
    );

    if (status === 'failed') return (
      <div className="panel fade-in">
        <div className="empty-state">
          <div className="empty-glyph">⚠️</div>
          <div className="empty-title">Search could not continue</div>
          <div className="empty-sub">{errorMsg || 'The current video failed.'}</div>
          <button className="btn-secondary" style={{ marginTop: 16 }} onClick={resetAll}>Start over</button>
        </div>
      </div>
    );

    if (status === 'cancelled') return (
      <div className="panel fade-in">
        <div className="empty-state">
          <div className="empty-glyph">⏹</div>
          <div className="empty-title">Batch search cancelled</div>
          <div className="empty-sub">The current search was stopped. Remaining videos were skipped.</div>
          <button className="btn-secondary" style={{ marginTop: 16 }} onClick={resetAll}>Start over</button>
        </div>
      </div>
    );

    if (status === 'processing') return (
      <div className="panel fade-in">
        <div className="panel-header">
          <div className="panel-title">
            <div className="panel-icon blue">⚡</div>
            Live Search
          </div>
          <button className="btn-danger" style={{ padding: '5px 12px', fontSize: '0.75rem' }} onClick={handleCancel} disabled={cancelling}>{cancelling ? 'Stopping…' : '⏹ Cancel'}</button>
        </div>
        <div style={{ padding: '20px 20px 0' }}>
          <div className="processing-center" style={{ padding: '20px 0 16px' }}>
            <div className="processing-ring" />
            <div className="processing-phase">
              {batchItems.length > 1 ? `Video ${batchIndex + 1} of ${batchItems.length} · ` : ''}{phaseLabel}
            </div>
            <div className="processing-pct">{progress}%</div>
            <div style={{ width: '100%', marginTop: 16 }}>
              <div className="progress-track">
                <div className="progress-fill" style={{ width: `${progress}%` }} />
              </div>
            </div>
            <div className="processing-sub">Comparing faces against your references…</div>
          </div>
        </div>
        {matches.length > 0 && (
          <div>
            <div style={{ padding: '8px 20px', borderTop: '1px solid var(--border-faint)', fontSize: '0.72rem', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.07em', color: 'var(--text-muted)' }}>
              Live Matches · {matches.length}
            </div>
            <div className="matches-scroll" style={{ maxHeight: 320 }}>
              {matches.map((m, i) => <MatchCard key={m.id ?? i} match={m} />)}
            </div>
          </div>
        )}
      </div>
    );

    if (status === 'done') {
      const confirmed  = matches.filter(m => m.verification_status === 'confirmed').length;
      const rejected   = matches.filter(m => m.verification_status === 'rejected').length;
      const unverified = matches.length - confirmed - rejected;

      const filteredMatches = matchFilter === 'all' ? matches
        : matches.filter(m => {
            const vs = m.verification_status || 'unverified';
            return vs === matchFilter;
          });

      const handleBulkVerify = async (decision) => {
        const unverifiedIds = matches
          .filter(m => !m.verification_status || m.verification_status === 'unverified')
          .map(m => m.id);
        if (unverifiedIds.length === 0) return;
        setBulkBusy(true);
        try {
          const r = await fetch(`${API_BASE}/videos/${videoId}/matches/bulk-verify`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ match_ids: unverifiedIds, status: decision, verified_by: currentUser }),
          });
          if (!r.ok) { const d = await r.json(); throw new Error(d.detail || 'Failed'); }
          setMatches(m => m.map(x =>
            unverifiedIds.includes(x.id) ? { ...x, verification_status: decision } : x
          ));
        } catch (e) { alert(e.message); }
        finally { setBulkBusy(false); }
      };

      return (
        <div className="panel fade-in">
          <div className="results-header">
            <div>
              <div className="results-title">Search Results</div>
              <div className="stats-row" style={{ marginTop: 8 }}>
                <div className="stat-chip">{matches.length} <span className="stat-val">total</span></div>
                {confirmed  > 0 && <div className="stat-chip green">✓ <span className="stat-val">{confirmed}</span></div>}
                {rejected   > 0 && <div className="stat-chip red">✗ <span className="stat-val">{rejected}</span></div>}
                {unverified > 0 && <div className="stat-chip amber">⏳ <span className="stat-val">{unverified}</span></div>}
                <div className="stat-chip">Threshold <span className="stat-val">{caseThreshold.toFixed(2)}</span></div>
              </div>
            </div>
            <div className="results-actions">
              <button className="btn-pdf" disabled={matches.length === 0}
                onClick={() => window.open(`${API_BASE}/videos/${videoId}/report`, '_blank')}>📄 PDF</button>
              <button className="btn-secondary" style={{ padding: '8px 12px', fontSize: '0.78rem' }}
                disabled={matches.length === 0}
                onClick={() => window.open(`${API_BASE}/videos/${videoId}/report?redacted=true`, '_blank')}>🔒 Redacted</button>
              {caseIdForTimeline && (
                <button className="btn-secondary" style={{ padding: '8px 12px', fontSize: '0.78rem' }}
                  onClick={() => onViewTimeline(caseIdForTimeline)}>📊 Timeline</button>
              )}
              <button className="btn-secondary" style={{ padding: '8px 12px', fontSize: '0.78rem' }} onClick={resetAll}>＋ New</button>
            </div>
          </div>
          <div style={{ padding: '10px 20px', borderBottom: '1px solid var(--border-faint)' }}>
            <div className="stats-row">
              <div className="stat-chip">Faces detected <span className="stat-val">{facesDetected}</span></div>
              <div className="stat-chip">Rejected (quality) <span className="stat-val">{facesRejected}</span></div>
            </div>
          </div>

          {/* ── Filter + Bulk Verify Bar ───────────────────── */}
          {matches.length > 0 && (
            <div className="bulk-bar">
              <div style={{ display: 'flex', gap: 6, flex: 1, flexWrap: 'wrap' }}>
                {['all', 'unverified', 'confirmed', 'rejected'].map(f => (
                  <button key={f} type="button"
                    className={`filter-chip${matchFilter === f ? ' active' : ''}`}
                    onClick={() => setMatchFilter(f)}>
                    {f === 'all' ? `All (${matches.length})` :
                     f === 'unverified' ? `⏳ Unverified (${unverified})` :
                     f === 'confirmed'  ? `✓ Confirmed (${confirmed})` :
                     `✗ Rejected (${rejected})`}
                  </button>
                ))}
              </div>
              {unverified > 0 && (
                <div style={{ display: 'flex', gap: 6 }}>
                  <button className="vbtn vbtn-confirm" disabled={bulkBusy}
                    onClick={() => handleBulkVerify('confirmed')}
                    title="Confirm all unverified matches">
                    {bulkBusy ? '…' : `✓ All (${unverified})`}
                  </button>
                  <button className="vbtn vbtn-reject" disabled={bulkBusy}
                    onClick={() => handleBulkVerify('rejected')}
                    title="Reject all unverified matches">
                    {bulkBusy ? '…' : `✗ All (${unverified})`}
                  </button>
                </div>
              )}
            </div>
          )}

          <div className="matches-scroll">
            {matches.length === 0 ? (
              <div className="no-matches">
                {facesDetected === 0
                  ? '🚫 No faces detected in this video.'
                  : `🔍 ${facesDetected} face(s) detected — none matched the reference photos at the confidence threshold.`}
              </div>
            ) : filteredMatches.length === 0 ? (
              <div className="no-matches">No {matchFilter} matches.</div>
            ) : filteredMatches.map((m, i) => <MatchCard key={m.id ?? i} match={m} />)}
          </div>
        </div>
      );
    }

    return null;
  };

  const workflowSteps = [
    {
      label: 'Select Case & Upload Videos',
      sub: 'Assign footage to a case and add one or more video files',
      children: (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
          {status === 'failed' && <div className="alert alert-error">⚠️ {errorMsg}</div>}
          {status === 'cancelled' && <div className="alert alert-warn">⏹ Search cancelled.</div>}
          <div className="field">
            <label className="field-label">Case Assignment</label>
            <select className="field-input" value={selectedCaseId} onChange={e => setSelectedCaseId(e.target.value)}>
              <option value="">No case (Legacy)</option>
              {cases.map(c => <option key={c.id} value={c.id}>{c.name} ({c.video_count} videos)</option>)}
              <option value="new">＋ Create new case…</option>
            </select>
            {selectedCaseId === 'new' && (
              <input className="field-input" style={{ marginTop: 8 }} type="text" placeholder="New case name"
                value={newCaseName} onChange={e => setNewCaseName(e.target.value)} />
            )}
          </div>
          {selectedCaseId && selectedCaseId !== 'new' && (
            <button className="btn-ghost" style={{ width: '100%', justifyContent: 'center', fontSize: '0.8rem' }}
              onClick={() => onViewTimeline(selectedCaseId)}>📊 View Multi-Camera Timeline</button>
          )}
          <div className="field">
            <label className="field-label">Video Files</label>
            <DropZone accept="video/*" onFile={setVideoFile}
              onFiles={files => { setVideoFiles(files); setVideoFile(files[0] || null); }}
              multiple inputId="video-files-input"
              selectedName={videoFiles.length > 1 ? `${videoFiles.length} videos selected` : videoFile?.name}
              icon="🎬" title="Drop videos here or click to browse"
              subtitle="Select multiple MP4, MOV, AVI, or supported video files" />
            {videoFiles.length > 1 && (
              <div className="field-hint" style={{ marginTop: 6 }}>
                One set of reference photos will be used to search all {videoFiles.length} videos.
              </div>
            )}
          </div>
          <button className="btn-primary" onClick={handleUploadAndProceed}>
            {videoFiles.length > 1 ? `Upload ${videoFiles.length} Videos` : 'Continue → Upload References'}
          </button>
          {videoFiles.length > 0 && (
            <div className="text-muted" style={{ fontSize: '0.76rem' }}>
              {videoFiles.map(file => file.name).join(' · ')}
            </div>
          )}
        </div>
      ),
    },
    {
      label: 'Upload Reference Photos',
      sub: 'Photos of the subject you are searching for',
      children: isActive ? (
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div className="case-meta">
            <div className="case-meta-icon">📁</div>
            <div className="case-meta-info">
              <div className="case-meta-name">{displayCaseName}</div>
              <div className="case-meta-label">Active case</div>
            </div>
            <div className="threshold-tag">τ {caseThreshold.toFixed(2)}</div>
          </div>
          {uploadedRefs.length > 0 && (
            <div className="ref-grid">
              {uploadedRefs.map(ref => (
                <div key={ref.referenceId} className="ref-thumb-wrap">
                  <img src={ref.localUrl} alt={ref.filename} className="ref-thumb" />
                  <button onClick={() => handleRemoveRef(ref)} className="ref-delete">✕</button>
                  <div className="ref-id">#{ref.referenceId}</div>
                </div>
              ))}
              {refUploading && <div className="ref-skeleton"><div className="spinner-small" /></div>}
            </div>
          )}
          <DropZone accept="image/*" onFile={handleAddRef} selectedName={null} icon="🖼️"
            title="Add reference photo" subtitle="JPG, PNG — face must be clearly visible"
            disabled={refUploading || status === 'processing' || status === 'done'} />
        </div>
      ) : null,
    },
    { label: 'Search & Verify', sub: 'AI scans the video and finds matches', children: null },
  ];

  return (
    <div className="workflow-grid">
        <div>
          <div className="panel">
            <div className="panel-header">
              <div className="panel-title">
                <div className="panel-icon blue">🔍</div>
                Search Workflow
              </div>
              {isActive && <div className="tag tag-blue">Step {step} of 3</div>}
            </div>
            <div className="panel-body">
              <StepWizard step={step} steps={workflowSteps} />
            </div>
          </div>
          {isActive && serverVideoName && (
            <div className="panel" style={{ marginTop: 16 }}>
              <div className="panel-header">
                <div className="panel-title">
                  <div className="panel-icon green">🎬</div>
                  Video Preview
                </div>
                <div className="tag tag-muted" style={{ maxWidth: 180, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{serverVideoName}</div>
              </div>
              <div className="video-wrapper" style={{ margin: 0 }}>
                <video ref={videoRef} controls
                  src={`${API_BASE}/uploads/videos/${serverVideoName}`} className="main-video" />
              </div>
            </div>
          )}
        </div>
        <div style={{ position: 'sticky', top: 'calc(var(--header-h) + 16px)', display: 'flex', flexDirection: 'column', gap: 16 }}>
          {batchItems.length > 1 && (
            <div className="panel fade-in">
              <div className="panel-header">
                <div className="panel-title">
                  <div className="panel-icon blue">🎞️</div>
                  Batch Queue
                </div>
                <div className="tag tag-muted">
                  {batchItems.filter(item => item.status === 'done').length} done · {batchItems.filter(item => item.status === 'failed').length} failed
                </div>
              </div>
              <div className="panel-body" style={{ display: 'grid', gap: 8 }}>
                {batchItems.map((item, index) => (
                  <div key={item.videoId} style={{
                    display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12,
                    padding: '8px 10px', borderRadius: 8, background: index === batchIndex ? 'var(--bg-hover)' : 'transparent',
                    flexWrap: 'wrap',
                  }}>
                    <span style={{ minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {index + 1}. {item.name}
                    </span>
                    <span className={`tag ${item.status === 'done' ? 'tag-green' : item.status === 'failed' ? 'tag-red' : item.status === 'processing' ? 'tag-blue' : 'tag-muted'}`}>
                      {item.status}
                    </span>
                    {item.error && (
                      <span className="text-muted" title={item.error} style={{ flexBasis: '100%', fontSize: '0.72rem' }}>
                        {item.error}
                      </span>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
          <RightPanel />
        </div>
    </div>
  );
}
