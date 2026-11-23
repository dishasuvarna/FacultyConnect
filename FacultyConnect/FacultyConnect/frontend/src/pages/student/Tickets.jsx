import React, { useEffect, useState } from 'react';
import { API } from '../../api/endpoints';
import { Realtime } from '../../api/realtime';
import { FeedbackModal } from '../../components/FeedbackModal';
import { Icon } from '../../components/Icons';
import { PageHeader } from '../../components/Layout';
import { ConfirmModal, Modal } from '../../components/Modal';
import { QRPassModal } from '../../components/QRPassModal';
import { APPT, ApptChip, fmtDateTime, isActive, Lamp, minBookingTime, statusMeta, toLocalInput } from '../../components/StatusLamp';
import { useToast } from '../../components/Toast';

export function Tickets({ user, onNavigate }) {
  const [tab, setTab] = useState('active');
  const [appts, setAppts] = useState([]);
  const [avail, setAvail] = useState(new Map());
  const [queues, setQueues] = useState(new Map());
  const [loading, setLoading] = useState(true);
  const [selectedQR, setSelectedQR] = useState(null);
  const [feedbackAppt, setFeedbackAppt] = useState(null);
  const [cancelTarget, setCancelTarget] = useState(null);
  const [editAppt, setEditAppt] = useState(null);
  const [editTime, setEditTime] = useState('');
  const [editReason, setEditReason] = useState('');
  const [savingEdit, setSavingEdit] = useState(false);
  const toast = useToast();

  const loadData = async () => {
    try {
      const [a, av] = await Promise.all([API.appointments(), API.availability()]);
      setAppts(a || []);
      const avMap = new Map((av || []).map((f) => [f.faculty, f]));
      setAvail(avMap);

      const ids = [...new Set((a || []).filter(isActive).map((x) => x.faculty))];
      const qs = await Promise.all(ids.map((id) => API.queue(id).catch(() => null)));
      setQueues(new Map(ids.map((id, i) => [id, qs[i]])));
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();

    const unsubPos = Realtime.on('my_queue_position_updated', (posData) => {
      setAppts((prev) =>
        prev.map((x) =>
          x.id === posData.appointment_id
            ? {
                ...x,
                queue_position: posData.queue_position,
                estimated_wait_text: posData.estimated_wait_text || x.estimated_wait_text,
                estimated_wait_minutes: posData.estimated_wait_minutes ?? x.estimated_wait_minutes,
              }
            : x
        )
      );
    });

    const unsubUpd = Realtime.on('appointment_updated', (a) => {
      if (a.student === user.id) {
        setAppts((prev) => prev.map((x) => (x.id === a.id ? a : x)));
      }
    });

    const unsubDel = Realtime.on('appointment_deleted', (info) => {
      if (info.student === user.id) {
        setAppts((prev) => prev.filter((x) => x.id !== info.id));
      }
    });

    return () => {
      unsubPos();
      unsubUpd();
      unsubDel();
    };
  }, []);

  const handleCheckIn = async (id) => {
    try {
      await API.checkIn(id);
      toast('You are checked in! Please wait to be called.');
      await loadData();
    } catch (err) {
      toast(err.message, 'err');
    }
  };

  const handleConfirmCancel = async () => {
    if (!cancelTarget) return;
    try {
      await API.cancelAppointment(cancelTarget.id);
      toast('Request cancelled.');
      setCancelTarget(null);
      await loadData();
    } catch (err) {
      toast(err.message, 'err');
    }
  };

  const openEdit = (a) => {
    setEditAppt(a);
    setEditTime(toLocalInput(new Date(a.requested_time)));
    setEditReason(a.reason || '');
  };

  const handleSaveEdit = async (e) => {
    e.preventDefault();
    setSavingEdit(true);
    try {
      await API.updateAppointment(editAppt.id, {
        requested_time: new Date(editTime).toISOString(),
        reason: editReason.trim(),
      });
      toast('Request updated.');
      setEditAppt(null);
      await loadData();
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setSavingEdit(false);
    }
  };

  const activeAppts = appts
    .filter(isActive)
    .sort((a, b) => new Date(a.requested_time) - new Date(b.requested_time));
  const historyAppts = appts
    .filter((a) => !isActive(a))
    .sort((a, b) => new Date(b.updated_at) - new Date(a.updated_at));

  const rows = tab === 'active' ? activeAppts : historyAppts;

  return (
    <>
      <PageHeader
        title="My Tokens"
        subtitle="Every visit request you made, with your live place in the queue and estimated wait."
      />

      <div className="toolbar">
        <div className="filters" role="group">
          <button
            type="button"
            className="pill"
            aria-pressed={tab === 'active'}
            onClick={() => setTab('active')}
          >
            Active <b>{activeAppts.length}</b>
          </button>
          <button
            type="button"
            className="pill"
            aria-pressed={tab === 'history'}
            onClick={() => setTab('history')}
          >
            History <b>{historyAppts.length}</b>
          </button>
        </div>
        <button
          type="button"
          className="btn primary"
          style={{ marginLeft: 'auto' }}
          onClick={() => onNavigate('board')}
        >
          Find faculty
        </button>
      </div>

      {loading ? (
        <div className="tickets">
          <div className="skeleton" style={{ height: '180px' }} />
          <div className="skeleton" style={{ height: '180px' }} />
        </div>
      ) : rows.length ? (
        <div className="tickets">
          {rows.map((a) => {
            const av = avail.get(a.faculty);
            const q = queues.get(a.faculty);
            const live = isActive(a);
            const ahead = Math.max(0, a.queue_position - 1);

            const stub = live ? (
              a.status === 'SERVING' ? (
                <>
                  <div className="lbl">Your turn</div>
                  <div className="num">
                    <Icon name="check" size={34} />
                  </div>
                  <div className="of">Go in now</div>
                </>
              ) : (
                <>
                  <div className="lbl">Your place</div>
                  <div className="num">{a.queue_position}</div>
                  <div className="of">{q ? `of ${q.queue_length}` : 'in line'}</div>
                </>
              )
            ) : (
              <>
                <div className="num">
                  <Icon name={a.status === 'COMPLETED' ? 'check' : 'x'} size={34} />
                </div>
                <div className="lbl">{APPT[a.status]?.label || a.status}</div>
              </>
            );

            return (
              <div key={a.id} className="ticket-wrap">
                <div className={`ticket ${live ? '' : `done ${a.status.toLowerCase()}`}`}>
                  <div className="ticket-main">
                    <div style={{ display: 'flex', gap: '10px', alignItems: 'center', flexWrap: 'wrap' }}>
                      <ApptChip status={a.status} />
                      {av && (
                        <span className="st-inline small">
                          <Lamp status={av.status} />
                          {statusMeta(av.status).label} now
                        </span>
                      )}
                    </div>
                    <h3>{a.faculty_name || a.faculty_username}</h3>
                    <div className="ticket-meta">
                      <span>
                        <Icon name="calendar" size={15} />
                        {fmtDateTime(a.requested_time)}
                      </span>
                      {a.faculty_cabin && (
                        <span>
                          <Icon name="pin" size={15} />
                          Cabin {a.faculty_cabin}
                        </span>
                      )}
                      {live && (
                        <span>
                          <Icon name="clock" size={15} />
                          {a.status === 'SERVING'
                            ? 'Being served now'
                            : ahead <= 0
                            ? 'You are next!'
                            : `${ahead} ahead of you`}
                        </span>
                      )}
                      {a.token && (
                        <span>
                          Token <b>{a.token}</b>
                        </span>
                      )}
                    </div>

                    {live && a.estimated_wait_text && (
                      <div style={{ margin: '6px 0' }}>
                        <span
                          style={{
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '6px',
                            background: '#f3e8ff',
                            color: '#6b21a8',
                            padding: '3px 10px',
                            borderRadius: '14px',
                            fontSize: '12.5px',
                            fontWeight: 600,
                          }}
                        >
                          ⚡ AI Estimated Wait: <b>{a.estimated_wait_text}</b>
                        </span>
                      </div>
                    )}

                    {a.reason && <div className="ticket-reason">{a.reason}</div>}

                    <div className="ticket-actions">
                      <button type="button" className="btn sm" onClick={() => setSelectedQR(a)}>
                        <Icon name="qr" size={14} />
                        QR Pass
                      </button>
                      {live && a.status === 'PENDING' && (
                        <button type="button" className="btn sm" onClick={() => openEdit(a)}>
                          <Icon name="pencil" size={14} />
                          Edit
                        </button>
                      )}
                      {live && a.status === 'APPROVED' && !a.checked_in_at && (
                        <button
                          type="button"
                          className="btn sm primary"
                          onClick={() => handleCheckIn(a.id)}
                        >
                          I have arrived
                        </button>
                      )}
                      {live && a.status === 'APPROVED' && a.checked_in_at && (
                        <span className="chip ap-approved">Checked in</span>
                      )}
                      {!live && a.status === 'COMPLETED' && (
                        <button
                          type="button"
                          className="btn sm"
                          onClick={() => setFeedbackAppt(a)}
                        >
                          <Icon name="star" size={14} />
                          Review visit
                        </button>
                      )}
                      {live && a.status !== 'SERVING' && (
                        <button
                          type="button"
                          className="btn sm no"
                          onClick={() => setCancelTarget(a)}
                        >
                          Cancel request
                        </button>
                      )}
                    </div>
                  </div>
                  <div className="ticket-stub">{stub}</div>
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="empty">
          <div className="empty-title">
            {tab === 'active' ? 'No active requests' : 'Nothing in history yet'}
          </div>
          <div className="empty-sub">
            {tab === 'active'
              ? 'Pick a faculty member on the board and book a visit. Your token appears here.'
              : 'Completed and rejected requests will be archived here.'}
          </div>
        </div>
      )}

      {/* QR Pass Modal */}
      <QRPassModal
        isOpen={Boolean(selectedQR)}
        onClose={() => setSelectedQR(null)}
        appointment={selectedQR}
      />

      {/* Feedback Modal */}
      <FeedbackModal
        isOpen={Boolean(feedbackAppt)}
        onClose={() => setFeedbackAppt(null)}
        appointment={feedbackAppt}
        onSubmitted={() => loadData()}
      />

      {/* Cancel Confirmation */}
      <ConfirmModal
        isOpen={Boolean(cancelTarget)}
        onClose={() => setCancelTarget(null)}
        onConfirm={handleConfirmCancel}
        title="Cancel this request?"
        text={`You will leave ${cancelTarget?.faculty_name || 'faculty'}’s queue and forfeit your place.`}
        action="Cancel Request"
        danger
      />

      {/* Edit Pending Modal */}
      <Modal
        isOpen={Boolean(editAppt)}
        onClose={() => setEditAppt(null)}
        title="Edit Request"
        subtitle="You can adjust your time or note while the request is still pending."
      >
        {editAppt && (
          <form onSubmit={handleSaveEdit}>
            <div className="field">
              <label htmlFor="e-time">Preferred Time</label>
              <input
                className="input"
                type="datetime-local"
                id="e-time"
                min={minBookingTime()}
                value={editTime}
                onChange={(e) => setEditTime(e.target.value)}
                required
              />
            </div>
            <div className="field">
              <label htmlFor="e-reason">Reason</label>
              <textarea
                className="input"
                id="e-reason"
                required
                minLength={5}
                maxLength={500}
                value={editReason}
                onChange={(e) => setEditReason(e.target.value)}
                rows={3}
              />
            </div>
            <div className="modal-actions">
              <button type="button" className="btn" onClick={() => setEditAppt(null)}>
                Cancel
              </button>
              <button type="submit" className="btn primary" disabled={savingEdit}>
                {savingEdit ? 'Saving...' : 'Save Changes'}
              </button>
            </div>
          </form>
        )}
      </Modal>
    </>
  );
}
