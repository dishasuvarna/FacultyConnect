/* Talks to the Django API: token storage, automatic refresh, friendly errors. */
const Auth = {
  get access() { return localStorage.getItem('fc_access'); },
  get refresh() { return localStorage.getItem('fc_refresh'); },
  get user() {
    try { return JSON.parse(localStorage.getItem('fc_user')); } catch { return null; }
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

class ApiError extends Error {
  constructor(message, status = 0, data = null) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

function flattenErrors(data) {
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
async function refreshToken() {
  if (!Auth.refresh) return false;
  refreshing = refreshing || fetch(`${FC_CONFIG.API_BASE}/accounts/token/refresh/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ refresh: Auth.refresh }),
  })
    .then(async (res) => {
      if (!res.ok) return false;
      Auth.save(await res.json());
      return true;
    })
    .catch(() => false)
    .finally(() => { refreshing = null; });
  return refreshing;
}

async function request(path, { method = 'GET', body, auth = true, retry = true } = {}) {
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
    throw new ApiError(`Cannot reach the server at ${FC_CONFIG.API_BASE}. Start the backend and try again.`);
  }
  if (res.status === 401 && auth && retry) {
    if (await refreshToken()) return request(path, { method, body, auth, retry: false });
    Auth.clear();
    location.hash = '#/login';
    location.reload();
    throw new ApiError('Your session ended. Sign in again.', 401);
  }
  if (res.status === 204) return null;
  let data = null;
  try { data = await res.json(); } catch { /* empty body */ }
  if (!res.ok) throw new ApiError(flattenErrors(data) || `Request failed (${res.status}).`, res.status, data);
  return data;
}

const qs = (params = {}) => {
  const q = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') q.set(k, v); });
  const s = q.toString();
  return s ? `?${s}` : '';
};

const API = {
  login: (username, password) =>
    request('/accounts/login/', { method: 'POST', auth: false, body: { username, password } })
      .catch((e) => {
        if (e.status === 401) throw new ApiError('That ID and password do not match. Check both and try again.', 401);
        throw e;
      }),
  profile: () => request('/accounts/profile/'),
  updateProfile: (d) => request('/accounts/profile/', { method: 'PATCH', body: d }),
  changePassword: (d) => request('/accounts/password/change/', { method: 'POST', body: d }),
  faculty: (p) => request(`/accounts/faculty/${qs(p)}`),

  availability: (p) => request(`/availability/${qs(p)}`),
  myAvailability: () => request('/availability/me/'),
  setMyAvailability: (d) => request('/availability/me/', { method: 'PATCH', body: d }),

  appointments: (p) => request(`/appointments/${qs(p)}`),
  createAppointment: (d) => request('/appointments/', { method: 'POST', body: d }),
  updateAppointment: (id, d) => request(`/appointments/${id}/`, { method: 'PATCH', body: d }),
  deleteAppointment: (id) => request(`/appointments/${id}/`, { method: 'DELETE' }),
  slots: (p) => request(`/appointments/slots/${qs(p)}`),
  checkIn: (id) => request(`/appointments/${id}/check-in/`, { method: 'POST' }),
  cancelAppointment: (id) => request(`/appointments/${id}/cancel/`, { method: 'POST' }),
  skipAppointment: (id) => request(`/appointments/${id}/skip/`, { method: 'POST' }),
  callNext: () => request('/appointments/queue/call-next/', { method: 'POST' }),
  queue: (facultyId) => request(facultyId ? `/appointments/queue/${facultyId}/` : '/appointments/queue/'),

  // Admin user management
  users: (p) => request(`/accounts/users/${qs(p)}`),
  createUser: (d) => request('/accounts/users/', { method: 'POST', body: d }),
  updateUser: (id, d) => request(`/accounts/users/${id}/`, { method: 'PATCH', body: d }),
  deleteUser: (id) => request(`/accounts/users/${id}/`, { method: 'DELETE' }),
};
