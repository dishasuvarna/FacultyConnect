import React, { useCallback, useEffect, useRef, useState } from 'react';
import { API } from '../api/endpoints';
import { useToast } from './Toast';

const PING_EVERY_MS = 5 * 60 * 1000;

/**
 * Optional "I am on campus" signal for faculty.
 *
 * - Opt-in, and can be switched off at any time (the server then erases the last answer).
 * - Only the inside/outside result is kept on the server, never coordinates.
 * - Stays completely quiet while a phone is not allowed (class, meeting, exam duty,
 *   admin-declared exam windows): the server says so via `phone_free_now`, and the browser
 *   location is not even requested then.
 * - Silence is never treated as "absent": students keep seeing the faculty member's own
 *   status and timetable. A browser can only report while this app is open.
 */
export function PresenceSharing() {
  const toast = useToast();
  const [info, setInfo] = useState(null);
  const [busy, setBusy] = useState(false);
  const infoRef = useRef(null);
  infoRef.current = info;

  const refresh = useCallback(async () => {
    try {
      setInfo(await API.myPresence());
    } catch {
      /* the card simply stays hidden if the server does not support it */
    }
  }, []);

  const sendPing = useCallback(async () => {
    const cur = infoRef.current;
    if (!cur?.share_location || !cur.configured || cur.phone_free_now) return;
    if (!('geolocation' in navigator)) return;
    navigator.geolocation.getCurrentPosition(
      async (pos) => {
        try {
          await API.sendPresencePing({
            lat: pos.coords.latitude,
            lng: pos.coords.longitude,
            accuracy: pos.coords.accuracy,
          });
        } catch {
          /* a missed ping is harmless */
        }
        refresh();
      },
      () => {},
      { enableHighAccuracy: false, maximumAge: 60000, timeout: 15000 }
    );
  }, [refresh]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  useEffect(() => {
    if (!info?.share_location) return undefined;
    sendPing();
    const id = setInterval(() => {
      refresh().then(sendPing);
    }, PING_EVERY_MS);
    return () => clearInterval(id);
  }, [info?.share_location, refresh, sendPing]);

  if (!info) return null;

  const toggle = async () => {
    setBusy(true);
    try {
      setInfo(await API.setPresenceSharing(!info.share_location));
      toast(info.share_location ? 'Location sharing is off. Nothing is kept.' : 'Location sharing is on.');
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="panel" style={{ marginTop: 18, padding: 14 }}>
      <h3 style={{ fontSize: 15, margin: '0 0 6px' }}>Campus presence (optional)</h3>
      <p style={{ margin: '0 0 8px', fontSize: 13, color: 'var(--muted)' }}>
        Lets students see "On campus" without you changing your status. Only inside/outside
        campus is kept, never your coordinates. It pauses by itself during classes, meetings,
        exam duty and phone-free exam windows, and a silent phone is never shown as absent.
      </p>
      {!info.configured ? (
        <small>The administrator has not set up campus zones yet.</small>
      ) : (
        <>
          <label style={{ display: 'flex', gap: 8, alignItems: 'center', fontSize: 14 }}>
            <input type="checkbox" checked={info.share_location} onChange={toggle} disabled={busy} />
            Share whether I am on campus
          </label>
          {info.share_location && (
            <div style={{ marginTop: 8, fontSize: 13 }}>
              <b>{info.label}</b>
              {info.reason ? ` · ${info.reason}` : ''}
              {info.phone_free_now && (
                <div style={{ color: 'var(--muted)' }}>Phone-free period: nothing is being recorded.</div>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}
