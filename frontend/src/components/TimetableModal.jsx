import React, { useEffect, useState } from 'react';
import { API } from '../api/endpoints';
import { Realtime } from '../api/realtime';
import { Modal } from './Modal';
import { useToast } from './Toast';

const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];

function formatTime(t) {
  if (!t) return '';
  const [h, m] = t.split(':');
  const d = new Date();
  d.setHours(Number(h), Number(m), 0, 0);
  return d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', hour12: true });
}

export function TimetableModal({ isOpen, onClose, faculty, onSelectSlot }) {
  const [entries, setEntries] = useState([]);
  const [selectedDay, setSelectedDay] = useState('ALL');
  const [effectiveDate, setEffectiveDate] = useState('');
  const [loading, setLoading] = useState(false);
  const toast = useToast();

  const facId = faculty?.faculty || faculty?.id;
  const facName = faculty?.faculty_name || faculty?.name || faculty?.first_name || faculty?.username;

  useEffect(() => {
    if (isOpen && facId) {
      setLoading(true);
      API.timetable(facId, effectiveDate ? { date: effectiveDate } : undefined)
        .then((data) => setEntries(data || []))
        .catch((err) => toast(err.message, 'err'))
        .finally(() => setLoading(false));
    }
  }, [isOpen, facId, effectiveDate]);

  useEffect(() => {
    const off = Realtime.on('timetable_updated', (info) => {
      const ids = info?.faculty_ids || [];
      if (!isOpen || !ids.map(Number).includes(Number(facId))) return;
      if (effectiveDate && info.date !== effectiveDate) return;
      API.timetable(facId, effectiveDate ? { date: effectiveDate } : undefined)
        .then((data) => setEntries(data || []))
        .catch((err) => toast(err.message, 'err'));
    });
    return off;
  }, [isOpen, facId, effectiveDate]);

  if (!faculty) return null;

  const consultCount = entries.filter((e) => e.entry_type === 'CONSULTATION').length;
  const classCount = entries.filter((e) => e.entry_type === 'CLASS').length;

  const effectiveWeekday = effectiveDate ? ((new Date(`${effectiveDate}T00:00:00`).getDay() + 6) % 7) : null;
  const daysToShow = effectiveDate
    ? [effectiveWeekday]
    : selectedDay === 'ALL' ? [0, 1, 2, 3, 4, 5] : [WEEKDAYS.indexOf(selectedDay)];

  return (
    <Modal
      isOpen={isOpen}
      onClose={onClose}
      wide
      title={`${facName}'s Timetable`}
      subtitle={`${faculty.designation || 'Faculty'}${faculty.cabin_number ? ` • Cabin ${faculty.cabin_number}` : ''}`}
    >
      <div className="legend" style={{ margin: '14px 0 10px', justifyContent: 'flex-start' }}>
        <span>
          <span className="lamp" style={{ background: '#2d6fe0' }} />
          Class / Lab ({classCount})
        </span>
        <span>
          <span className="lamp" style={{ background: '#8250d6' }} />
          Meeting
        </span>
        <span>
          <span className="lamp" style={{ background: '#12a06b' }} />
          Consultation Hours ({consultCount})
        </span>
      </div>

      <div className="field" style={{ maxWidth: 280, marginTop: 12 }}>
        <label htmlFor="effective-timetable-date">Check actual schedule for a specific date (includes accepted substitutions and period exchanges)</label>
        <input id="effective-timetable-date" className="input" type="date" value={effectiveDate}
          onChange={e=>{setEffectiveDate(e.target.value);setSelectedDay('ALL');}} />
        {effectiveDate && <button type="button" className="btn sm" style={{marginTop:6}} onClick={()=>setEffectiveDate('')}>Show regular weekly timetable</button>}
      </div>

      <div className="filters" style={{ marginBottom: '14px' }}>
        <button
          type="button"
          className="pill sm"
          aria-pressed={selectedDay === 'ALL'}
          onClick={() => setSelectedDay('ALL')}
        >
          All Days
        </button>
        {WEEKDAYS.map((d, i) => {
          const count = entries.filter((e) => e.weekday === i).length;
          return (
            <button
              key={d}
              type="button"
              className="pill sm"
              aria-pressed={selectedDay === d}
              onClick={() => setSelectedDay(d)}
            >
              {d.slice(0, 3)} <b>{count}</b>
            </button>
          );
        })}
      </div>

      <div className="tt-calendar-wrap" style={{ maxHeight: '460px', overflowY: 'auto' }}>
        {loading ? (
          <div className="skeleton" style={{ height: '280px' }} />
        ) : (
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
                        return (
                          <div key={b.id} className={`tt-block ${typeCls}`}>
                            <div className="tt-time">
                              {formatTime(b.start_time)} – {formatTime(b.end_time)}
                            </div>
                            <div className="tt-title">
                              <b>{b.title || b.entry_type_display}</b>
                            </div>
                            {b.is_substitution && <div className="tt-sub" style={{fontWeight:700}}>Substitute faculty · for {b.substituted_for_name}</div>}
                            {b.is_period_swap && <div className="tt-sub" style={{fontWeight:700}}>Period exchanged with {b.swapped_with_name}</div>}
                            {b.section && <div className="tt-sub">Section: {b.section}</div>}
                            {b.room && <div className="tt-sub">Room: {b.room}</div>}
                            <div className="tt-badge">{b.entry_type_display}</div>
                            {b.entry_type === 'CONSULTATION' && onSelectSlot && (
                              <button
                                type="button"
                                className="btn sm primary"
                                style={{ marginTop: '8px', width: '100%', fontSize: '12px' }}
                                onClick={() => {
                                  onClose();
                                  onSelectSlot(dayIdx, b.start_time);
                                }}
                              >
                                Select Consultation Slot
                              </button>
                            )}
                          </div>
                        );
                      })
                    ) : (
                      <div className="tt-empty-day">
                        No class blocks.
                        <br />
                        <small className="muted">Free for booking</small>
                      </div>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      <div className="modal-actions" style={{ marginTop: '16px' }}>
        <button type="button" className="btn" onClick={onClose}>
          Close
        </button>
      </div>
    </Modal>
  );
}
