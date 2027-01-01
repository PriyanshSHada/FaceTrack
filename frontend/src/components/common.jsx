import React, { useState, useRef, useCallback } from 'react';

export function DropZone({ accept, onFile, onFiles, selectedName, icon, title, subtitle, disabled, multiple = false, inputId }) {
  const [dragging, setDragging] = useState(false);
  const ref = useRef(null);

  const handleDrop = useCallback((e) => {
    e.preventDefault(); setDragging(false);
    if (disabled) return;
    const files = Array.from(e.dataTransfer.files || []);
    if (multiple && onFiles) onFiles(files);
    else if (files[0]) onFile(files[0]);
  }, [disabled, multiple, onFile, onFiles]);

  return (
    <div
      className={`drop-zone${dragging ? ' drag-over' : ''}`}
      role="button"
      tabIndex={disabled ? -1 : 0}
      aria-disabled={!!disabled}
      aria-label={title}
      onKeyDown={e => {
        if (!disabled && (e.key === 'Enter' || e.key === ' ')) {
          e.preventDefault();
          ref.current?.click();
        }
      }}
      onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
      onDragLeave={() => setDragging(false)}
      onDrop={handleDrop}
      onClick={() => !disabled && ref.current?.click()}
    >
      <input ref={ref} id={inputId} type="file" accept={accept} multiple={multiple}
        onChange={e => {
          const files = Array.from(e.target.files || []);
          if (multiple && onFiles) onFiles(files);
          else if (files[0]) onFile(files[0]);
          e.target.value = '';
        }}
        disabled={disabled} />
      <span className="drop-zone-icon">{selectedName ? '✅' : icon}</span>
      <div className="drop-zone-title">{selectedName ? 'File selected' : title}</div>
      <div className="drop-zone-sub">
        {selectedName ? <span className="drop-zone-selected">📎 {selectedName}</span> : subtitle}
      </div>
    </div>
  );
}

export function StepWizard({ step, steps }) {
  return (
    <div className="step-wizard">
      {steps.map((s, i) => {
        const num = i + 1;
        const isDone = step > num;
        const isActive = step === num;
        return (
          <div key={num} className={`step-item ${isDone ? 'completed' : isActive ? 'active' : ''}`}>
            <div className="step-circle">{isDone ? '✓' : num}</div>
            <div className="step-content">
              <div className="step-label">{s.label}</div>
              <div className="step-sub">{s.sub}</div>
              {isActive && s.children}
            </div>
          </div>
        );
      })}
    </div>
  );
}

const NAV_ITEMS = [
  { id: 'home', icon: '⌂', label: 'Home', section: 'workspace' },
  { id: 'search', icon: '🔍', label: 'Face Search', section: 'workspace' },
  { id: 'cases', icon: '📁', label: 'Cases', section: 'workspace' },
  { id: 'videos', icon: '🎬', label: 'Videos', section: 'workspace' },
  { id: 'timeline', icon: '📊', label: 'Timeline', section: 'workspace' },
  { id: 'audit', icon: '📋', label: 'Audit Log', section: 'workspace' },
  { id: 'reports', icon: '📄', label: 'Reports', section: 'reports' },
];

export function Sidebar({ activePage, onNavigate, searchLive }) {
  const workspace = NAV_ITEMS.filter(n => n.section === 'workspace');
  const reports = NAV_ITEMS.filter(n => n.section === 'reports');

  return (
    <aside className="sidebar">
      <button type="button" className="sidebar-brand" style={{ background: 'none', border: 'none', cursor: 'pointer', width: '100%', textAlign: 'left' }}
        onClick={() => onNavigate('home')}>
        <div style={{ width: 36, height: 36, borderRadius: 8, overflow: 'hidden', flexShrink: 0, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
          <img src="./logo-icon.png" alt="FaceTrack Logo"
            style={{ width: '100%', height: '100%', objectFit: 'cover', transform: 'scale(1.6)' }} />
        </div>
        <div>
          <span className="brand-name">FaceTrack</span>
          <span className="brand-version">Local workspace</span>
        </div>
      </button>

      <div className="sidebar-section-label" style={{ marginBottom: 8 }}>Workspace</div>
      <nav className="sidebar-nav">
        {workspace.map(item => (
          <button key={item.id} type="button"
            className={`nav-item${activePage === item.id ? ' active' : ''}`}
            aria-current={activePage === item.id ? 'page' : undefined}
            onClick={() => onNavigate(item.id)}>
            <span className="nav-icon">{item.icon}</span>
            {item.label}
            {item.id === 'search' && searchLive && <span className="nav-badge">LIVE</span>}
          </button>
        ))}
      </nav>

      <div style={{ marginTop: 24, padding: '0 10px' }}>
        <div className="sidebar-section-label" style={{ marginBottom: 8 }}>Reports</div>
        <nav className="sidebar-nav" style={{ gap: 2 }}>
          {reports.map(item => (
            <button key={item.id} type="button"
              className={`nav-item${activePage === item.id ? ' active' : ''}`}
              aria-current={activePage === item.id ? 'page' : undefined}
              onClick={() => onNavigate(item.id)}>
              <span className="nav-icon">{item.icon}</span>
              {item.label}
            </button>
          ))}
        </nav>
      </div>

      <div className="sidebar-footer">
        <div className="sidebar-status-dot">
          <div className="dot-live" />
          <span>Local workspace</span>
        </div>
      </div>
    </aside>
  );
}

export function CaseSelector({ cases, value, onChange, label = 'Select Case' }) {
  return (
    <div className="field">
      <label className="field-label">{label}</label>
      <select className="field-input" value={value} onChange={e => onChange(e.target.value)}>
        <option value="">— Select a case —</option>
        {cases.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
      </select>
    </div>
  );
}

export function LoadingState({ message = 'Loading…' }) {
  return (
    <div className="panel fade-in">
      <div className="empty-state">
        <div className="spinner-small" style={{ width: 32, height: 32, margin: '0 auto 16px' }} />
        <div className="empty-sub">{message}</div>
      </div>
    </div>
  );
}

export function ErrorState({ message, onRetry }) {
  return (
    <div className="panel fade-in">
      <div className="empty-state">
        <div className="empty-glyph">⚠️</div>
        <div className="empty-title">Something went wrong</div>
        <div className="empty-sub">{message}</div>
        {onRetry && <button className="btn-secondary" style={{ marginTop: 16 }} onClick={onRetry}>Retry</button>}
      </div>
    </div>
  );
}
