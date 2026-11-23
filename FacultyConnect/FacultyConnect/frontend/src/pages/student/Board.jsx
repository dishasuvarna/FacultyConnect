import React, { useEffect, useState } from 'react';
import { API } from '../../api/endpoints';
import { Realtime } from '../../api/realtime';
import { DoorPlate } from '../../components/DoorPlate';
import { IntelligentRequests } from '../../components/IntelligentRequests';
import { Icon } from '../../components/Icons';
import { PageHeader } from '../../components/Layout';
import { Modal } from '../../components/Modal';
import { isActive, Lamp, minBookingTime, STATUS, STATUS_ORDER, statusMeta, toLocalInput } from '../../components/StatusLamp';
import { TimetableModal } from '../../components/TimetableModal';
import { useToast } from '../../components/Toast';

export function Board({ user, onNavigate }) {
  const [list, setList] = useState([]);
  const [mine, setMine] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [dept, setDept] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [activeTtFaculty, setActiveTtFaculty] = useState(null);
  const [bookingFaculty, setBookingFaculty] = useState(null);
  const [bookingTime, setBookingTime] = useState('');
  const [bookingReason, setBookingReason] = useState('');
  const [bookingError, setBookingError] = useState('');
  const [suggestedSlots, setSuggestedSlots] = useState([]);
  const [bookingLoading, setBookingLoading] = useState(false);
  const toast = useToast();

  const loadData = async () => {
    try {
      const [avail, appts] = await Promise.all([API.availability(), API.appointments()]);
      setList(avail || []);
      setMine(appts || []);
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();

    const unsubAvail = Realtime.on('availability_updated', (c) => {
      setList((prev) => {
        const idx = prev.findIndex((f) => f.faculty === c.faculty);
        if (idx < 0) return [...prev, c];
        const next = [...prev];
        next[idx] = c;
        return next;
      });
    });

    const unsubAppt = Realtime.on('appointment_created', (a) => {
      if (a.student === user.id) {
        setMine((prev) => [...prev.filter((x) => x.id !== a.id), a]);
      }
    });

    return () => {
      unsubAvail();
      unsubAppt();
    };
  }, []);

  const openBook = (faculty, prefill = null) => {
    setBookingFaculty(faculty);
    setBookingReason('');
    setBookingError('');
    setSuggestedSlots([]);

    let d = new Date(Date.now() + 60 * 60000);
    d.setMinutes(Math.ceil(d.getMinutes() / 15) * 15, 0, 0);

    if (prefill && prefill.dayIdx !== undefined && prefill.timeStr) {
      const targetDay = prefill.dayIdx;
      const now = new Date();
      const currentDay = (now.getDay() + 6) % 7;
      let diff = targetDay - currentDay;
      const [h, m] = prefill.timeStr.split(':');
      if (diff < 0) diff += 7;
      else if (
        diff === 0 &&
        (now.getHours() > Number(h) || (now.getHours() === Number(h) && now.getMinutes() >= Number(m)))
      ) {
        diff += 7;
      }
      const targetDate = new Date(now.getFullYear(), now.getMonth(), now.getDate() + diff);
      targetDate.setHours(Number(h), Number(m), 0, 0);
      d = targetDate;
    }

    setBookingTime(toLocalInput(d));
  };

  const handleBookingSubmit = async (e) => {
    e.preventDefault();
    setBookingLoading(true);
    setBookingError('');
    setSuggestedSlots([]);

    try {
      const res = await API.createAppointment({
        faculty: bookingFaculty.faculty || bookingFaculty.id,
        requested_time: new Date(bookingTime).toISOString(),
        reason: bookingReason.trim(),
      });
      setBookingFaculty(null);
      toast(`Request sent! You are number ${res.queue_position} in line.`);
      onNavigate('tickets');
    } catch (err) {
      setBookingError(err.message);
      if (err.data && err.data.suggested_slots) {
        setSuggestedSlots(err.data.suggested_slots);
      }
    } finally {
      setBookingLoading(false);
    }
  };

  const depts = [...new Set(list.map((f) => f.department).filter(Boolean))].sort();
  const q = search.trim().toLowerCase();
  const base = list.filter(
    (f) =>
      (!dept || f.department === dept) &&
      (!q ||
        `${f.faculty_name} ${f.cabin_number || ''} ${f.designation || ''}`
          .toLowerCase()
          .includes(q))
  );

  const shown = base.filter((f) => statusFilter === 'ALL' || f.status === statusFilter);
  const activeApptMap = new Map(mine.filter(isActive).map((a) => [a.faculty, a]));

  return (
    <>
      <PageHeader
        title="Faculty Board"
        subtitle="See who is in before you walk over. Book a visit and track your place in line."
      />

      <IntelligentRequests user={user} faculty={list} />

      <div className="toolbar">
        <div className="search">
          <Icon name="search" />
          <input
            className="input"
            type="search"
            placeholder="Search by name, cabin, or designation"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        {depts.length > 1 && (
          <select className="input" value={dept} onChange={(e) => setDept(e.target.value)} style={{ width: 'auto' }}>
            <option value="">All departments</option>
            {depts.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
        )}
        <div className="filters" role="group">
          <button
            type="button"
            className="pill"
            aria-pressed={statusFilter === 'ALL'}
            onClick={() => setStatusFilter('ALL')}
          >
            All <b>{base.length}</b>
          </button>
          {STATUS_ORDER.map((s) => (
            <button
              key={s}
              type="button"
              className="pill"
              aria-pressed={statusFilter === s}
              onClick={() => setStatusFilter(s)}
            >
              <Lamp status={s} />
              {STATUS[s].label} <b>{base.filter((f) => f.status === s).length}</b>
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <div className="plates">
          {[1, 2, 3, 4, 5, 6].map((n) => (
            <div key={n} className="skeleton" />
          ))}
        </div>
      ) : (
        <div className="plates">
          {shown.length ? (
            shown.map((f) => {
              const active = activeApptMap.get(f.faculty);
              const badge = active ? (
                <span className="token-badge">
                  <Icon name="ticket" size={14} />
                  Your place: {active.queue_position}
                </span>
              ) : null;

              const actions = (
                <div style={{ display: 'flex', gap: '6px', width: '100%' }}>
                  <button
                    type="button"
                    className="btn sm"
                    title="View weekly timetable"
                    onClick={() => setActiveTtFaculty(f)}
                  >
                    <Icon name="calendar" size={14} />
                    Schedule
                  </button>
                  {active ? (
                    <button
                      type="button"
                      className="btn sm"
                      style={{ flex: 1 }}
                      onClick={() => onNavigate('tickets')}
                    >
                      View token
                    </button>
                  ) : (
                    <button
                      type="button"
                      className={`btn sm ${f.status === 'AVAILABLE' ? 'primary' : ''}`}
                      style={{ flex: 1 }}
                      onClick={() => openBook(f)}
                    >
                      Book a visit
                    </button>
                  )}
                </div>
              );

              return <DoorPlate key={f.faculty} faculty={f} badge={badge} actions={actions} />;
            })
          ) : (
            <div style={{ gridColumn: '1 / -1' }} className="empty">
              <div className="empty-title">No faculty match</div>
              <div className="empty-sub">Clear your search or select another filter.</div>
            </div>
          )}
        </div>
      )}

      {/* Booking Modal */}
      <Modal
        isOpen={Boolean(bookingFaculty)}
        onClose={() => setBookingFaculty(null)}
        title="Book a Visit"
        subtitle="Your request joins the queue. The faculty member approves or rejects it."
      >
        {bookingFaculty && (
          <form onSubmit={handleBookingSubmit}>
            <div className="modal-plate" style={{ alignItems: 'flex-start' }}>
              <div>
                <b>{bookingFaculty.faculty_name}</b>
                <small>
                  {bookingFaculty.designation}
                  {bookingFaculty.cabin_number ? ` • Cabin ${bookingFaculty.cabin_number}` : ''}
                </small>
                <div style={{ marginTop: '8px' }}>
                  <button
                    type="button"
                    className="btn sm"
                    onClick={() => {
                      const f = bookingFaculty;
                      setActiveTtFaculty(f);
                    }}
                    style={{ display: 'inline-flex', alignItems: 'center', gap: '5px' }}
                  >
                    <Icon name="calendar" size={14} />
                    View Professor's Timetable
                  </button>
                </div>
              </div>
              <span className="st-inline">
                <Lamp status={bookingFaculty.status} />
                {statusMeta(bookingFaculty.status).label}
              </span>
            </div>

            {bookingError && (
              <div className="form-error">
                {bookingError}
                {suggestedSlots.length > 0 && (
                  <div style={{ marginTop: '10px', paddingTop: '8px', borderTop: '1px solid rgba(0,0,0,0.1)' }}>
                    <b>💡 Click an alternative free slot to select:</b>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '6px' }}>
                      {suggestedSlots.slice(0, 4).map((slotIso) => {
                        const dt = new Date(slotIso);
                        const label = dt.toLocaleDateString([], {
                          weekday: 'short',
                          month: 'short',
                          day: 'numeric',
                          hour: '2-digit',
                          minute: '2-digit',
                        });
                        return (
                          <button
                            key={slotIso}
                            type="button"
                            className="btn sm"
                            style={{ background: '#fff', border: '1px solid #c93a31', fontSize: '12px', padding: '3px 8px' }}
                            onClick={() => {
                              setBookingTime(toLocalInput(dt));
                              setBookingError('');
                            }}
                          >
                            {label}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            )}

            <div className="field">
              <label htmlFor="b-time">Preferred Time</label>
              <input
                className="input"
                type="datetime-local"
                id="b-time"
                min={minBookingTime()}
                value={bookingTime}
                onChange={(e) => setBookingTime(e.target.value)}
                required
              />
            </div>

            <div className="field">
              <label htmlFor="b-reason">What do you need help with?</label>
              <textarea
                className="input"
                id="b-reason"
                required
                minLength={5}
                maxLength={500}
                placeholder="For example: doubt in DBMS assignment or project guidance"
                value={bookingReason}
                onChange={(e) => setBookingReason(e.target.value)}
                rows={3}
              />
            </div>

            <div className="modal-actions">
              <button type="button" className="btn" onClick={() => setBookingFaculty(null)}>
                Cancel
              </button>
              <button type="submit" className="btn primary" disabled={bookingLoading}>
                {bookingLoading ? 'Sending...' : 'Send Request'}
              </button>
            </div>
          </form>
        )}
      </Modal>

      {/* Timetable Modal */}
      <TimetableModal
        isOpen={Boolean(activeTtFaculty)}
        onClose={() => setActiveTtFaculty(null)}
        faculty={activeTtFaculty}
        onSelectSlot={(dayIdx, timeStr) => {
          const f = activeTtFaculty;
          setActiveTtFaculty(null);
          openBook(f, { dayIdx, timeStr });
        }}
      />
    </>
  );
}
