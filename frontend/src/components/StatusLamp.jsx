import React from 'react';

export const STATUS = {
  AVAILABLE: { label: 'Available', cls: 'st-available', hint: 'Students can walk in' },
  IN_CLASS: { label: 'In class', cls: 'st-class', hint: 'Teaching right now' },
  IN_MEETING: { label: 'In meeting', cls: 'st-meeting', hint: 'In a meeting' },
  BUSY: { label: 'Busy', cls: 'st-busy', hint: 'Please book a slot' },
  OFFLINE: { label: 'Offline', cls: 'st-offline', hint: 'Not on campus' },
};

export const STATUS_ORDER = ['AVAILABLE', 'IN_CLASS', 'IN_MEETING', 'BUSY', 'OFFLINE'];

export const statusMeta = (s) => STATUS[s] || STATUS.OFFLINE;

export function Lamp({ status }) {
  const meta = statusMeta(status);
  return <span className={`lamp ${meta.cls}`} aria-hidden="true" />;
}

export const APPT = {
  PENDING: { label: 'Pending', cls: 'ap-pending' },
  APPROVED: { label: 'Approved', cls: 'ap-approved' },
  REJECTED: { label: 'Rejected', cls: 'ap-rejected' },
  COMPLETED: { label: 'Completed', cls: 'ap-completed' },
  SERVING: { label: 'Serving now', cls: 'ap-approved' },
  CANCELLED: { label: 'Cancelled', cls: 'ap-rejected' },
  NO_SHOW: { label: 'No-show', cls: 'ap-rejected' },
};

export function ApptChip({ status }) {
  const meta = APPT[status] || APPT.PENDING;
  return <span className={`chip ${meta.cls}`}>{meta.label}</span>;
}

export const isActive = (a) =>
  a.status === 'PENDING' || a.status === 'APPROVED' || a.status === 'SERVING';

export function fmtDateTime(iso) {
  if (!iso) return '';
  const d = new Date(iso);
  const time = d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: true });
  const date = d.toLocaleDateString([], { weekday: 'short', month: 'short', day: 'numeric' });
  return `${date}, ${time}`;
}

export function ago(iso) {
  if (!iso) return '';
  const s = Math.floor((Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 45) return 'just now';
  if (s < 90) return '1 min ago';
  if (s < 3600) return `${Math.floor(s / 60)} mins ago`;
  if (s < 7200) return '1 hour ago';
  if (s < 86400) return `${Math.floor(s / 3600)} hours ago`;
  return `${Math.floor(s / 86400)} days ago`;
}

export function toLocalInput(d) {
  const pad = (n) => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function minBookingTime() {
  const d = new Date(Date.now() + 5 * 60000);
  return toLocalInput(d);
}

export function initials(name) {
  return (name || '')
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0].toUpperCase())
    .join('') || '?';
}

export function displayName(user) {
  if (!user) return '';
  if (user.first_name || user.last_name) {
    return `${user.first_name || ''} ${user.last_name || ''}`.trim();
  }
  return user.username || '';
}
