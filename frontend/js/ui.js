/* Small UI helpers shared by every page. */
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
));

const ICONS = {
  board: '<rect width="7" height="7" x="3" y="3" rx="1"/><rect width="7" height="7" x="14" y="3" rx="1"/><rect width="7" height="7" x="14" y="14" rx="1"/><rect width="7" height="7" x="3" y="14" rx="1"/>',
  ticket: '<path d="M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2Z"/><path d="M13 5v2"/><path d="M13 17v2"/><path d="M13 11v2"/>',
  user: '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
  queue: '<line x1="10" x2="21" y1="6" y2="6"/><line x1="10" x2="21" y1="12" y2="12"/><line x1="10" x2="21" y1="18" y2="18"/><path d="M4 6h1v4"/><path d="M4 10h2"/><path d="M6 18H4c0-1 2-2 2-3s-1-1.5-2-1"/>',
  radio: '<circle cx="12" cy="12" r="2"/><path d="M16.24 7.76a6 6 0 0 1 0 8.49m-8.48-.01a6 6 0 0 1 0-8.49m11.31-2.82a10 10 0 0 1 0 14.14m-14.14 0a10 10 0 0 1 0-14.14"/>',
  dashboard: '<rect width="7" height="9" x="3" y="3" rx="1"/><rect width="7" height="5" x="14" y="3" rx="1"/><rect width="7" height="9" x="14" y="12" rx="1"/><rect width="7" height="5" x="3" y="16" rx="1"/>',
  logout: '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" x2="9" y1="12" y2="12"/>',
  search: '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
  x: '<path d="M18 6 6 18"/><path d="m6 6 12 12"/>',
  check: '<path d="M20 6 9 17l-5-5"/>',
  clock: '<circle cx="12" cy="12" r="10"/><polyline points="12 6 12 12 16 14"/>',
  trash: '<path d="M3 6h18"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6"/><path d="M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
  pencil: '<path d="M17 3a2.85 2.83 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/>',
  eye: '<path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/>',
  pin: '<path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="3"/>',
  calendar: '<rect width="18" height="18" x="3" y="4" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>',
  plus: '<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>',
};
const icon = (name, size = 18) =>
  `<svg class="icon" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICONS[name] || ''}</svg>`;

const STATUS = {
  AVAILABLE: { label: 'Available', cls: 'st-available', hint: 'Students can walk in' },
  IN_CLASS: { label: 'In class', cls: 'st-class', hint: 'Teaching right now' },
  IN_MEETING: { label: 'In meeting', cls: 'st-meeting', hint: 'In a meeting' },
  BUSY: { label: 'Busy', cls: 'st-busy', hint: 'Please book a slot' },
  OFFLINE: { label: 'Offline', cls: 'st-offline', hint: 'Not on campus' },
};
const STATUS_ORDER = ['AVAILABLE', 'IN_CLASS', 'IN_MEETING', 'BUSY', 'OFFLINE'];
const statusMeta = (s) => STATUS[s] || STATUS.OFFLINE;
const lamp = (s) => `<span class="lamp ${statusMeta(s).cls}" aria-hidden="true"></span>`;

const APPT = {
  PENDING: { label: 'Pending', cls: 'ap-pending' },
  APPROVED: { label: 'Approved', cls: 'ap-approved' },
  REJECTED: { label: 'Rejected', cls: 'ap-rejected' },
  COMPLETED: { label: 'Completed', cls: 'ap-completed' },
  SERVING: { label: 'Serving now', cls: 'ap-approved' },
  CANCELLED: { label: 'Cancelled', cls: 'ap-rejected' },
  NO_SHOW: { label: 'No-show', cls: 'ap-rejected' },
};
const apptChip = (s) => `<span class="chip ${(APPT[s] || APPT.PENDING).cls}">${(APPT[s] || APPT.PENDING).label}</span>`;
const isActive = (a) => a.status === 'PENDING' || a.status === 'APPROVED' || a.status === 'SERVING';

const fmtDateTime = (iso) => new Date(iso).toLocaleString([], {
  weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit',
});
function ago(iso) {
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000));
  if (s < 45) return 'just now';
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 86400) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} d ago`;
}
const initials = (name) => (name || '?').replace(/^(dr|prof)\.?\s+/i, '').split(/\s+/).slice(0, 2).map((w) => w[0]).join('').toUpperCase();
const displayName = (u) => [u.first_name, u.last_name].filter(Boolean).join(' ') || u.username;

/* Toasts */
function toast(message, type = 'ok') {
  const host = document.getElementById('toasts');
  const el = document.createElement('div');
  el.className = `toast ${type}`;
  el.textContent = message;
  host.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

/* Modal built on <dialog>: focus trap and Esc come for free. */
const Modal = {
  el: null,
  open(html, { onMount, wide = false } = {}) {
    this.el = this.el || document.getElementById('modal');
    this.el.className = wide ? 'wide' : '';
    this.el.innerHTML = `<div class="modal-body">${html}</div>`;
    if (!this.el.open) this.el.showModal();
    this.el.querySelectorAll('[data-close]').forEach((b) => b.addEventListener('click', () => this.close()));
    onMount && onMount(this.el);
    const first = this.el.querySelector('[autofocus], input, textarea, select, button.primary');
    first && first.focus();
  },
  close() { this.el && this.el.open && this.el.close(); },
  confirm({ title, text, action, danger = false }) {
    return new Promise((resolve) => {
      this.open(`
        <h2>${esc(title)}</h2><p class="muted">${esc(text)}</p>
        <div class="modal-actions">
          <button class="btn" data-close>Keep it</button>
          <button class="btn ${danger ? 'danger' : 'primary'}" id="confirm-yes">${esc(action)}</button>
        </div>`);
      this.el.querySelector('#confirm-yes').addEventListener('click', () => { this.close(); resolve(true); });
      this.el.addEventListener('close', () => resolve(false), { once: true });
    });
  },
};

const emptyState = (title, text) => `<div class="empty"><strong>${esc(title)}</strong><p>${esc(text)}</p></div>`;

/* datetime-local helpers */
const pad = (n) => String(n).padStart(2, '0');
function toLocalInput(d) {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}
const minBookingTime = () => toLocalInput(new Date(Date.now() + 10 * 60000));

/* Shared page pieces */
const Pages = {};

const pageHead = (title, sub, live = true) => `
  <header class="page-head">
    <div><h1>${esc(title)}</h1>${sub ? `<p>${esc(sub)}</p>` : ''}</div>
    ${live ? '<span class="live" title="This page refreshes on its own"><i></i><span id="live-text">Live</span></span>' : ''}
  </header>`;

const errorBox = (message) => emptyState('This page could not load', message);

/* A faculty "door sign". `f` is an item from /api/availability/. */
function plateMarkup(f, { flash = false, badge = '', foot = '' } = {}) {
  const st = statusMeta(f.status);
  const name = f.faculty_name || f.faculty_username;
  return `
  <article class="plate ${f.status === 'OFFLINE' ? 'dim' : ''} ${flash ? 'flash' : ''}" data-id="${f.faculty}">
    <div class="plate-top">
      <span class="cabin">${icon('pin', 14)}${esc(f.cabin_number || 'Cabin not set')}</span>
      <span class="state">${lamp(f.status)}${st.label}</span>
    </div>
    <div class="plate-body">
      <h3>${esc(name)}</h3>
      <div class="role">${esc(f.designation || f.department || 'Faculty')}</div>
      ${f.message ? `<div class="plate-note">${esc(f.message)}</div>` : `<div class="plate-note none">${st.hint}</div>`}
      ${badge}
    </div>
    <div class="plate-foot"><small>Updated ${ago(f.updated_at)}</small>${foot}</div>
  </article>`;
}

/* Approve / reject / complete buttons for an appointment row. */
function decisionButtons(a, size = 'sm') {
  const b = (to, label, cls) => `<button class="btn ${size} ${cls}" data-act="status" data-id="${a.id}" data-to="${to}">${label}</button>`;
  if (a.status === 'PENDING') return b('APPROVED', 'Approve', 'ok') + b('REJECTED', 'Reject', 'no');
  if (a.status === 'APPROVED') return b('COMPLETED', 'Mark done', 'primary') + b('NO_SHOW', 'No-show', 'no') + b('REJECTED', 'Reject', 'no');
  if (a.status === 'SERVING') return b('COMPLETED', 'Done', 'primary') + b('SKIP', 'Skip', '') + b('NO_SHOW', 'No-show', 'no');
  return '';
}

async function changeStatus(id, to, who) {
  if (to === 'SKIP') await API.skipAppointment(id);
  else await API.updateAppointment(id, { status: to });
  const verb = { APPROVED: 'Approved', REJECTED: 'Rejected', COMPLETED: 'Marked done', NO_SHOW: 'Marked no-show', SKIP: 'Skipped' }[to];
  toast(`${verb}: ${who}`);
}
