import React, { useEffect, useState } from 'react';
import { API } from '../../api/endpoints';
import { Realtime } from '../../api/realtime';
import { SubstitutionManager } from '../../components/SubstitutionManager';
import { Icon } from '../../components/Icons';
import { PageHeader } from '../../components/Layout';
import { ConfirmModal, Modal } from '../../components/Modal';
import { useToast } from '../../components/Toast';

const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

export function formatTime(t) {
  if (!t) return '';
  const [h, m] = t.split(':');
  const d = new Date();
  d.setHours(Number(h), Number(m), 0, 0);
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: true });
}

export function Timetable({ user }) {
  const [entries, setEntries] = useState([]);
  const [loading, setLoading] = useState(true);
  const [selectedDay, setSelectedDay] = useState('ALL');
  const [addModalOpen, setAddModalOpen] = useState(false);
  const [delTarget, setDelTarget] = useState(null);
  const [saving, setSaving] = useState(false);
  const [formErr, setFormErr] = useState('');
  const toast = useToast();

  const [form, setForm] = useState({
    weekday: 0,
    start_time: '14:10',
    end_time: '15:00',
    entry_type: 'CONSULTATION',
    title: 'Student Consultation Hours',
    room: user?.cabin_number || 'Cabin',
  });

  const loadTimetable = async () => {
    try {
      const data = await API.myTimetable();
      setEntries(data || []);
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadTimetable();
    const off = Realtime.on('timetable_updated', (info) => {
      if ((info?.faculty_ids || []).map(Number).includes(Number(user?.id))) loadTimetable();
    });
    const poll = window.setInterval(loadTimetable, 30000);
    const onFocus = () => { if (document.visibilityState === 'visible') loadTimetable(); };
    document.addEventListener('visibilitychange', onFocus);
    return () => {
      window.clearInterval(poll);
      document.removeEventListener('visibilitychange', onFocus);
      off();
    };
  }, [user?.id]);

  const handleOpenAdd = () => {
    setForm({
      weekday: selectedDay !== 'ALL' ? WEEKDAYS.indexOf(selectedDay) : 0,
      start_time: '14:10',
      end_time: '15:00',
      entry_type: 'CONSULTATION',
      title: 'Student Consultation Hours',
      room: user?.cabin_number || 'Cabin',
    });
    setFormErr('');
    setAddModalOpen(true);
  };

  const handleSaveBlock = async (e) => {
    e.preventDefault();
    setSaving(true);
    setFormErr('');
    try {
      await API.createMyTimetable({
        weekday: Number(form.weekday),
        start_time: form.start_time,
        end_time: form.end_time,
        entry_type: form.entry_type,
        title: form.title.trim(),
        room: form.room.trim(),
      });
      toast('Schedule block saved.');
      setAddModalOpen(false);
      await loadTimetable();
    } catch (err) {
      setFormErr(err.message);
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!delTarget) return;
    try {
      await API.deleteMyTimetable(delTarget.id);
      toast('Schedule block removed.');
      setDelTarget(null);
      await loadTimetable();
    } catch (err) {
      toast(err.message, 'err');
    }
  };

  const daysToShow =
    selectedDay === 'ALL'
      ? [0, 1, 2, 3, 4, 5]
      : [WEEKDAYS.indexOf(selectedDay)];

  const consultCount = entries.filter((e) => e.entry_type === 'CONSULTATION').length;
  const classCount = entries.filter((e) => e.entry_type === 'CLASS').length;
  const meetingCount = entries.filter((e) => e.entry_type === 'MEETING').length;

  return (
    <>
      <PageHeader
        title="My Weekly Timetable"
        lead="Your imported faculty timetable and any consultation blocks you add are shown here. Accepted substitutions and period exchanges refresh automatically."
      />

      <SubstitutionManager user={user} />

      <div className="stats" style={{ marginBottom: 18 }}>
        <div className="stat">
          <div className="n" style={{ color: 'var(--s-class)' }}>
            {classCount}
          </div>
          <div className="l">Teaching classes</div>
        </div>
        <div className="stat">
          <div className="n" style={{ color: 'var(--s-meeting)' }}>
            {meetingCount}
          </div>
          <div className="l">Scheduled meetings</div>
        </div>
        <div className="stat accent">
          <div className="n" style={{ color: 'var(--s-available)' }}>
            {consultCount}
          </div>
          <div className="l">Consultation hours (open to students)</div>
        </div>
      </div>

      <div className="toolbar" style={{ marginBottom: 16 }}>
        <div className="filters">
          <button
            className="pill"
            aria-pressed={selectedDay === 'ALL'}
            onClick={() => setSelectedDay('ALL')}
          >
            All Days <b>{entries.length}</b>
          </button>
          {WEEKDAYS.map((d, idx) => {
            const count = entries.filter((e) => e.weekday === idx).length;
            return (
              <button
                key={d}
                className="pill"
                aria-pressed={selectedDay === d}
                onClick={() => setSelectedDay(d)}
              >
                {d.slice(0, 3)} <b>{count}</b>
              </button>
            );
          })}
        </div>

        <button
          className="btn primary"
          onClick={handleOpenAdd}
          style={{ marginLeft: 'auto', display: 'inline-flex', alignItems: 'center', gap: 6 }}
        >
          <Icon name="plus" size={16} /> Add Schedule Block
        </button>
      </div>

      {loading ? (
        <div className="skeleton" style={{ height: 320 }} />
      ) : (
        <div className="tt-calendar-wrap">
          <div className={`tt-grid ${selectedDay !== 'ALL' ? 'single-day' : ''}`}>
            {daysToShow.map((dayIdx) => {
              const dayName = WEEKDAYS[dayIdx];
              const dayEntries = entries
                .filter((e) => e.weekday === dayIdx)
                .sort((a, b) => a.start_time.localeCompare(b.start_time));

              return (
                <div key={dayIdx} className="tt-day-col">
                  <div className="tt-day-header">
                    <b>{dayName}</b>
                    <span>
                      {dayEntries.length} block{dayEntries.length !== 1 ? 's' : ''}
                    </span>
                  </div>
                  <div className="tt-blocks-list">
                    {dayEntries.length ? (
                      dayEntries.map((b) => {
                        const typeCls =
                          b.entry_type === 'CLASS'
                            ? 'tt-class'
                            : b.entry_type === 'MEETING'
                            ? 'tt-meeting'
                            : 'tt-consult';
                        const typeLabel =
                          b.entry_type === 'CONSULTATION'
                            ? 'Consultation Hours'
                            : b.entry_type === 'MEETING'
                            ? 'Meeting'
                            : 'Class';

                        return (
                          <div key={b.id} className={`tt-block ${typeCls}`}>
                            <div className="tt-time">
                              {formatTime(b.start_time)} – {formatTime(b.end_time)}
                            </div>
                            <div className="tt-title">
                              <b>{b.title || typeLabel}</b>
                            </div>
                            {b.section && <div className="tt-sub">Section: {b.section}</div>}
                            {b.room && <div className="tt-sub">Room: {b.room}</div>}
                            <div className="tt-badge">{typeLabel}</div>
                            {b.source === 'MANUAL' && (
                              <button
                                className="tt-del-btn"
                                title="Delete block"
                                onClick={() => setDelTarget(b)}
                              >
                                &times;
                              </button>
                            )}
                          </div>
                        );
                      })
                    ) : (
                      <div className="tt-empty-day">
                        No scheduled blocks.
                        <br />
                        <small className="muted">Free for walk-ins or consultation</small>
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      )}

      {/* Add Schedule Block Modal */}
      <Modal
        open={addModalOpen}
        onClose={() => setAddModalOpen(false)}
        title="Add Schedule Block"
      >
        <p className="muted small">
          Add designated consultation hours or meetings to your weekly schedule.
        </p>
        <form onSubmit={handleSaveBlock} style={{ marginTop: 14 }}>
          {formErr && <div className="form-error">{formErr}</div>}

          <div className="field">
            <label htmlFor="tt-day">Weekday</label>
            <select
              className="input"
              id="tt-day"
              value={form.weekday}
              onChange={(e) => setForm({ ...form, weekday: Number(e.target.value) })}
              required
            >
              {WEEKDAYS.map((d, i) => (
                <option key={i} value={i}>
                  {d}
                </option>
              ))}
            </select>
          </div>

          <div className="row2">
            <div className="field">
              <label htmlFor="tt-start">Start Time</label>
              <input
                className="input"
                type="time"
                id="tt-start"
                value={form.start_time}
                onChange={(e) => setForm({ ...form, start_time: e.target.value })}
                required
              />
            </div>
            <div className="field">
              <label htmlFor="tt-end">End Time</label>
              <input
                className="input"
                type="time"
                id="tt-end"
                value={form.end_time}
                onChange={(e) => setForm({ ...form, end_time: e.target.value })}
                required
              />
            </div>
          </div>

          <div className="field">
            <label htmlFor="tt-type">Block Type</label>
            <select
              className="input"
              id="tt-type"
              value={form.entry_type}
              onChange={(e) => setForm({ ...form, entry_type: e.target.value })}
              required
            >
              <option value="CONSULTATION">
                Student Consultation / Mentoring (Free for student booking)
              </option>
              <option value="MEETING">Meeting (Blocks appointment booking)</option>
              <option value="CLASS">Class / Lab (Blocks appointment booking)</option>
            </select>
          </div>

          <div className="field">
            <label htmlFor="tt-title">Title / Purpose</label>
            <input
              className="input"
              id="tt-title"
              placeholder="e.g. Student Consultation Hours or Project Guidance"
              value={form.title}
              onChange={(e) => setForm({ ...form, title: e.target.value })}
              required
            />
          </div>

          <div className="field">
            <label htmlFor="tt-room">Room / Cabin</label>
            <input
              className="input"
              id="tt-room"
              placeholder="e.g. CSE-103 or Project Lab"
              value={form.room}
              onChange={(e) => setForm({ ...form, room: e.target.value })}
            />
          </div>

          <div className="modal-actions">
            <button
              type="button"
              className="btn"
              onClick={() => setAddModalOpen(false)}
            >
              Cancel
            </button>
            <button className="btn primary" type="submit" disabled={saving}>
              {saving ? 'Saving...' : 'Save Block'}
            </button>
          </div>
        </form>
      </Modal>

      {/* Confirm Delete Block */}
      <ConfirmModal
        open={!!delTarget}
        title="Delete Schedule Block?"
        message={`Are you sure you want to remove "${delTarget?.title}" (${delTarget?.start_time} - ${delTarget?.end_time}) from your timetable?`}
        confirmText="Delete"
        danger
        onConfirm={handleDelete}
        onClose={() => setDelTarget(null)}
      />
    </>
  );
}
