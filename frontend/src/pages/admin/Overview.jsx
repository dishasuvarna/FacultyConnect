import React, { useEffect, useState } from 'react';
import { API } from '../../api/endpoints';
import { Realtime } from '../../api/realtime';
import { PageHeader } from '../../components/Layout';
import {
  ago,
  ApptChip,
  isActive,
  Lamp,
  STATUS,
  STATUS_ORDER,
  statusMeta,
} from '../../components/StatusLamp';
import { useToast } from '../../components/Toast';

const countBy = (arr, fn) =>
  arr.reduce((m, x) => {
    const k = fn(x);
    m[k] = (m[k] || 0) + 1;
    return m;
  }, {});

export function Overview() {
  const [av, setAv] = useState([]);
  const [appts, setAppts] = useState([]);
  const [loading, setLoading] = useState(true);
  const toast = useToast();

  const loadData = async () => {
    try {
      const [avail, allAppts] = await Promise.all([API.availability(), API.appointments()]);
      setAv(avail || []);
      setAppts(allAppts || []);
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();

    const unsubAvail = Realtime.on('availability_updated', (c) => {
      setAv((prev) => {
        const idx = prev.findIndex((x) => x.faculty === c.faculty);
        if (idx >= 0) {
          const next = [...prev];
          next[idx] = c;
          return next;
        }
        return [...prev, c];
      });
    });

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
      unsubAvail();
      unsubCreated();
      unsubUpdated();
      unsubDeleted();
      unsubQueue();
    };
  }, []);

  const byStatus = countBy(av, (f) => f.status);
  const active = appts.filter(isActive);
  const perFaculty = countBy(active, (a) => a.faculty);
  const longest = Object.entries(perFaculty)
    .sort((a, b) => b[1] - a[1])
    .slice(0, 6)
    .map(([id, n]) => ({ n, f: av.find((x) => x.faculty === Number(id)) }))
    .filter((x) => x.f);
  const maxQueue = longest[0]?.n || 1;

  const recent = [...appts]
    .sort((a, b) => new Date(b.updated_at) - new Date(a.updated_at))
    .slice(0, 8);

  return (
    <>
      <PageHeader
        title="Department overview"
        lead="Live view of every faculty cabin and every queue."
      />

      {loading ? (
        <div className="skeleton" style={{ height: 320 }} />
      ) : (
        <>
          <div className="stats">
            <div className="stat accent">
              <div className="n">{byStatus.AVAILABLE || 0}</div>
              <div className="l">of {av.length} faculty available now</div>
            </div>
            <div className="stat">
              <div className="n">{active.length}</div>
              <div className="l">Students waiting in queues</div>
            </div>
            <div className="stat">
              <div className="n">{appts.filter((a) => a.status === 'COMPLETED').length}</div>
              <div className="l">Visits completed</div>
            </div>
            <div className="stat">
              <div className="n">{appts.filter((a) => a.status === 'REJECTED').length}</div>
              <div className="l">Requests rejected</div>
            </div>
          </div>

          <div className="two-col">
            <section className="panel" aria-labelledby="lw">
              <h2 id="lw">Lamp wall</h2>
              <p className="lead">One lamp per faculty cabin. Hover or focus a lamp for the name.</p>
              <div className="lamp-wall">
                {av.map((f) => (
                  <button
                    key={f.faculty}
                    className="lamp-cell"
                    title={`${f.faculty_name}: ${statusMeta(f.status).label}`}
                    aria-label={`${f.faculty_name}, ${statusMeta(f.status).label}`}
                  >
                    <Lamp status={f.status} />
                  </button>
                ))}
              </div>
              <div className="legend">
                {STATUS_ORDER.map((s) => (
                  <span key={s}>
                    <Lamp status={s} />
                    {STATUS[s].label} {byStatus[s] || 0}
                  </span>
                ))}
              </div>
            </section>

            <section className="panel" aria-labelledby="lq">
              <h2 id="lq">Longest queues</h2>
              <p className="lead">Faculty with the most students waiting.</p>
              {longest.length ? (
                <div className="bars">
                  {longest.map(({ n, f }) => (
                    <div key={f.faculty} className="bar-row">
                      <span>{f.faculty_name}</span>
                      <div className="bar">
                        <i style={{ width: `${(n / maxQueue) * 100}%` }} />
                      </div>
                      <b>{n}</b>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="empty" style={{ padding: '24px 0' }}>
                  <h3>No queues right now</h3>
                  <p>Queues fill as students book visits.</p>
                </div>
              )}
            </section>
          </div>

          <section className="panel" style={{ marginTop: 22 }}>
            <h2>Recent activity</h2>
            <p className="lead">The latest changes across all appointments.</p>
            {recent.length ? (
              <div className="table-wrap" style={{ boxShadow: 'none' }}>
                <table style={{ minWidth: 560 }}>
                  <tbody>
                    {recent.map((a) => (
                      <tr key={a.id}>
                        <td>
                          <b>{a.student_name || a.student_username}</b>
                          <span className="sub">{a.student_username}</span>
                        </td>
                        <td>{a.faculty_name || a.faculty_username}</td>
                        <td>
                          <ApptChip status={a.status} />
                        </td>
                        <td className="muted">{ago(a.updated_at)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="empty">
                <h3>No activity yet</h3>
                <p>Appointments will appear here.</p>
              </div>
            )}
          </section>
        </>
      )}
    </>
  );
}
