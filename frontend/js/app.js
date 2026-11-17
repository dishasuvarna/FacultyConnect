/* Router + app shell. Everything is hash-routed: #/board, #/desk, #/overview ... */
const NAV = {
  STUDENT: [
    { path: 'board', label: 'Faculty board', icon: 'board' },
    { path: 'tickets', label: 'My tokens', icon: 'ticket' },
    { path: 'profile', label: 'Profile', icon: 'user' },
  ],
  FACULTY: [
    { path: 'desk', label: 'My desk', icon: 'radio' },
    { path: 'history', label: 'All requests', icon: 'queue' },
    { path: 'profile', label: 'Profile', icon: 'user' },
  ],
  ADMIN: [
    { path: 'overview', label: 'Overview', icon: 'dashboard' },
    { path: 'directory', label: 'Faculty', icon: 'users' },
    { path: 'students', label: 'Students', icon: 'board' },
    { path: 'appointments', label: 'Appointments', icon: 'queue' },
    { path: 'profile', label: 'Profile', icon: 'user' },
  ],
};
const HOME = { STUDENT: 'board', FACULTY: 'desk', ADMIN: 'overview' };

let routeToken = 0;
let cleanups = [];
let shellFor = null; // username the shell was built for

function buildShell(user) {
  const items = NAV[user.role];
  const links = (cls) => items.map((n) => `<a href="#/${n.path}" data-path="${n.path}">${icon(n.icon, cls)}<span>${n.label}</span></a>`).join('');
  const roleLabel = user.role === 'FACULTY' ? (user.designation || 'Faculty') : user.role[0] + user.role.slice(1).toLowerCase();
  document.getElementById('root').innerHTML = `
    <div class="app">
      <aside class="sidebar">
        <div class="brand"><span class="brand-mark"></span>FacultyConnect</div>
        <nav class="nav" aria-label="Main">${links(20)}</nav>
        <div class="me">
          <div class="me-row"><span class="avatar" id="me-av"></span><div><b id="me-name"></b><small id="me-role">${esc(roleLabel)}</small></div></div>
          <button class="btn sm" id="logout">${icon('logout', 16)}Sign out</button>
        </div>
      </aside>
      <main class="main" id="main">
        <div class="mobile-bar"><div class="brand"><span class="brand-mark" style="width:26px;height:30px"></span>FacultyConnect</div>
          <button class="btn sm" id="logout-m">${icon('logout', 16)}Sign out</button></div>
        <div id="page"></div>
      </main>
      <nav class="bottom-nav" aria-label="Main">${links(20)}</nav>
    </div>`;
  const out = () => {
    if (typeof Realtime !== 'undefined') Realtime.disconnect();
    Auth.clear();
    shellFor = null;
    location.hash = '';
    mount();
  };
  document.getElementById('logout').addEventListener('click', out);
  document.getElementById('logout-m').addEventListener('click', out);
  refreshUser();
  shellFor = user.username;
}

function refreshUser() {
  const user = Auth.user; if (!user) return;
  const av = document.getElementById('me-av'); if (!av) return;
  av.textContent = initials(displayName(user));
  document.getElementById('me-name').textContent = displayName(user);
}

async function mount() {
  cleanups.forEach((fn) => fn()); cleanups = [];
  const token = ++routeToken;
  const user = Auth.user;

  if (!user || !Auth.access) {
    if (typeof Realtime !== 'undefined') Realtime.disconnect();
    shellFor = null;
    renderLogin(() => { location.hash = `#/${HOME[Auth.user.role]}`; mount(); });
    return;
  }
  const allowed = NAV[user.role].map((n) => n.path);
  let route = location.hash.replace(/^#\/?/, '').split('?')[0];
  if (!allowed.includes(route)) { location.hash = `#/${HOME[user.role]}`; return; } // hashchange re-mounts

  if (shellFor !== user.username) buildShell(user);
  if (typeof Realtime !== 'undefined' && !Realtime.isConnected()) {
    Realtime.connect();
  }
  document.querySelectorAll('[data-path]').forEach((a) => (a.dataset.path === route ? a.setAttribute('aria-current', 'page') : a.removeAttribute('aria-current')));

  const holder = document.createElement('div');
  document.getElementById('page').replaceChildren(holder);
  const ctx = {
    root: holder, user,
    alive: () => token === routeToken,
    refreshUser,
    markFresh() {
      const el = document.getElementById('live-text');
      if (el) {
        const isWs = typeof Realtime !== 'undefined' && Realtime.isConnected();
        const mode = isWs ? '⚡ WebSocket Live' : 'Polling';
        el.textContent = `${mode}, updated ${new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })}`;
      }
    },
    onRealtime(event, fn) {
      if (typeof Realtime === 'undefined') return () => {};
      const unsub = Realtime.on(event, (...args) => {
        if (token !== routeToken) return;
        fn(...args);
      });
      cleanups.push(unsub);
      return unsub;
    },
    poll(fn, ms = FC_CONFIG.POLL_MS) {
      const id = setInterval(() => {
        if (document.hidden || token !== routeToken) return;
        // When websocket is active, poll less frequently as background reconciliation
        if (typeof Realtime !== 'undefined' && Realtime.isConnected() && Math.random() > 0.25) return;
        fn().catch(() => { /* a missed poll is fine, the next one retries */ });
      }, ms);
      cleanups.push(() => clearInterval(id));
    },
  };

  // Re-render live indicator whenever websocket connects or disconnects
  if (typeof Realtime !== 'undefined') {
    const unsubStatus = Realtime.on('connection_changed', () => ctx.markFresh());
    cleanups.push(unsubStatus);
  }
  try { await Pages[route](ctx); }
  catch (e) { holder.innerHTML = errorBox(e.message); }
  window.scrollTo(0, 0);
}

window.addEventListener('hashchange', mount);
window.addEventListener('DOMContentLoaded', mount);
