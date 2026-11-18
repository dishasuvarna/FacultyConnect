/* HTTP client for FacultyConnect: JWT handling, automatic refresh, error formatting */

export const FC_CONFIG = {
  API_BASE: 'http://127.0.0.1:8000/api',
  WS_BASE: 'ws://127.0.0.1:8000/ws/events/',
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

export async function request(path, { method = 'GET', body, auth = true, retry = true } = {}) {
  const headers = { 'Content-Type': 'application/json' };
  if (auth && Auth.access) headers.Authorization = `Bearer ${Auth.access}`;

  let res;
  try {
    res = await fetch(FC_CONFIG.API_BASE + path, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(
      `Cannot reach the server at ${FC_CONFIG.API_BASE}. Start the backend and try again.`
    );
  }

  if (res.status === 401 && auth && retry) {
    if (await refreshToken()) {
      return request(path, { method, body, auth, retry: false });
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
