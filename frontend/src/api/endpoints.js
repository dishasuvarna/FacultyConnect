import { ApiError, Auth, qs, request } from './client';

export const API = {
  // Accounts
  login: (username, password) =>
    request('/accounts/login/', { method: 'POST', auth: false, body: { username, password } }).catch(
      (e) => {
        if (e.status === 401) {
          throw new ApiError(
            'That ID and password do not match. Check your VTU ID / USN and Aadhaar number.',
            401
          );
        }
        throw e;
      }
    ),
  register: (d) => request('/accounts/register/', { method: 'POST', auth: false, body: d }),
  profile: () => request('/accounts/profile/'),
  updateProfile: (d) => request('/accounts/profile/', { method: 'PATCH', body: d }),
  changePassword: (d) => request('/accounts/password/change/', { method: 'POST', body: d }),
  faculty: (p) => request(`/accounts/faculty/${qs(p)}`),

  // Availability
  availability: (p) => request(`/availability/${qs(p)}`),
  myPresence: () => request('/availability/me/presence/'),
  setPresenceSharing: (share) =>
    request('/availability/me/presence/', { method: 'PATCH', body: { share_location: share } }),
  sendPresencePing: (d) => request('/availability/me/presence/', { method: 'POST', body: d }),
  noDeviceWindows: () => request('/availability/no-device-windows/'),
  createNoDeviceWindow: (d) => request('/availability/no-device-windows/', { method: 'POST', body: d }),
  myAvailability: () => request('/availability/me/'),
  setMyAvailability: (d) => request('/availability/me/', { method: 'PATCH', body: d }),

  // Appointments & Queue
  appointments: (p) => request(`/appointments/${qs(p)}`),
  createAppointment: (d) => request('/appointments/', { method: 'POST', body: d }),
  updateAppointment: (id, d) => request(`/appointments/${id}/`, { method: 'PATCH', body: d }),
  deleteAppointment: (id) => request(`/appointments/${id}/`, { method: 'DELETE' }),
  slots: (p) => request(`/appointments/slots/${qs(p)}`),
  checkIn: (id) => request(`/appointments/${id}/check-in/`, { method: 'POST' }),
  cancelAppointment: (id) => request(`/appointments/${id}/cancel/`, { method: 'POST' }),
  holdPlace: (id, hold) =>
    request(`/appointments/${id}/hold/`, { method: 'POST', body: { hold } }),
  moveToNextSlot: (id) => request(`/appointments/${id}/move-to-next-slot/`, { method: 'POST' }),
  followUp: (id, minutes, note) =>
    request(`/appointments/${id}/follow-up/`, { method: 'POST', body: { minutes, note } }),
  durationHint: (faculty, reason) =>
    request(`/appointments/duration-hint/?faculty=${faculty}&reason=${encodeURIComponent(reason || '')}`),
  extendAppointment: (id, minutes) =>
    request(`/appointments/${id}/extend/`, { method: 'POST', body: { minutes } }),
  skipAppointment: (id) => request(`/appointments/${id}/skip/`, { method: 'POST' }),
  callNext: () => request('/appointments/queue/call-next/', { method: 'POST' }),
  queue: (facultyId) =>
    request(facultyId ? `/appointments/queue/${facultyId}/` : '/appointments/queue/'),
  qrCheckIn: (token) =>
    request('/appointments/check-in-token/', { method: 'POST', body: { token } }),
  submitFeedback: (id, d) => request(`/appointments/${id}/feedback/`, { method: 'POST', body: d }),
  analytics: () => request('/appointments/analytics/'),

  // Intelligent requests
  intelligentRequests: () => request('/requests/'),
  createIntelligentRequest: (d, key) => request('/requests/', { method: 'POST', body: d, headers: { 'Idempotency-Key': key } }),
  updateIntelligentRequest: (id, d) => request(`/requests/${id}/`, { method: 'PATCH', body: d }),
  academicAssistant: () => request('/academic-assistant/'),
  generateAcademicArtifact: (formData) => request('/academic-assistant/', { method: 'POST', body: formData }),

  // Admin User Directory
  users: (p) => request(`/accounts/users/${qs(p)}`),
  createUser: (d) => request('/accounts/users/', { method: 'POST', body: d }),
  updateUser: (id, d) => request(`/accounts/users/${id}/`, { method: 'PATCH', body: d }),
  deleteUser: (id) => request(`/accounts/users/${id}/`, { method: 'DELETE' }),

  // Timetable
  timetable: (facultyId, p) => request(`/timetable/faculty/${facultyId}/${qs(p)}`),
  myTimetable: (p) => request(`/timetable/me/${qs(p)}`),
  createMyTimetable: (d) => request('/timetable/me/', { method: 'POST', body: d }),
  updateMyTimetable: (id, d) => request(`/timetable/me/${id}/`, { method: 'PATCH', body: d }),
  deleteMyTimetable: (id) => request(`/timetable/me/${id}/`, { method: 'DELETE' }),
  facultyFreeSlots: (facultyId, p) => request(`/timetable/faculty/${facultyId}/free-slots/${qs(p)}`),
  substitutions: () => request('/timetable/substitutions/'),
  suggestSubstitutes: (p) => request(`/timetable/substitutions/suggestions/${qs(p)}`),
  createSubstitution: (d) => request('/timetable/substitutions/', { method: 'POST', body: d }),
  updateSubstitution: (id, d) => request(`/timetable/substitutions/${id}/`, { method: 'PATCH', body: d }),
  periodSwaps: () => request('/timetable/period-swaps/'),
  suggestPeriodSwaps: (p) => request(`/timetable/period-swaps/suggestions/${qs(p)}`),
  createPeriodSwap: (d) => request('/timetable/period-swaps/', { method: 'POST', body: d }),
  updatePeriodSwap: (id, d) => request(`/timetable/period-swaps/${id}/`, { method: 'PATCH', body: d }),

  // Notifications
  notifications: (p) => request(`/notifications/${qs(p)}`),
  unreadNotificationCount: () => request('/notifications/?unread=true'),
  markNotificationRead: (id) => request(`/notifications/${id}/read/`, { method: 'POST' }),
  markAllNotificationsRead: () => request('/notifications/read-all/', { method: 'POST' }),
  notificationPreferences: () => request('/notifications/preferences/'),
  updateNotificationPreferences: (d) =>
    request('/notifications/preferences/', { method: 'PATCH', body: d }),
};
