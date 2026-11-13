// Point this at your running Django backend.
window.FC_CONFIG = {
  API_BASE: 'http://127.0.0.1:8000/api',
  WS_BASE: 'ws://127.0.0.1:8000/ws/events/',
  POLL_MS: 8000, // fallback poll interval when WebSockets are unavailable
};
