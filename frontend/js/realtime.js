/* Real-time WebSocket client for FacultyConnect using Django Channels. */
const Realtime = (() => {
  let ws = null;
  let reconnectTimer = null;
  let reconnectAttempts = 0;
  const maxReconnectDelay = 10000;
  const listeners = new Map(); // eventName -> Set of callback functions
  let manualDisconnect = false;

  function getWsUrl() {
    if (window.FC_CONFIG && window.FC_CONFIG.WS_BASE) {
      return window.FC_CONFIG.WS_BASE;
    }
    const apiBase = (window.FC_CONFIG && window.FC_CONFIG.API_BASE) || 'http://127.0.0.1:8000/api';
    const loc = new URL(apiBase, window.location.href);
    const protocol = loc.protocol === 'https:' ? 'wss:' : 'ws:';
    return `${protocol}//${loc.host}/ws/events/`;
  }

  function emit(event, data) {
    const handlers = listeners.get(event);
    if (handlers) {
      handlers.forEach((fn) => {
        try { fn(data); } catch (err) { console.error(`Error in realtime handler for ${event}:`, err); }
      });
    }
    const allHandlers = listeners.get('*');
    if (allHandlers) {
      allHandlers.forEach((fn) => {
        try { fn(event, data); } catch (err) { console.error('Error in wildcard realtime handler:', err); }
      });
    }
  }

  function connect() {
    if (!Auth.access) return;
    if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
      return;
    }

    manualDisconnect = false;
    clearTimeout(reconnectTimer);

    const baseUrl = getWsUrl();
    const url = `${baseUrl}?token=${encodeURIComponent(Auth.access)}`;

    try {
      ws = new WebSocket(url);
    } catch (e) {
      scheduleReconnect();
      return;
    }

    ws.onopen = () => {
      reconnectAttempts = 0;
      emit('connection_changed', { connected: true });
    };

    ws.onmessage = (messageEvent) => {
      try {
        const payload = JSON.parse(messageEvent.data);
        const { event, data } = payload;
        if (event) {
          emit(event, data);
        }
      } catch (err) {
        console.error('Failed to parse WebSocket message:', err);
      }
    };

    ws.onclose = (closeEvent) => {
      ws = null;
      emit('connection_changed', { connected: false, code: closeEvent.code });
      if (!manualDisconnect && Auth.access) {
        // If closed with 4001 (unauthorized / expired token), attempt token refresh before reconnecting
        if (closeEvent.code === 4001 && typeof refreshToken === 'function') {
          refreshToken().then((success) => {
            if (success) connect();
            else scheduleReconnect();
          });
        } else {
          scheduleReconnect();
        }
      }
    };

    ws.onerror = () => {
      if (ws) ws.close();
    };
  }

  function scheduleReconnect() {
    if (manualDisconnect || !Auth.access) return;
    clearTimeout(reconnectTimer);
    const delay = Math.min(1000 * Math.pow(1.5, reconnectAttempts), maxReconnectDelay);
    reconnectAttempts++;
    reconnectTimer = setTimeout(() => {
      connect();
    }, delay);
  }

  function disconnect() {
    manualDisconnect = true;
    clearTimeout(reconnectTimer);
    if (ws) {
      ws.close();
      ws = null;
    }
    emit('connection_changed', { connected: false });
  }

  function send(data) {
    if (ws && ws.readyState === WebSocket.OPEN) {
      ws.send(JSON.stringify(data));
      return true;
    }
    return false;
  }

  function on(event, callback) {
    if (!listeners.has(event)) {
      listeners.set(event, new Set());
    }
    listeners.get(event).add(callback);
    return () => off(event, callback);
  }

  function off(event, callback) {
    const handlers = listeners.get(event);
    if (handlers) {
      handlers.delete(callback);
      if (handlers.size === 0) listeners.delete(event);
    }
  }

  function subscribeQueue(facultyId) {
    return send({ action: 'subscribe_queue', faculty_id: facultyId });
  }

  function unsubscribeQueue(facultyId) {
    return send({ action: 'unsubscribe_queue', faculty_id: facultyId });
  }

  function isConnected() {
    return !!(ws && ws.readyState === WebSocket.OPEN);
  }

  return {
    connect,
    disconnect,
    send,
    on,
    off,
    subscribeQueue,
    unsubscribeQueue,
    isConnected,
  };
})();

