import React, { useState, useEffect, useCallback } from 'react';
import './index.css';

import { apiGet, PAGE_META } from './api';
import { Sidebar } from './components/common';

import FaceSearchPage from './pages/FaceSearchPage';
import CasesPage     from './pages/CasesPage';
import VideosPage    from './pages/VideosPage';
import TimelinePage  from './pages/TimelinePage';
import AuditLogPage  from './pages/AuditLogPage';
import ReportsPage   from './pages/ReportsPage';

/* ─── Username Prompt Modal ─────────────────────────────────── */
function UsernameModal({ onSave }) {
  const [name, setName] = useState('');
  return (
    <div className="modal-overlay">
      <div className="modal-box">
        <div className="modal-icon">👤</div>
        <div className="modal-title">Welcome to FaceTrack</div>
        <div className="modal-sub">
          Enter your investigator name. This will be recorded in the audit log for every action you take.
        </div>
        <input
          className="field-input"
          type="text"
          placeholder="e.g. Investigator Singh"
          value={name}
          onChange={e => setName(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && name.trim() && onSave(name.trim())}
          autoFocus
        />
        <button
          className="btn-primary"
          style={{ width: '100%', marginTop: 12 }}
          disabled={!name.trim()}
          onClick={() => onSave(name.trim())}
        >
          Continue →
        </button>
      </div>
    </div>
  );
}

/* ─── Main App Shell ────────────────────────────────────────── */
export default function App() {
  const [currentPage,  setCurrentPage]  = useState('search');
  const [currentUser,  setCurrentUser]  = useState(null);   // null = not loaded yet
  const [cases,        setCases]        = useState([]);
  const [searchLive,   setSearchLive]   = useState(false);

  // Deep-link targets: navigating to timeline/audit with a pre-selected case
  const [timelineCaseId, setTimelineCaseId] = useState('');
  const [auditCaseId,    setAuditCaseId]    = useState('');

  /* ── Load username from localStorage on mount ─────────────── */
  useEffect(() => {
    const stored = localStorage.getItem('facetrack_user');
    setCurrentUser(stored || ''); // '' means "show modal"; null means "still loading"
  }, []);

  const handleSaveUser = (name) => {
    localStorage.setItem('facetrack_user', name);
    setCurrentUser(name);
  };

  /* ── Fetch cases (shared across pages) ───────────────────── */
  const refreshCases = useCallback(async () => {
    try {
      const d = await apiGet('/cases');
      setCases(d.cases || []);
    } catch { /* non-fatal */ }
  }, []);

  useEffect(() => { refreshCases(); }, [refreshCases]);

  /* ── Navigation helpers ──────────────────────────────────── */
  const navigateTo = useCallback((page, extra = {}) => {
    if (extra.caseId !== undefined) {
      if (page === 'timeline') setTimelineCaseId(String(extra.caseId));
      if (page === 'audit')    setAuditCaseId(String(extra.caseId));
    }
    setCurrentPage(page);
  }, []);

  const handleViewTimeline = useCallback((caseId) => navigateTo('timeline', { caseId }), [navigateTo]);
  const handleViewAudit    = useCallback((caseId) => navigateTo('audit',    { caseId }), [navigateTo]);

  /* ── Page title sync ─────────────────────────────────────── */
  useEffect(() => {
    const meta = PAGE_META[currentPage] || {};
    document.title = meta.title ? `${meta.title} — FaceTrack` : 'FaceTrack';
  }, [currentPage]);

  /* ── Still reading localStorage ─────────────────────────── */
  if (currentUser === null) return null;

  /* ── Show username modal if no user stored ───────────────── */
  if (!currentUser) {
    return <UsernameModal onSave={handleSaveUser} />;
  }

  /* ── Render current page ─────────────────────────────────── */
  const renderPage = () => {
    switch (currentPage) {
      case 'search':
        return (
          <FaceSearchPage
            cases={cases}
            currentUser={currentUser}
            onCasesChange={setCases}
            onViewTimeline={handleViewTimeline}
            onMetaChange={({ isActive }) => setSearchLive(isActive)}
          />
        );
      case 'cases':
        return (
          <CasesPage
            cases={cases}
            currentUser={currentUser}
            onCasesChange={setCases}
            onViewTimeline={handleViewTimeline}
            onViewAudit={handleViewAudit}
          />
        );
      case 'videos':
        return <VideosPage />;
      case 'timeline':
        return (
          <TimelinePage
            cases={cases}
            initialCaseId={timelineCaseId}
          />
        );
      case 'audit':
        return (
          <AuditLogPage
            cases={cases}
            initialCaseId={auditCaseId}
          />
        );
      case 'reports':
        return <ReportsPage cases={cases} />;
      default:
        return null;
    }
  };

  const breadcrumb = PAGE_META[currentPage]?.breadcrumb || 'Page';

  return (
    <div className="app-shell">
      <Sidebar
        activePage={currentPage}
        onNavigate={setCurrentPage}
        searchLive={searchLive}
      />

      <div className="main-content">
        {/* ── Topbar ──────────────────────────────────────────── */}
        <header className="topbar">
          <div className="topbar-left">
            <div className="page-breadcrumb">
              <span>FaceTrack</span>
              <span className="breadcrumb-sep">/</span>
              <span className="page-title">{breadcrumb}</span>
            </div>
          </div>
          <div className="topbar-right">
            <div className="topbar-chip" style={{ gap: 6 }}>
              <span style={{ opacity: 0.5, fontSize: '0.72rem' }}>Signed in as</span>
              <strong style={{ fontSize: '0.82rem' }}>{currentUser}</strong>
            </div>
            <button
              className="btn-ghost"
              style={{ fontSize: '0.75rem', padding: '4px 10px' }}
              onClick={() => {
                localStorage.removeItem('facetrack_user');
                setCurrentUser('');
              }}
            >
              Switch User
            </button>
          </div>
        </header>

        {/* ── Page Content ────────────────────────────────────── */}
        <main className="page-content">
          {renderPage()}
        </main>
      </div>
    </div>
  );
}
