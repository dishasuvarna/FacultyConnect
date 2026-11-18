import React, { useEffect, useState } from 'react';
import { API } from '../../api/endpoints';
import { Realtime } from '../../api/realtime';
import { DoorPlate } from '../../components/DoorPlate';
import { Icon } from '../../components/Icons';
import { PageHeader } from '../../components/Layout';
import { Modal } from '../../components/Modal';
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
  const [callingNext, setCallingNext] = useState(false);
  const [checkInModalOpen, setCheckInModalOpen] = useState(false);
  const [checkInToken, setCheckInToken] = useState('');
  const [checkInLoading, setCheckInLoading] = useState(false);
  const [checkInError, setCheckInError] = useState('');
  const toast = useToast();

  const loadData = async () => {
    try {
      const [myAvail, myAppts] = await Promise.all([API.myAvailability(), API.appointments()]);
      setMe(myAvail);
      setNote(myAvail.message || '');
      setAppts(myAppts || []);
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();

    const unsubApptCreated = Realtime.on('appointment_created', (a) => {
      if (a.faculty === user.id) {
        setAppts((prev) => [a, ...prev.filter((x) => x.id !== a.id)]);
      }
    });

    const unsubApptUpdated = Realtime.on('appointment_updated', (a) => {
      if (a.faculty === user.id) {
        setAppts((prev) => prev.map((x) => (x.id === a.id ? a : x)));
      }
    });

    const unsubApptDeleted = Realtime.on('appointment_deleted', (info) => {
      if (info.faculty === user.id) {
        setAppts((prev) => prev.filter((x) => x.id !== info.id));
      }
    });

    const unsubQueue = Realtime.on('queue_updated', async (info) => {
      if (info.faculty_id === user.id) {
        try {
          const fresh = await API.appointments();
          setAppts(fresh || []);
        } catch {}
      }
    });

    return () => {
      unsubApptCreated();
      unsubApptUpdated();
      unsubApptDeleted();
      unsubQueue();
    };
  }, []);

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
        await API.updateAppointment(id, { status: to });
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
    .sort((a, b) => a.queue_position - b.queue_position);
  const pendingCount = active.filter((a) => a.status === 'PENDING').length;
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
          <div className="stats" style={{ marginBottom: '20px' }}>
            <div className="stat accent">
              <div className="n">{active.length}</div>
              <div className="l">In your queue</div>
            </div>
            <div className="stat">
              <div className="n">{pendingCount}</div>
              <div className="l">Waiting for your reply</div>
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
            </section>

            {/* Live Queue Section */}
            <section className="panel">
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '8px' }}>
                <div>
                  <h2>Waiting Now</h2>
                  <p className="lead">Students check in when they arrive. Call the next checked-in student when you are ready.</p>
                </div>
                <button
                  type="button"
                  className="btn sm"
                  onClick={() => {
                    setCheckInError('');
                    setCheckInToken('');
                    setCheckInModalOpen(true);
                  }}
                >
                  <Icon name="qr" size={14} />
                  Cabin Check-in
                </button>
              </div>

              <div style={{ margin: '14px 0' }}>
                <button
                  type="button"
                  className="btn primary"
                  disabled={callingNext}
                  onClick={handleCallNext}
                >
                  {callingNext ? 'Calling...' : 'Call next student'}
                </button>
              </div>

              <ol className="queue-list">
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
                          </span>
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
