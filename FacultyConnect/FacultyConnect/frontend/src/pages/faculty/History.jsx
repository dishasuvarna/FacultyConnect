import React, { useEffect, useState } from 'react';
import { API } from '../../api/endpoints';
import { Realtime } from '../../api/realtime';
import { Icon } from '../../components/Icons';
import { PageHeader } from '../../components/Layout';
import { ago, APPT, ApptChip, fmtDateTime, isActive } from '../../components/StatusLamp';
import { useToast } from '../../components/Toast';

export function History({ user }) {
  const [appts, setAppts] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [actionLoadingId, setActionLoadingId] = useState(null);
  const toast = useToast();

  const loadAppointments = async () => {
    try {
      const data = await API.appointments();
      setAppts(data || []);
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAppointments();

    const unsubCreated = Realtime.on('appointment_created', (a) => {
      if (a.faculty === user.id) {
        setAppts((prev) => [a, ...prev.filter((x) => x.id !== a.id)]);
      }
    });

    const unsubUpdated = Realtime.on('appointment_updated', (a) => {
      if (a.faculty === user.id) {
        setAppts((prev) => prev.map((x) => (x.id === a.id ? a : x)));
      }
    });

    const unsubDeleted = Realtime.on('appointment_deleted', (info) => {
      if (info.faculty === user.id) {
        setAppts((prev) => prev.filter((x) => x.id !== info.id));
      }
    });

    return () => {
      unsubCreated();
      unsubUpdated();
      unsubDeleted();
    };
  }, []);

  const handleDecision = async (id, to, who) => {
    setActionLoadingId(id);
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
      await loadAppointments();
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setActionLoadingId(null);
    }
  };

  const q = search.trim().toLowerCase();
  const base = appts.filter(
    (a) =>
      !q ||
      `${a.student_name} ${a.student_username} ${a.reason || ''}`
        .toLowerCase()
        .includes(q)
  );

  const filtered = base
    .filter((a) => statusFilter === 'ALL' || a.status === statusFilter)
    .sort((a, b) => new Date(b.created_at) - new Date(a.created_at));

  const renderDecisionButtons = (a) => {
    const disabled = actionLoadingId === a.id;
    const who = a.student_name || a.student_username;

    if (a.status === 'PENDING') {
      return (
        <div className="row-acts">
          <button
            className="btn sm ok"
            disabled={disabled}
            onClick={() => handleDecision(a.id, 'APPROVED', who)}
          >
            Approve
          </button>
          <button
            className="btn sm no"
            disabled={disabled}
            onClick={() => handleDecision(a.id, 'REJECTED', who)}
          >
            Reject
          </button>
        </div>
      );
    }
    if (a.status === 'APPROVED') {
      return (
        <div className="row-acts">
          <button
            className="btn sm primary"
            disabled={disabled}
            onClick={() => handleDecision(a.id, 'COMPLETED', who)}
          >
            Mark done
          </button>
          <button
            className="btn sm no"
            disabled={disabled}
            onClick={() => handleDecision(a.id, 'NO_SHOW', who)}
          >
            No-show
          </button>
          <button
            className="btn sm no"
            disabled={disabled}
            onClick={() => handleDecision(a.id, 'REJECTED', who)}
          >
            Reject
          </button>
        </div>
      );
    }
    if (a.status === 'SERVING') {
      return (
        <div className="row-acts">
          <button
            className="btn sm primary"
            disabled={disabled}
            onClick={() => handleDecision(a.id, 'COMPLETED', who)}
          >
            Done
          </button>
          <button
            className="btn sm"
            disabled={disabled}
            onClick={() => handleDecision(a.id, 'SKIP', who)}
          >
            Skip
          </button>
          <button
            className="btn sm no"
            disabled={disabled}
            onClick={() => handleDecision(a.id, 'NO_SHOW', who)}
          >
            No-show
          </button>
        </div>
      );
    }
    return <span className="muted small">Closed</span>;
  };

  return (
    <>
      <PageHeader
        title="All requests"
        lead="Everything students have asked of you, newest first."
      />

      <div className="toolbar">
        <div className="search">
          <Icon name="search" />
          <input
            className="input"
            type="search"
            placeholder="Search student or USN"
            aria-label="Search requests"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        <div className="filters">
          <button
            className="pill"
            aria-pressed={statusFilter === 'ALL'}
            onClick={() => setStatusFilter('ALL')}
          >
            All <b>{base.length}</b>
          </button>
          {Object.keys(APPT).map((s) => {
            const count = base.filter((a) => a.status === s).length;
            return (
              <button
                key={s}
                className="pill"
                aria-pressed={statusFilter === s}
                onClick={() => setStatusFilter(s)}
              >
                {APPT[s].label} <b>{count}</b>
              </button>
            );
          })}
        </div>
      </div>

      {loading ? (
        <div className="skeleton" style={{ height: 260 }} />
      ) : filtered.length ? (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Student</th>
                <th>Preferred time</th>
                <th>Reason</th>
                <th>Token</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((a) => (
                <tr key={a.id}>
                  <td>
                    <b>{a.student_name || a.student_username}</b>
                    <span className="sub">{a.student_username}</span>
                  </td>
                  <td>
                    {fmtDateTime(a.requested_time)}
                    <span className="sub">Asked {ago(a.created_at)}</span>
                  </td>
                  <td style={{ maxWidth: 280 }}>{a.reason || 'No reason given'}</td>
                  <td>{isActive(a) ? `#${a.queue_position}` : 'None'}</td>
                  <td>
                    <ApptChip status={a.status} />
                  </td>
                  <td>{renderDecisionButtons(a)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="empty">
          <div className="icon">
            <Icon name="ticket" size={40} />
          </div>
          <h3>No requests found</h3>
          <p>Try a different filter or search.</p>
        </div>
      )}
    </>
  );
}
