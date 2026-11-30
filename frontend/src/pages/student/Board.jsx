import React, { useEffect, useState } from 'react';
import { API } from '../../api/endpoints';
import { Realtime } from '../../api/realtime';
import { DoorPlate } from '../../components/DoorPlate';
import { Icon } from '../../components/Icons';
import { PageHeader } from '../../components/Layout';
import { Modal } from '../../components/Modal';
import { fmtDateTime, isActive, Lamp, minBookingTime, STATUS, STATUS_ORDER, statusMeta, toLocalInput } from '../../components/StatusLamp';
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
  // Unified request: "earliest available" (auto) or a slot picked from the real free slots.
  const [whenMode, setWhenMode] = useState('auto');
  const [slotDate, setSlotDate] = useState('');
  const [slotList, setSlotList] = useState([]);
  const [slotsLoading, setSlotsLoading] = useState(false);
  const [slotsMode, setSlotsMode] = useState('');
  const [selectedSlot, setSelectedSlot] = useState('');
  const [wantedTime, setWantedTime] = useState('');
  const [bookingDeadline, setBookingDeadline] = useState('');
  const [hasDeadline, setHasDeadline] = useState(false);
  const [emergencyNotice, setEmergencyNotice] = useState(null);
  const [bookingReason, setBookingReason] = useState('');
  const [duration, setDuration] = useState(15);
  const [durationTouched, setDurationTouched] = useState(false);
  const [durationHint, setDurationHint] = useState(null);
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

  const toDateStr = (d) => toLocalInput(d).slice(0, 10);

  // Load the faculty member's real free slots (timetable, lunch, classes, other bookings).
  useEffect(() => {
    if (!bookingFaculty || whenMode !== 'pick' || !slotDate) return undefined;
    let cancelled = false;
    setSlotsLoading(true);
    API.slots({ faculty: bookingFaculty.faculty || bookingFaculty.id, date: slotDate, duration })
      .then((res) => {
        if (cancelled) return;
        const slots = res.slots || [];
        setSlotList(slots);
        setSlotsMode(res.mode || '');
        setSelectedSlot((cur) => {
          if (cur && slots.some((x) => new Date(x.start).getTime() === new Date(cur).getTime())) return cur;
          if (wantedTime) {
            const [h, m] = wantedTime.split(':');
            const want = `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`;
            const match = slots.find((x) => x.label === want);
            if (match) return match.start;
          }
          return '';
        });
      })
      .catch((err) => {
        if (!cancelled) setBookingError(err.message);
      })
      .finally(() => {
        if (!cancelled) setSlotsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [bookingFaculty, whenMode, slotDate, duration]);

  // Suggest a length from this faculty member's real consultations and the request text.
  useEffect(() => {
    if (!bookingFaculty) return undefined;
    let cancelled = false;
    const id = window.setTimeout(() => {
      API.durationHint(bookingFaculty.faculty || bookingFaculty.id, bookingReason)
        .then((h) => {
          if (cancelled) return;
          setDurationHint(h);
          if (!durationTouched) setDuration(h.suggested_minutes);
        })
        .catch(() => {});
    }, 500);
    return () => {
      cancelled = true;
      window.clearTimeout(id);
    };
  }, [bookingFaculty, bookingReason, durationTouched]);

  const openBook = (faculty, prefill = null) => {
    setBookingFaculty(faculty);
    setBookingReason('');
    setDuration(15);
    setDurationTouched(false);
    setDurationHint(null);
    setBookingDeadline('');
    setHasDeadline(false);
    setBookingError('');
    setSuggestedSlots([]);
    setEmergencyNotice(null);
    setSelectedSlot('');
    setSlotList([]);
    setWantedTime('');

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
      setWhenMode('pick');
      setWantedTime(prefill.timeStr);
      setSlotDate(toDateStr(targetDate));
    } else {
      setWhenMode('auto');
      setSlotDate(toDateStr(new Date()));
    }
  };

  const finishBooking = (res) => {
    setBookingFaculty(null);
    setEmergencyNotice(null);
    toast(
      res.time_mode === 'AUTO'
        ? `Request sent! Tentative time ${fmtDateTime(res.requested_time)}; it can still move until the faculty member approves. You are number ${res.queue_position} in line.`
        : `Request sent! You are number ${res.queue_position} in line.`
    );
    onNavigate('tickets');
  };

  const handleBookingSubmit = async (e) => {
    e.preventDefault();
    if (whenMode === 'pick' && !selectedSlot) {
      setBookingError('Choose one of the free slots, or switch to "Earliest available".');
      return;
    }
    setBookingLoading(true);
    setBookingError('');
    setSuggestedSlots([]);

    try {
      const body = {
        faculty: bookingFaculty.faculty || bookingFaculty.id,
        reason: bookingReason.trim(),
      };
      body.duration_minutes = duration;
      if (whenMode === 'auto') body.auto_assign = true;
      else body.requested_time = new Date(selectedSlot).toISOString();
      if (bookingDeadline) body.deadline = new Date(bookingDeadline).toISOString();

      const res = await API.createAppointment(body);
      if (res.emergency) {
        setEmergencyNotice(res); // show the 112 guidance first
        return;
      }
      finishBooking(res);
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

  const shown = base.filter((f) => statusFilter === 'ALL' || (f.effective_status || f.status) === statusFilter);
  const activeApptMap = new Map(mine.filter(isActive).map((a) => [a.faculty, a]));

  return (
    <>
      <PageHeader
        title="Faculty Board"
        subtitle="See who is in before you walk over. Describe your issue, get the earliest free slot (or pick one) and track your place in line."
      />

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
              {STATUS[s].label} <b>{base.filter((f) => (f.effective_status || f.status) === s).length}</b>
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
                      className={`btn sm ${(f.effective_status || f.status) === 'AVAILABLE' ? 'primary' : ''}`}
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
        title="Request a visit"
        subtitle="Describe your issue. Your request is prioritised, gets a time inside the faculty timetable and joins the queue."
      >
        {bookingFaculty && emergencyNotice && (
          <div role="alert">
            <h3 style={{ color: '#b42318' }}>Potential emergency — act now</h3>
            <p>
              <b>
                Call India emergency services: <a href="tel:112">112</a>
              </b>
            </p>
            <p>
              Do not wait for the faculty member or this application. Move to safety and contact emergency services
              immediately.
            </p>
            {(emergencyNotice.campus_contacts || []).map((c) => (
              <p key={c.phone}>
                {c.name} — {c.phone} {c.role}
              </p>
            ))}
            <p>
              Your request was also sent to {bookingFaculty.faculty_name} as top priority (
              {fmtDateTime(emergencyNotice.requested_time)}).
            </p>
            <div className="modal-actions">
              <button type="button" className="btn primary" onClick={() => finishBooking(emergencyNotice)}>
                Continue
              </button>
            </div>
          </div>
        )}
        {bookingFaculty && !emergencyNotice && (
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
                <Lamp status={bookingFaculty.effective_status || bookingFaculty.status} />
                {statusMeta(bookingFaculty.effective_status || bookingFaculty.status).label}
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
                              setWhenMode('pick');
                              setSlotDate(toDateStr(dt));
                              setSelectedSlot(dt.toISOString());
                              setBookingError('');
                              setSuggestedSlots([]);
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
              <label>1. When would you like to meet?</label>
              <div style={{ display: 'flex', gap: '16px', flexWrap: 'wrap', margin: '4px 0 8px' }}>
                <label style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
                  <input
                    type="radio"
                    name="when-mode"
                    checked={whenMode === 'auto'}
                    onChange={() => setWhenMode('auto')}
                  />
                  Earliest available (recommended)
                </label>
                <label style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
                  <input
                    type="radio"
                    name="when-mode"
                    checked={whenMode === 'pick'}
                    onChange={() => setWhenMode('pick')}
                  />
                  Pick a slot
                </label>
              </div>
              {whenMode === 'auto' && (
                <small>
                  You get the first free time inside the faculty timetable; urgent requests are placed first. Until the
                  faculty member approves, the time is tentative and may move earlier or later. You will be notified.
                </small>
              )}
              {whenMode === 'pick' && (
                <>
                  <label htmlFor="b-slot-date" style={{ display: 'block', fontSize: '13px', margin: '4px 0' }}>
                    Meeting date, then tap a free time below
                  </label>
                  <input
                    className="input"
                    id="b-slot-date"
                    type="date"
                    aria-label="Meeting date"
                    min={toDateStr(new Date())}
                    value={slotDate}
                    onChange={(e) => {
                      setSlotDate(e.target.value);
                      setSelectedSlot('');
                    }}
                    required
                  />
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px', marginTop: '8px' }}>
                    {slotsLoading ? (
                      <small>Loading free slots…</small>
                    ) : slotList.length === 0 ? (
                      <small>
                        {slotsMode === 'closed'
                          ? 'No consultation is available on this day.'
                          : 'No free slots on this day. Try another date or choose "Earliest available".'}
                      </small>
                    ) : (
                      slotList.map((sl) => (
                        <button
                          key={sl.start}
                          type="button"
                          aria-pressed={selectedSlot === sl.start}
                          className={`btn sm ${selectedSlot === sl.start ? 'primary' : ''}`}
                          onClick={() => setSelectedSlot(sl.start)}
                        >
                          {sl.label}
                        </button>
                      ))
                    )}
                  </div>
                  {slotsMode === 'consultation_hours' && (
                    <small style={{ display: 'block', marginTop: '6px' }}>
                      Showing the consultation hours this faculty member has declared.
                    </small>
                  )}
                </>
              )}
            </div>

            <div className="field">
              <label htmlFor="b-reason">Describe your issue. Include any deadline and what happens if it is delayed.</label>
              <textarea
                className="input"
                id="b-reason"
                required
                minLength={5}
                maxLength={1000}
                placeholder="For example: doubt in DBMS assignment, my record is due tomorrow and I cannot submit without a signature"
                value={bookingReason}
                onChange={(e) => setBookingReason(e.target.value)}
                rows={3}
              />
            </div>

            <div className="field">
              <label htmlFor="b-duration">How long will you need?</label>
              <select
                className="input"
                id="b-duration"
                value={duration}
                onChange={(e) => {
                  setDurationTouched(true);
                  setDuration(Number(e.target.value));
                  setSelectedSlot('');
                }}
              >
                {[15, 20, 30, 45, 60].map((m) => (
                  <option key={m} value={m}>{m} minutes</option>
                ))}
              </select>
              {durationHint && durationHint.basis.length > 0 && (
                <small style={{ display: 'block', marginTop: 6 }}>
                  Suggested {durationHint.suggested_minutes} min: {durationHint.basis.join('; ')}.
                  Conversations often run longer than planned, so a bit more time avoids a rush.
                </small>
              )}
            </div>

            <div className="field">
              <label style={{ display: 'flex', gap: '6px', alignItems: 'center' }}>
                <input
                  type="checkbox"
                  checked={hasDeadline}
                  onChange={(e) => {
                    setHasDeadline(e.target.checked);
                    if (!e.target.checked) setBookingDeadline('');
                  }}
                />
                2. My issue has a deadline (optional)
              </label>
              {hasDeadline && (
                <>
                  <input
                    className="input"
                    type="datetime-local"
                    id="b-deadline"
                    aria-label="Issue deadline"
                    min={minBookingTime()}
                    value={bookingDeadline}
                    onChange={(e) => setBookingDeadline(e.target.value)}
                    style={{ marginTop: '6px' }}
                  />
                  <small>This is when your work is due, not the meeting time. An earlier deadline raises the priority of your request.</small>
                </>
              )}
            </div>

            <div
              role="note"
              style={{ padding: '10px', margin: '4px 0 12px', border: '1px solid #b42318', borderRadius: '8px', fontSize: '13px' }}
            >
              <b>Immediate danger or medical emergency?</b> Call India emergency services at <a href="tel:112">112</a>{' '}
              now. Do not wait for this form or a faculty response.
            </div>

            <div className="modal-actions">
              <button type="button" className="btn" onClick={() => setBookingFaculty(null)}>
                Cancel
              </button>
              <button type="submit" className="btn primary" disabled={bookingLoading}>
                {bookingLoading ? 'Sending...' : 'Send request'}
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
