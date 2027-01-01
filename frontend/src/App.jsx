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
import HomePage      from './pages/HomePage';

/* ─── Main App Shell ────────────────────────────────────────── */
export default function App() {
  const [currentPage,  setCurrentPage]  = useState('home');
  const [cases,        setCases]        = useState([]);
  const [searchLive,   setSearchLive]   = useState(false);
  const currentUser = 'Local user';

  // Deep-link targets: navigating to timeline/audit with a pre-selected case
  const [timelineCaseId, setTimelineCaseId] = useState('');
  const [auditCaseId,    setAuditCaseId]    = useState('');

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

  useEffect(() => {
    const isEditable = target => target instanceof HTMLElement
      && (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName));
    const handleShortcut = event => {
      const modifier = event.ctrlKey || event.metaKey;
      if (!modifier) return;
      const key = event.key.toLowerCase();
      if (key === 'o' && !event.shiftKey) {
        event.preventDefault();
        setCurrentPage('search');
        window.setTimeout(() => document.getElementById('video-files-input')?.click(), 100);
        return;
      }
      if (isEditable(event.target)) return;
      if (event.shiftKey && key === 'f') {
        event.preventDefault();
        setCurrentPage('search');
        return;
      }
      const pages = ['home', 'search', 'cases', 'videos', 'timeline', 'audit', 'reports'];
      if (/^[1-7]$/.test(key)) {
        event.preventDefault();
        setCurrentPage(pages[Number(key) - 1]);
      }
    };
    window.addEventListener('keydown', handleShortcut);
    return () => window.removeEventListener('keydown', handleShortcut);
  }, []);

  /* ── Render current page ─────────────────────────────────── */
  const renderPage = () => {
    switch (currentPage) {
      case 'home':
        return <HomePage cases={cases} onNavigate={setCurrentPage} onViewTimeline={handleViewTimeline} />;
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
            <span className="text-muted" style={{ fontSize: '0.7rem' }} title="Ctrl+O: add videos · Ctrl+Shift+F: search · Ctrl+1–7: navigate">
              Ctrl+O Add videos
            </span>
            <div className="topbar-chip" style={{ gap: 6 }}>
              <strong style={{ fontSize: '0.82rem' }}>Local workspace</strong>
            </div>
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
