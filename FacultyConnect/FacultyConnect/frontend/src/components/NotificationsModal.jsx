import React, { useEffect, useState } from 'react';
import { API } from '../api/endpoints';
import { Modal } from './Modal';
import { ago } from './StatusLamp';
import { Realtime } from '../api/realtime';
import { useToast } from './Toast';

export function NotificationsModal({ isOpen, onClose, onBadgeChange }) {
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(false);
  const toast = useToast();

  const loadNotifications = async () => {
    setLoading(true);
    try {
      const data = await API.notifications();
      setNotifications(data.results || []);
      setUnreadCount(data.unread_count || 0);
      if (onBadgeChange) onBadgeChange(data.unread_count || 0);
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (isOpen) {
      loadNotifications();
    }
  }, [isOpen]);

  // New alerts appear instantly while the panel is open.
  useEffect(() => {
    if (!isOpen) return undefined;
    return Realtime.on('notification_created', (n) => {
      setNotifications((prev) => (prev.some((x) => x.id === n.id) ? prev : [n, ...prev]));
      setUnreadCount((c) => c + 1);
    });
  }, [isOpen]);

  const handleMarkAllRead = async () => {
    try {
      await API.markAllNotificationsRead();
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
      setUnreadCount(0);
      if (onBadgeChange) onBadgeChange(0);
      toast('All notifications marked as read.');
    } catch (err) {
      toast(err.message, 'err');
    }
  };

  const handleMarkSingle = async (id) => {
    try {
      await API.markNotificationRead(id);
      setNotifications((prev) =>
        prev.map((n) => (n.id === id ? { ...n, is_read: true } : n))
      );
      setUnreadCount((prev) => Math.max(0, prev - 1));
      if (onBadgeChange) onBadgeChange(Math.max(0, unreadCount - 1));
    } catch {}
  };

  return (
    <Modal isOpen={isOpen} onClose={onClose} wide>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: '16px' }}>
        <div>
          <h2 style={{ fontSize: '24px', fontWeight: 800 }}>Notifications</h2>
          <p className="muted small" style={{ marginTop: '2px' }}>
            {unreadCount > 0 ? `${unreadCount} unread alert${unreadCount > 1 ? 's' : ''}` : 'All caught up'}
          </p>
        </div>
        {unreadCount > 0 && (
          <button type="button" className="btn sm" onClick={handleMarkAllRead}>
            Mark all read
          </button>
        )}
      </div>

      <div
        className="notif-list"
        style={{
          maxHeight: '440px',
          overflowY: 'auto',
          display: 'flex',
          flexDirection: 'column',
          gap: '8px',
        }}
      >
        {loading ? (
          <div className="skeleton" style={{ height: '120px' }} />
        ) : notifications.length ? (
          notifications.map((n) => (
            <div
              key={n.id}
              className={`notif-card ${n.is_read ? '' : 'unread'}`}
              onClick={() => {
                if (!n.is_read) handleMarkSingle(n.id);
              }}
              style={{
                padding: '12px 14px',
                borderRadius: '8px',
                background: n.is_read ? '#f8fafc' : '#eff6ff',
                border: `1px solid ${n.is_read ? '#e2e8f0' : '#bfdbfe'}`,
                cursor: n.is_read ? 'default' : 'pointer',
                transition: 'background 0.15s, border-color 0.15s',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '8px' }}>
                <b style={{ color: 'var(--ink)', fontSize: '14px' }}>{n.title}</b>
                <small className="muted" style={{ fontSize: '11.5px', whiteSpace: 'nowrap' }}>
                  {ago(n.created_at)}
                </small>
              </div>
              <p style={{ marginTop: '4px', fontSize: '13px', color: 'var(--ink-2)' }}>{n.message}</p>
            </div>
          ))
        ) : (
          <div className="empty" style={{ padding: '36px 16px' }}>
            <div className="empty-title">No notifications yet</div>
            <div className="empty-sub">New requests, approvals, queue calls and cancellations appear here.</div>
          </div>
        )}
      </div>

      <div className="modal-actions" style={{ marginTop: '16px' }}>
        <button type="button" className="btn" onClick={onClose}>
          Close
        </button>
      </div>
    </Modal>
  );
}
