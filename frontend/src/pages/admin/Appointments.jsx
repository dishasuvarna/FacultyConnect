import React, { useEffect, useState } from 'react';
import { API } from '../../api/endpoints';
import { Realtime } from '../../api/realtime';
import { Icon } from '../../components/Icons';
import { PageHeader } from '../../components/Layout';
import { ConfirmModal } from '../../components/Modal';
import { APPT, ApptChip, fmtDateTime, isActive } from '../../components/StatusLamp';
import { useToast } from '../../components/Toast';

export function Appointments() {
  const [appts, setAppts] = useState([]);
  const [av, setAv] = useState([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [facultyFilter, setFacultyFilter] = useState('');
  const [statusFilter, setStatusFilter] = useState('ALL');
  const [actionLoadingId, setActionLoadingId] = useState(null);
  const [delTarget, setDelTarget] = useState(null);
  const toast = useToast();

  const loadData = async () => {
    try {
      const [allAppts, avail] = await Promise.all([API.appointments(), API.availability()]);
      setAppts(allAppts || []);
      setAv(avail || []);
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();

    const unsubCreated = Realtime.on('appointment_created', (a) => {
      setAppts((prev) => [a, ...prev.filter((x) => x.id !== a.id)]);
    });

    const unsubUpdated = Realtime.on('appointment_updated', (a) => {
      setAppts((prev) => prev.map((x) => (x.id === a.id ? a : x)));
    });

    const unsubDeleted = Realtime.on('appointment_deleted', (info) => {
      setAppts((prev) => prev.filter((x) => x.id !== info.id));
    });

    const unsubQueue = Realtime.on('queue_updated', async () => {
      try {
        const fresh = await API.appointments();
        setAppts(fresh || []);
      } catch {}
    });

    return () => {
      unsubCreated();
      unsubUpdated();
      unsubDeleted();
      unsubQueue();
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
      await loadData();
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setActionLoadingId(null);
    }
  };

  const handleDelete = async () => {
    if (!delTarget) return;
    try {
      await API.deleteAppointment(delTarget.id);
      toast('Appointment deleted.');
      setDelTarget(null);
      await loadData();
    } catch (err) {
      toast(err.message, 'err');
    }
  };

  const q = search.trim().toLowerCase();
  const base = appts.filter((a) => {
    const matchFac = !facultyFilter || a.faculty === Number(facultyFilter);
    const matchQ =
      !q ||
      `${a.student_name} ${a.student_username} ${a.faculty_name || ''}`
        .toLowerCase()
        .includes(q);
    return matchFac && matchQ;
  });

  const filtered = base
    .filter((a) => statusFilter === 'ALL' || a.status === statusFilter)
    .sort((a, b) => new Date(b.created_at) - new Date(a.created_at));

  const renderDecisionButtons = (a) => {
    const disabled = actionLoadingId === a.id;
    const who = a.student_name || a.student_username;

    if (a.status === 'PENDING') {
      return (
        <>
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
        </>
      );
    }
    if (a.status === 'APPROVED') {
      return (
        <>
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
        </>
      );
    }
    if (a.status === 'SERVING') {
      return (
        <>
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
        </>
      );
    }
    return null;
  };

  return (
    <>
      <PageHeader
        title="All appointments"
        lead="Review, decide on or remove any appointment in the department."
      />

      <div className="toolbar">
        <div className="search">
          <Icon name="search" />
          <input
            className="input"
            type="search"
            placeholder="Search student, USN or faculty"
            aria-label="Search appointments"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>

        <select
          className="input"
          value={facultyFilter}
          onChange={(e) => setFacultyFilter(e.target.value)}
          style={{ width: 'auto', maxWidth: 240 }}
          aria-label="Filter by Faculty"
        >
          <option value="">All faculty</option>
          {av.map((f) => (
            <option key={f.faculty} value={f.faculty}>
              {f.faculty_name}
            </option>
          ))}
        </select>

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
        <div className="skeleton" style={{ height: 320 }} />
      ) : filtered.length ? (
        <div className="table-wrap">
          <table style={{ minWidth: 900 }}>
            <thead>
              <tr>
                <th>Student</th>
                <th>Faculty</th>
                <th>Preferred time</th>
                <th>Token</th>
                <th>Status</th>
                <th>Actions</th>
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
                    {a.faculty_name || a.faculty_username}
                    <span className="sub">{a.faculty_cabin || ''}</span>
                  </td>
                  <td>
                    {fmtDateTime(a.requested_time)}
                    <span className="sub" style={{ maxWidth: 240 }}>
                      {a.reason || ''}
                    </span>
                  </td>
                  <td>{isActive(a) ? `#${a.queue_position}` : 'None'}</td>
                  <td>
                    <ApptChip status={a.status} />
                  </td>
                  <td>
                    <div className="row-acts">
                      {renderDecisionButtons(a)}
                      <button
                        className="btn sm"
                        onClick={() => setDelTarget(a)}
                        aria-label="Delete appointment"
                      >
                        <Icon name="trash" size={15} />
                      </button>
                    </div>
                  </td>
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
          <h3>No appointments found</h3>
          <p>Try a different filter or search.</p>
        </div>
      )}

      {/* Confirm Delete Appointment */}
      <ConfirmModal
        open={!!delTarget}
        title="Delete this appointment?"
        message={`${delTarget?.student_name || delTarget?.student_username} with ${delTarget?.faculty_name}. This cannot be undone.`}
        confirmText="Delete"
        danger
        onConfirm={handleDelete}
        onClose={() => setDelTarget(null)}
      />
    </>
  );
}
