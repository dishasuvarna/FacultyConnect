import { Auth, FC_CONFIG, refreshToken } from './client';

export const Realtime = (() => {
  let ws = null;
  let reconnectTimer = null;
  let reconnectAttempts = 0;
  const maxReconnectDelay = 10000;
  const listeners = new Map();
  let manualDisconnect = false;

  function emit(event, data) {
    const handlers = listeners.get(event);
    if (handlers) {
      handlers.forEach((fn) => {
        try {
          fn(data);
        } catch (err) {
          console.error(`Error in realtime handler for ${event}:`, err);
        }
      });
    }
    const allHandlers = listeners.get('*');
    if (allHandlers) {
      allHandlers.forEach((fn) => {
        try {
          fn(event, data);
        } catch (err) {
          console.error('Error in wildcard realtime handler:', err);
        }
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

    const baseUrl = FC_CONFIG.WS_BASE || 'ws://127.0.0.1:8000/ws/events/';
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
        if (closeEvent.code === 4001) {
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
      if (handlers.size === 0) {
        listeners.delete(event);
      }
    }
  }

  function isConnected() {
    return Boolean(ws && ws.readyState === WebSocket.OPEN);
  }

  // Subscribe to connect / disconnect changes. Fires once with the current state,
  // then on every change. Returns an unsubscribe function.
  function onWsStatus(callback) {
    callback(isConnected());
    return on('connection_changed', (info) => callback(Boolean(info && info.connected)));
  }

  return {
    connect,
    disconnect,
    on,
    off,
    isConnected,
    onWsStatus,
  };
})();
