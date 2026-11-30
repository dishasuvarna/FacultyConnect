import React, { useEffect, useState } from 'react';
import { API } from '../../api/endpoints';
import { Realtime } from '../../api/realtime';
import { DoorPlate } from '../../components/DoorPlate';
import { Icon } from '../../components/Icons';
import { PageHeader } from '../../components/Layout';
import { Modal } from '../../components/Modal';
import { PresenceSharing } from '../../components/PresenceSharing';
import { ApptChip, displayName, fmtDateTime, isActive, Lamp, STATUS, STATUS_ORDER } from '../../components/StatusLamp';
import { useToast } from '../../components/Toast';

const NOTE_PRESETS = [
  'Back in 10 minutes',
  'In lecture until the bell',
  'Come after lunch',
  'Walk in, I am free',
];

export function Desk({ user }) {
  const [me, setMe] = useState(null);
  const [appts, setAppts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [note, setNote] = useState('');
  const [savingNote, setSavingNote] = useState(false);
  const [warnings, setWarnings] = useState([]);
  const [tick, setTick] = useState(Date.now());
  const [callingNext, setCallingNext] = useState(false);
  const [checkInModalOpen, setCheckInModalOpen] = useState(false);
  const [checkInToken, setCheckInToken] = useState('');
  const [checkInLoading, setCheckInLoading] = useState(false);
  const [checkInError, setCheckInError] = useState('');
  const toast = useToast();

  const loadData = async (syncNote = false) => {
    try {
      const [myAvail, myAppts, myQueue] = await Promise.all([
        API.myAvailability(),
        API.appointments(),
        API.queue(user.id).catch(() => null),
      ]);
      setWarnings((myQueue && myQueue.warnings) || []);
      setMe(myAvail);
      if (syncNote) setNote(myAvail.message || '');
      setAppts(myAppts || []);
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData(true);

    const unsubApptCreated = Realtime.on('appointment_created', (a) => {
      if (Number(a.faculty) === Number(user.id)) loadData();
    });

    const unsubApptUpdated = Realtime.on('appointment_updated', (a) => {
      if (Number(a.faculty) === Number(user.id)) loadData();
    });

    const unsubApptDeleted = Realtime.on('appointment_deleted', (info) => {
      if (Number(info.faculty) === Number(user.id)) loadData();
    });

    const unsubQueue = Realtime.on('queue_updated', async (info) => {
      if (Number(info.faculty_id) === Number(user.id)) loadData();
    });
    const unsubRequestCreated = Realtime.on('intelligent_request_created', loadData);
    const unsubRequestUpdated = Realtime.on('intelligent_request_updated', loadData);

    const poll = window.setInterval(loadData, 10000);
    const clock = window.setInterval(() => setTick(Date.now()), 15000);
    const onFocus = () => { if (document.visibilityState === 'visible') loadData(); };
    document.addEventListener('visibilitychange', onFocus);
    return () => {
      window.clearInterval(poll);
      window.clearInterval(clock);
      document.removeEventListener('visibilitychange', onFocus);
      unsubApptCreated();
      unsubApptUpdated();
      unsubApptDeleted();
      unsubQueue();
      unsubRequestCreated();
      unsubRequestUpdated();
    };
  }, [user?.id]);

  const handleSetStatus = async (status) => {
    try {
      const updated = await API.setMyAvailability({ status });
      setMe(updated);
      toast(`You are now ${STATUS[status].label.toLowerCase()}.`);
    } catch (err) {
      toast(err.message, 'err');
    }
  };

  const handleSaveNote = async (e) => {
    e.preventDefault();
    setSavingNote(true);
    try {
      const updated = await API.setMyAvailability({ message: note.trim() });
      setMe(updated);
      toast('Note updated for students.');
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setSavingNote(false);
    }
  };

  const handleCallNext = async () => {
    setCallingNext(true);
    try {
      const called = await API.callNext();
      toast(`Calling ${called.student_name || called.student_username} (Token ${called.token}).`);
      await loadData();
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setCallingNext(false);
    }
  };

  const handleStatusDecision = async (id, to, who) => {
    try {
      if (to === 'SKIP') {
        await API.skipAppointment(id);
      } else {
        const payload = { status: to };
        if (to === 'REJECTED') {
          const reason = window.prompt('Why are you declining this request? This helps the student understand the next step and preserves an accurate request history.');
          if (!reason?.trim()) return;
          payload.faculty_response_reason = reason.trim();
        }
        await API.updateAppointment(id, payload);
      }
      const verb = {
        APPROVED: 'Approved',
        REJECTED: 'Rejected',
        COMPLETED: 'Marked done',
        NO_SHOW: 'Marked no-show',
        SKIP: 'Skipped',
      }[to] || 'Updated';
      toast(`${verb}: ${who}`);
      await loadData();
    } catch (err) {
      toast(err.message, 'err');
    }
  };

  const handleExtend = async (id, minutes, who) => {
    try {
      await API.extendAppointment(id, minutes);
      toast(`Extended ${who} by ${minutes} min. Students waiting have been told about the delay.`);
      await loadData();
    } catch (err) {
      toast(err.message, 'err');
    }
  };

  const handleFollowUp = async (a, who) => {
    const raw = window.prompt(
      `Book a follow-up for ${who}. Length in minutes (multiple of 5, 5 to 60)?`,
      '15'
    );
    if (raw === null) return;
    const minutes = Number.parseInt(raw, 10);
    if (!(minutes > 0)) return;
    const note = window.prompt('Note for the follow-up (optional)', '') || '';
    try {
      const fu = await API.followUp(a.id, minutes, note);
      toast(`${who} is done for now. Follow-up booked for ${fmtDateTime(fu.requested_time)}.`);
      await loadData();
    } catch (err) {
      toast(err.message, 'err');
    }
  };

  const handlePriorityOverride = async (appointment) => {
    const raw = window.prompt('Set priority: LOW, MEDIUM, HIGH, CRITICAL, or CLEAR to remove the override.', appointment.faculty_priority_override || appointment.priority || 'MEDIUM');
    if (!raw) return;
    const selected = raw.trim().toUpperCase();
    if (!['LOW', 'MEDIUM', 'HIGH', 'CRITICAL', 'CLEAR'].includes(selected)) {
      toast('Choose LOW, MEDIUM, HIGH, CRITICAL or CLEAR.', 'err');
      return;
    }
    const reason = window.prompt('Why are you adjusting this priority? This reason is recorded for transparency.');
    if (!reason?.trim()) return;
    try {
      await API.updateAppointment(appointment.id, {
        faculty_priority_override: selected === 'CLEAR' ? '' : selected,
        faculty_override_reason: reason.trim(),
      });
      toast('Priority adjustment saved. Queue positions are being updated.');
      await loadData();
    } catch (err) { toast(err.message, 'err'); }
  };

  const handleTokenCheckIn = async (e) => {
    e.preventDefault();
    setCheckInLoading(true);
    setCheckInError('');
    try {
      const res = await API.qrCheckIn(checkInToken.trim());
      toast(`Checked in: ${res.student_name || res.student_username} (Token ${res.token})`);
      setCheckInToken('');
      setCheckInModalOpen(false);
      await loadData();
    } catch (err) {
      setCheckInError(err.message);
    } finally {
      setCheckInLoading(false);
    }
  };

  const active = appts
    .filter(isActive)
    .sort((a, b) => {
      if (a.status === 'SERVING' && b.status !== 'SERVING') return -1;
      if (b.status === 'SERVING' && a.status !== 'SERVING') return 1;
      return (Number(a.queue_position) || 999999) - (Number(b.queue_position) || 999999);
    });
  const pendingCount = active.filter((a) => a.status === 'PENDING').length;
  const checkedInWaitingCount = active.filter((a) => a.status === 'APPROVED' && Boolean(a.checked_in_at)).length;
  const doneCount = appts.filter((a) => a.status === 'COMPLETED').length;

  const previewPlate = me
    ? {
        ...me,
        faculty_name: displayName(user),
        designation: user?.designation,
        cabin_number: user?.cabin_number,
        department: user?.department,
      }
    : null;

  return (
    <>
      <PageHeader
        title="My Desk"
        subtitle="Set your status. Students see it on their board right away, and their requests land in your queue."
      />

      {loading ? (
        <div className="skeleton" style={{ height: '320px' }} />
      ) : (
        <>
          <div className="stats" aria-live="polite" aria-atomic="true" style={{ marginBottom: '20px' }}>
            <div className="stat accent">
              <div className="n">{active.length}</div>
              <div className="l">Active queue requests</div>
            </div>
            <div className="stat">
              <div className="n">{pendingCount}</div>
              <div className="l">Waiting for your reply</div>
            </div>
            <div className="stat">
              <div className="n">{checkedInWaitingCount}</div>
              <div className="l">Checked in & waiting</div>
            </div>
            <div className="stat">
              <div className="n">{active.length - pendingCount}</div>
              <div className="l">Approved, not yet seen</div>
            </div>
            <div className="stat">
              <div className="n">{doneCount}</div>
              <div className="l">Visits completed</div>
            </div>
          </div>

          <div className="desk-grid">
            {/* Status Section */}
            <section className="panel">
              <h2>Your Status</h2>
              <p className="lead">Tap a status to publish it immediately.</p>
              <div className="status-picker" role="radiogroup" aria-label="Status">
                {STATUS_ORDER.map((s) => (
                  <button
                    key={s}
                    type="button"
                    role="radio"
                    className={`status-opt ${STATUS[s].cls}`}
                    aria-checked={me?.status === s}
                    onClick={() => handleSetStatus(s)}
                  >
                    <Lamp status={s} />
                    <span>
                      <b>{STATUS[s].label}</b>
                      <small>{STATUS[s].hint}</small>
                    </span>
                  </button>
                ))}
              </div>

              <form onSubmit={handleSaveNote} style={{ marginTop: '16px' }}>
                <div className="field" style={{ marginBottom: '8px' }}>
                  <label htmlFor="note">Note for students</label>
                  <input
                    className="input"
                    id="note"
                    maxLength={255}
                    placeholder="For example: In lecture till 3 PM"
                    value={note}
                    onChange={(e) => setNote(e.target.value)}
                  />
                </div>
                <div className="presets">
                  {NOTE_PRESETS.map((p) => (
                    <button
                      key={p}
                      type="button"
                      className="pill"
                      onClick={() => setNote(p)}
                    >
                      {p}
                    </button>
                  ))}
                </div>
                <div style={{ marginTop: '14px' }}>
                  <button className="btn primary" type="submit" disabled={savingNote}>
                    {savingNote ? 'Saving...' : 'Save Note'}
                  </button>
                </div>
              </form>

              <h3 style={{ fontSize: '16px', margin: '26px 0 10px' }}>What students see</h3>
              {previewPlate && (
                <div style={{ maxWidth: '340px' }}>
                  <DoorPlate faculty={previewPlate} />
                </div>
              )}
              <PresenceSharing />
            </section>

            {/* Live Queue Section */}
            <section className="panel">
              <h2>Waiting Now</h2>
              <p className="lead">Students check in when they arrive. Call the next checked-in student when you are ready.</p>

              {warnings.length > 0 && (
                <div
                  role="alert"
                  style={{ background: '#fffbeb', color: '#92400e', borderRadius: 8, padding: '8px 12px', margin: '8px 0', fontSize: 13 }}
                >
                  {warnings.map((w, i) => (
                    <div key={`${w.kind}-${w.appointment || i}`}>⚠ {w.message}</div>
                  ))}
                </div>
              )}

              <div className="panel-tools">
                <button
                  type="button"
                  className="btn primary"
                  disabled={callingNext}
                  onClick={handleCallNext}
                >
                  {callingNext ? 'Calling...' : 'Call next student'}
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => {
                    setCheckInError('');
                    setCheckInToken('');
                    setCheckInModalOpen(true);
                  }}
                >
                  <Icon name="qr" size={16} />
                  Cabin Check-in
                </button>
              </div>

              <ol className="queue-list" aria-live="polite" aria-relevant="additions removals text">
                {active.length ? (
                  active.map((a, i) => {
                    const who = a.student_name || a.student_username;
                    return (
                      <li key={a.id} className={`q-row ${i === 0 ? 'next' : ''}`}>
                        <div className="q-num">
                          {a.queue_position}
                          {i === 0 && <small>{a.status === 'SERVING' ? 'Now' : 'Next'}</small>}
                        </div>
                        <div className="q-who">
                          <b>{who}</b>
                          <span>
                            {a.student_username}, {fmtDateTime(a.requested_time)}
                            {a.status === 'PENDING' && a.time_mode === 'AUTO' ? ' (auto-assigned, tentative)' : ''}
                            {a.deadline ? ` · deadline ${fmtDateTime(a.deadline)}` : ''}
                            {a.token && `, Token ${a.token}`}
                            {a.checked_in_at && ', Checked in'}
                          </span>
                          {a.reason && (
                            <span style={{ display: 'block', color: 'var(--ink)', marginTop: '2px' }}>
                              {a.reason}
                            </span>
                          )}
                          <span style={{ display: 'block', marginTop: '4px' }}>
                            <ApptChip status={a.status} />
                            <span className="pill" style={{ marginLeft: 6, fontSize: 11 }}>
                              {a.priority || 'MEDIUM'} · {a.faculty_priority_override ? 'Faculty override' : `AI score ${a.priority_score ?? 40}/100`}
                            </span>
                          </span>
                          {a.status === 'SERVING' && a.started_at && (() => {
                            const left = Math.ceil(
                              (new Date(a.started_at).getTime() + a.duration_minutes * 60000 - tick) / 60000
                            );
                            if (left > 2) return null;
                            return (
                              <small style={{ display: 'block', marginTop: 4, color: left > 0 ? '#92400e' : '#b91c1c', fontWeight: 700 }}>
                                {left > 0
                                  ? `⏳ ${left} min left of the booked ${a.duration_minutes} min. Wrap up, extend, or book a follow-up.`
                                  : `⏱ ${-left} min over the booked time. Wrap up, extend, or book a follow-up.`}
                              </small>
                            );
                          })()}
                          {a.status === 'SERVING' && a.overrun_minutes > 0 && (
                            <small style={{ display: 'block', marginTop: 4, color: '#b45309', fontWeight: 600 }}>
                              ⏱ Running {a.overrun_minutes} min over the booked {a.duration_minutes} min. Students after this one are being told. No limit: keep going until you press Done. Extending is optional.
                            </small>
                          )}
                          {a.status === 'APPROVED' && a.delay_minutes > 0 && (
                            <small style={{ display: 'block', marginTop: 4, color: '#b45309' }}>
                              Expected to start about {new Date(a.expected_start_time).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })} ({a.delay_minutes} min late)
                            </small>
                          )}
                          {a.faculty_priority_override && <small style={{display:'block',marginTop:3,color:'var(--muted)'}}>AI recommendation: {a.recommended_priority} · Override reason: {a.faculty_override_reason}</small>}
                          {a.ai_analysis?.explanation && <small style={{display:'block',marginTop:5,color:'var(--muted)'}}>Assessment ({a.ai_source === 'LLM' ? 'language model' : a.ai_source === 'EMERGENCY' ? 'emergency fast path' : 'local fallback'}): {a.ai_analysis.explanation}</small>}
                          {a.ai_analysis?.evidence?.length > 0 && <small style={{display:'block',marginTop:3,color:'var(--muted)'}}>Evidence: {a.ai_analysis.evidence.join(' · ')}</small>}
                          {(a.ai_analysis?.recurrence_count || 0) > 0 && <small style={{display:'block',marginTop:3,color:'var(--muted)'}}>Earlier similar requests: {a.ai_analysis.recurrence_count} · Declined before: {a.ai_analysis.previous_declines || 0}</small>}
                          {a.ai_analysis?.previous_decline_reasons?.length > 0 && <small style={{display:'block',marginTop:3,color:'var(--muted)'}}>Previous decline reasons: {a.ai_analysis.previous_decline_reasons.join(' · ')}</small>}
                          {a.is_emergency && <div role="alert" style={{marginTop:6,color:'#b42318',fontWeight:700}}>Potential emergency: direct the student to call 112. Do not treat a faculty appointment as emergency response.</div>}
                        </div>
                        <div className="q-acts">
                          {a.status === 'PENDING' && (
                            <>
                              <button
                                type="button"
                                className="btn sm ok"
                                onClick={() => handleStatusDecision(a.id, 'APPROVED', who)}
                              >
                                Approve
                              </button>
                              <button
                                type="button"
                                className="btn sm no"
                                onClick={() => handleStatusDecision(a.id, 'REJECTED', who)}
                              >
                                Reject
                              </button>
                            </>
                          )}
                          {a.status === 'APPROVED' && (
                            <>
                              <button
                                type="button"
                                className="btn sm primary"
                                onClick={() => handleStatusDecision(a.id, 'COMPLETED', who)}
                              >
                                Mark done
                              </button>
                              <button
                                type="button"
                                className="btn sm"
                                onClick={() => handleStatusDecision(a.id, 'SKIP', who)}
                              >
                                Skip
                              </button>
                              <button
                                type="button"
                                className="btn sm no"
                                onClick={() => handleStatusDecision(a.id, 'NO_SHOW', who)}
                              >
                                No-show
                              </button>
                            </>
                          )}
                          {a.status === 'SERVING' && (
                            <>
                              {[5, 10, 15].map((m) => (
                                <button
                                  key={m}
                                  type="button"
                                  className="btn sm"
                                  title="Needs more time than booked: waiting students are told"
                                  onClick={() => handleExtend(a.id, m, who)}
                                >
                                  +{m} min
                                </button>
                              ))}
                              <button
                                type="button"
                                className="btn sm"
                                title="Any number of minutes"
                                onClick={() => {
                                  const raw = window.prompt('Extend by how many minutes?', '20');
                                  const m = Number.parseInt(raw, 10);
                                  if (m > 0) handleExtend(a.id, m, who);
                                }}
                              >
                                +…
                              </button>
                              <button
                                type="button"
                                className="btn sm"
                                title="End now and book the rest for later; the student keeps their priority"
                                onClick={() => handleFollowUp(a, who)}
                              >
                                Needs follow-up
                              </button>
                              <button
                                type="button"
                                className="btn sm primary"
                                onClick={() => handleStatusDecision(a.id, 'COMPLETED', who)}
                              >
                                Done
                              </button>
                              <button
                                type="button"
                                className="btn sm"
                                onClick={() => handleStatusDecision(a.id, 'SKIP', who)}
                              >
                                Skip
                              </button>
                              <button
                                type="button"
                                className="btn sm no"
                                onClick={() => handleStatusDecision(a.id, 'NO_SHOW', who)}
                              >
                                No-show
                              </button>
                            </>
                          )}
                          {a.status !== 'SERVING' && <button type="button" className="btn sm" onClick={() => handlePriorityOverride(a)}>Adjust priority</button>}
                        </div>
                      </li>
                    );
                  })
                ) : (
                  <li>
                    <div className="empty">
                      <div className="empty-title">Queue is empty</div>
                      <div className="empty-sub">New visit requests from students will appear here.</div>
                    </div>
                  </li>
                )}
              </ol>
            </section>
          </div>
        </>
      )}

      {/* Cabin Check-in Modal */}
      <Modal
        isOpen={checkInModalOpen}
        onClose={() => setCheckInModalOpen(false)}
        title="Cabin Check-in"
        subtitle="Enter the student's 6-character token from their appointment pass."
      >
        <form onSubmit={handleTokenCheckIn} style={{ marginTop: '12px' }}>
          {checkInError && <div className="form-error">{checkInError}</div>}
          <div className="field">
            <label htmlFor="token-input">Token</label>
            <input
              className="input"
              id="token-input"
              required
              maxLength={12}
              placeholder="e.g. 7K3M9P"
              autoCapitalize="characters"
              style={{
                fontFamily: 'monospace',
                fontSize: '22px',
                letterSpacing: '0.12em',
                textTransform: 'uppercase',
                textAlign: 'center',
              }}
              value={checkInToken}
              onChange={(e) => setCheckInToken(e.target.value.toUpperCase())}
            />
          </div>
          <div className="modal-actions">
            <button type="button" className="btn" onClick={() => setCheckInModalOpen(false)}>
              Cancel
            </button>
            <button type="submit" className="btn primary" disabled={checkInLoading}>
              {checkInLoading ? 'Checking in...' : 'Check in Student'}
            </button>
          </div>
        </form>
      </Modal>
    </>
  );
}
