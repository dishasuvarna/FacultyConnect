/* HTTP client for FacultyConnect: JWT handling, automatic refresh, error formatting */

// By default the browser talks to the Vite dev server, which proxies /api and /ws to Django
// (see vite.config.js). Set VITE_API_BASE / VITE_WS_BASE (e.g. in frontend/.env) to point at a
// backend hosted elsewhere, e.g. VITE_API_BASE=https://api.example.com/api
const wsProtocol = window.location.protocol === 'https:' ? 'wss' : 'ws';

export const FC_CONFIG = {
  API_BASE: import.meta.env.VITE_API_BASE || '/api',
  WS_BASE: import.meta.env.VITE_WS_BASE || `${wsProtocol}://${window.location.host}/ws/events/`,
  POLL_MS: 8000,
};

export const Auth = {
  get access() {
    return localStorage.getItem('fc_access');
  },
  get refresh() {
    return localStorage.getItem('fc_refresh');
  },
  get user() {
    try {
      return JSON.parse(localStorage.getItem('fc_user'));
    } catch {
      return null;
    }
  },
  getUser() {
    try {
      return JSON.parse(localStorage.getItem('fc_user'));
    } catch {
      return null;
    }
  },
  save({ access, refresh, user }) {
    if (access) localStorage.setItem('fc_access', access);
    if (refresh) localStorage.setItem('fc_refresh', refresh);
    if (user) localStorage.setItem('fc_user', JSON.stringify(user));
  },
  clear() {
    ['fc_access', 'fc_refresh', 'fc_user'].forEach((k) => localStorage.removeItem(k));
  },
};

export class ApiError extends Error {
  constructor(message, status = 0, data = null) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

export function flattenErrors(data) {
  if (!data) return '';
  if (typeof data === 'string') return data;
  if (Array.isArray(data)) return data.map(flattenErrors).join(' ');
  if (data.detail) return flattenErrors(data.detail);
  return Object.entries(data)
    .map(([field, msg]) => {
      const text = flattenErrors(msg);
      return field === 'non_field_errors' ? text : `${field.replace(/_/g, ' ')}: ${text}`;
    })
    .join(' ');
}

let refreshing = null;
export async function refreshToken() {
  if (!Auth.refresh) return false;
  refreshing =
    refreshing ||
    fetch(`${FC_CONFIG.API_BASE}/accounts/token/refresh/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh: Auth.refresh }),
    })
      .then(async (res) => {
        if (!res.ok) return false;
        const data = await res.json();
        Auth.save({ access: data.access, refresh: data.refresh || Auth.refresh });
        return true;
      })
      .catch(() => false)
      .finally(() => {
        refreshing = null;
      });
  return refreshing;
}

export async function request(path, { method = 'GET', body, auth = true, retry = true, headers: extraHeaders = {} } = {}) {
  const isFormData = typeof FormData !== 'undefined' && body instanceof FormData;
  const headers = { ...(isFormData ? {} : { 'Content-Type': 'application/json' }), ...extraHeaders };
  if (auth && Auth.access) headers.Authorization = `Bearer ${Auth.access}`;

  let res;
  try {
    res = await fetch(FC_CONFIG.API_BASE + path, {
      method,
      headers,
      body: body !== undefined ? (isFormData ? body : JSON.stringify(body)) : undefined,
    });
  } catch {
    throw new ApiError(
      'Cannot reach the server. Make sure the backend is running on http://127.0.0.1:8000 and try again.'
    );
  }

  if (res.status === 401 && auth && retry) {
    if (await refreshToken()) {
      return request(path, { method, body, auth, retry: false, headers: extraHeaders });
    }
    Auth.clear();
    window.location.hash = '#/login';
    throw new ApiError('Your session ended. Sign in again.', 401);
  }

  if (res.status === 204) return null;

  let data = null;
  try {
    data = await res.json();
  } catch {
    /* empty response */
  }

  if (!res.ok) {
    throw new ApiError(flattenErrors(data) || `Request failed (${res.status}).`, res.status, data);
  }

  return data;
}

export const qs = (params = {}) => {
  const q = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') q.set(k, v);
  });
  const s = q.toString();
  return s ? `?${s}` : '';
};
