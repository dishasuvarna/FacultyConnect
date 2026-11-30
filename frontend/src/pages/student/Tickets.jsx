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

    const unsubCreated = Realtime.on('appointment_created', (a) => {
      if (Number(a.student) === Number(user.id)) {
        setAppts((prev) => [...prev.filter((x) => x.id !== a.id), a]);
        loadData();
      }
    });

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
      if (posData.faculty_id != null) {
        setQueues((prev) => {
          const next = new Map(prev);
          next.set(posData.faculty_id, {
            ...(next.get(posData.faculty_id) || {}),
            faculty_id: posData.faculty_id,
            queue_length: posData.queue_length,
          });
          return next;
        });
      }
    });

    const unsubUpd = Realtime.on('appointment_updated', (a) => {
      if (Number(a.student) === Number(user.id)) {
        setAppts((prev) => [...prev.filter((x) => x.id !== a.id), a]);
      }
    });

    const unsubDel = Realtime.on('appointment_deleted', (info) => {
      if (Number(info.student) === Number(user.id)) {
        setAppts((prev) => prev.filter((x) => x.id !== info.id));
      }
    });

    const poll = window.setInterval(loadData, 12000);
    const onFocus = () => { if (document.visibilityState === 'visible') loadData(); };
    document.addEventListener('visibilitychange', onFocus);
    return () => {
      window.clearInterval(poll);
      document.removeEventListener('visibilitychange', onFocus);
      unsubCreated();
      unsubPos();
      unsubUpd();
      unsubDel();
    };
  }, [user?.id]);

  const handleCheckIn = async (id) => {
    try {
      await API.checkIn(id);
      toast('You are checked in! Please wait to be called.');
      await loadData();
    } catch (err) {
      toast(err.message, 'err');
    }
  };

  const handleHold = async (a) => {
    try {
      await API.holdPlace(a.id, !a.hold_place);
      toast(a.hold_place
        ? 'Hold removed. Please stay nearby.'
        : 'You can leave. We will call you shortly before your turn. Check in when you are back.');
      await loadData();
    } catch (err) {
      toast(err.message, 'err');
    }
  };

  const handleMoveNext = async (a) => {
    try {
      const res = await API.moveToNextSlot(a.id);
      toast(`Moved to ${fmtDateTime(res.requested_time)}. Your token and priority are unchanged.`);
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
    .sort((a, b) => {
      if (a.status === 'SERVING' && b.status !== 'SERVING') return -1;
      if (b.status === 'SERVING' && a.status !== 'SERVING') return 1;
      const ap = Number(a.queue_position || 999999);
      const bp = Number(b.queue_position || 999999);
      return ap - bp || new Date(a.created_at || a.requested_time) - new Date(b.created_at || b.requested_time);
    });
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
                        {a.status === 'PENDING' && a.time_mode === 'AUTO' && ' (tentative)'}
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

                    {live && a.status === 'APPROVED' && a.delay_minutes > 0 && (
                      <div
                        style={{
                          margin: '6px 0',
                          background: '#fffbeb',
                          color: '#92400e',
                          padding: '6px 10px',
                          borderRadius: 8,
                          fontSize: 13,
                          fontWeight: 600,
                        }}
                      >
                        ⏱ Faculty is running late: your visit is now expected around{' '}
                        {new Date(a.expected_start_time).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}{' '}
                        (about {a.delay_minutes} min later than booked). Your place is kept.
                        <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginTop: 8 }}>
                          <button type="button" className="btn sm" onClick={() => handleHold(a)}>
                            {a.hold_place ? 'Stop holding' : 'Hold my place, call me'}
                          </button>
                          <button
                            type="button"
                            className={`btn sm ${a.rebook_suggested ? 'primary' : ''}`}
                            onClick={() => handleMoveNext(a)}
                          >
                            Move me to the next free slot
                          </button>
                        </div>
                      </div>
                    )}
                    {live && a.status === 'APPROVED' && a.hold_place && !(a.delay_minutes > 0) && (
                      <div style={{ margin: '6px 0', fontSize: 13 }}>
                        You asked to be called before your turn.{' '}
                        <button type="button" className="btn sm" onClick={() => handleHold(a)}>Stop holding</button>
                      </div>
                    )}
                    {live && a.grace_expired && (
                      <div style={{ margin: '6px 0', color: '#b45309', fontSize: 13, fontWeight: 600 }}>
                        Your slot started more than 10 minutes ago and you have not checked in. Check in now, or others will be seen first.
                      </div>
                    )}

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

                    <div style={{display:'flex',gap:7,alignItems:'center',flexWrap:'wrap',marginTop:7}}>
                      <span className="pill" style={{fontSize:11}}>Priority: {a.priority || 'MEDIUM'} · {a.faculty_priority_override ? 'Faculty override' : `AI score ${a.priority_score ?? 40}/100`}</span>
                      {a.ai_analysis?.recurrence_count > 0 && <span className="pill" style={{fontSize:11}}>Repeated issue · {a.ai_analysis.recurrence_count} earlier</span>}
                    </div>
                    {a.status === 'PENDING' && a.time_mode === 'AUTO' && <small style={{display:'block',marginTop:3,color:'var(--muted)'}}>This time was assigned automatically. It can move earlier or later until the faculty member approves, and you will be notified.</small>}
                    {a.reschedule_count > 0 && a.original_time && <small style={{display:'block',marginTop:3,color:'var(--muted)'}}>Moved {a.reschedule_count} time(s) from {fmtDateTime(a.original_time)} because of request priorities or a freed slot.</small>}
                    {a.deadline && <small style={{display:'block',marginTop:3,color:'var(--muted)'}}>Your deadline: {fmtDateTime(a.deadline)}</small>}
                    {a.faculty_priority_override && <small style={{display:'block',marginTop:3,color:'var(--muted)'}}>AI recommended {a.recommended_priority}; faculty adjusted it. Reason: {a.faculty_override_reason}</small>}
                    {a.ai_analysis?.explanation && <small style={{display:'block',marginTop:5,color:'var(--muted)'}}>Why this priority? ({a.ai_source === 'LLM' ? 'language model' : a.ai_source === 'EMERGENCY' ? 'emergency fast path' : 'local fallback'}) {a.ai_analysis.explanation}</small>}
                    {a.ai_analysis?.evidence?.length > 0 && <small style={{display:'block',marginTop:3,color:'var(--muted)'}}>Evidence considered: {a.ai_analysis.evidence.join(' · ')}</small>}
                    {a.is_emergency && <div role="alert" style={{marginTop:8,padding:8,border:'1px solid #b42318',borderRadius:7,color:'#b42318'}}>Potential emergency detected. Call India emergency services at <a href="tel:112">112</a> now; do not wait for this appointment.</div>}
                    {a.reason && <div className="ticket-reason">{a.reason}</div>}
                    {a.faculty_response_reason && <div className="ticket-reason"><b>Faculty response:</b> {a.faculty_response_reason}</div>}
                    {a.ai_analysis?.previous_decline_reasons?.length > 0 && <small style={{display:'block',marginTop:4,color:'var(--muted)'}}>Earlier decline reasons on similar requests: {a.ai_analysis.previous_decline_reasons.join(' · ')}</small>}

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
