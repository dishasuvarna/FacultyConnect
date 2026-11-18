import React, { useState } from 'react';
import { Auth } from '../api/client';
import { Icon } from './Icons';
import { NotificationsModal } from './NotificationsModal';
import { displayName, initials } from './StatusLamp';

export const NAV_CONFIG = {
  STUDENT: [
    { id: 'board', label: 'Faculty board', icon: 'board' },
    { id: 'tickets', label: 'My tokens', icon: 'ticket' },
    { id: 'profile', label: 'Profile', icon: 'user' },
  ],
  FACULTY: [
    { id: 'desk', label: 'My desk', icon: 'radio' },
    { id: 'timetable', label: 'Timetable', icon: 'calendar' },
    { id: 'history', label: 'All requests', icon: 'queue' },
    { id: 'profile', label: 'Profile', icon: 'user' },
  ],
  ADMIN: [
    { id: 'overview', label: 'Overview', icon: 'dashboard' },
    { id: 'directory', label: 'Faculty', icon: 'users' },
    { id: 'students', label: 'Students', icon: 'board' },
    { id: 'appointments', label: 'Appointments', icon: 'queue' },
    { id: 'analytics', label: 'Analytics', icon: 'dashboard' },
    { id: 'profile', label: 'Profile', icon: 'user' },
  ],
};

export function Layout({ user, currentRoute, onNavigate, onLogout, isWsConnected, unreadCount, setUnreadCount, children }) {
  const [notifOpen, setNotifOpen] = useState(false);
  const items = NAV_CONFIG[user?.role] || [];
  const name = displayName(user);
  const roleLabel =
    user?.role === 'FACULTY'
      ? user?.designation || 'Faculty'
      : user?.role
      ? user.role[0] + user.role.slice(1).toLowerCase()
      : '';

  return (
    <div className="app">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark" />
          FacultyConnect
        </div>
        <nav className="nav" aria-label="Main">
          {items.map((item) => (
            <a
              key={item.id}
              href={`#/${item.id}`}
              data-path={item.id}
              aria-current={currentRoute === item.id ? 'page' : undefined}
              onClick={(e) => {
                e.preventDefault();
                onNavigate(item.id);
              }}
            >
              <Icon name={item.icon} size={20} />
              <span>{item.label}</span>
            </a>
          ))}
        </nav>
        <div className="me">
          <div className="me-row">
            <span className="avatar">{initials(name)}</span>
            <div>
              <b>{name}</b>
              <small>{roleLabel}</small>
            </div>
          </div>
          <div style={{ display: 'flex', gap: '6px', marginTop: '10px' }}>
            <button
              type="button"
              className="btn sm"
              style={{
                position: 'relative',
                flex: 1,
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: '6px',
              }}
              onClick={() => setNotifOpen(true)}
            >
              <Icon name="bell" size={15} />
              <span>Alerts</span>
              {unreadCount > 0 && (
                <span className="notif-pill" style={{ display: 'inline-block' }}>
                  {unreadCount > 99 ? '99+' : unreadCount}
                </span>
              )}
            </button>
            <button type="button" className="btn sm" onClick={onLogout}>
              <Icon name="logout" size={16} />
              Sign out
            </button>
          </div>
        </div>
      </aside>

      <main className="main" id="main">
        <div className="mobile-bar">
          <div className="brand">
            <span className="brand-mark" style={{ width: '26px', height: '30px' }} />
            FacultyConnect
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
            <button
              type="button"
              className="btn sm"
              style={{ position: 'relative', padding: '6px 10px' }}
              onClick={() => setNotifOpen(true)}
            >
              <Icon name="bell" size={16} />
              {unreadCount > 0 && (
                <span className="notif-pill" style={{ display: 'inline-block' }}>
                  {unreadCount > 99 ? '99+' : unreadCount}
                </span>
              )}
            </button>
            <button type="button" className="btn sm" onClick={onLogout}>
              <Icon name="logout" size={16} />
              Sign out
            </button>
          </div>
        </div>

        <div id="page">{children}</div>
      </main>

      <nav className="bottom-nav" aria-label="Main">
        {items.map((item) => (
          <a
            key={item.id}
            href={`#/${item.id}`}
            data-path={item.id}
            aria-current={currentRoute === item.id ? 'page' : undefined}
            onClick={(e) => {
              e.preventDefault();
              onNavigate(item.id);
            }}
          >
            <Icon name={item.icon} size={20} />
            <span>{item.label}</span>
          </a>
        ))}
      </nav>

      <NotificationsModal
        isOpen={notifOpen}
        onClose={() => setNotifOpen(false)}
        onBadgeChange={(c) => setUnreadCount(c)}
      />
    </div>
  );
}

export function PageHeader({ title, subtitle, isLive = true, isWs = false }) {
  const mode = isWs ? '⚡ WebSocket Live' : 'Polling';
  return (
    <header className="page-head">
      <div>
        <h1>{title}</h1>
        {subtitle && <p>{subtitle}</p>}
      </div>
      {isLive && (
        <span className="live" title="This page refreshes in real-time">
          <i />
          <span>{mode}</span>
        </span>
      )}
    </header>
  );
}
