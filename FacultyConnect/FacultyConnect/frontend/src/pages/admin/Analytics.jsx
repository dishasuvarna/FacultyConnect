import React, { useEffect, useState } from 'react';
import { API } from '../../api/endpoints';
import { PageHeader } from '../../components/Layout';
import { useToast } from '../../components/Toast';

export function Analytics() {
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const toast = useToast();

  const loadAnalytics = async () => {
    try {
      const res = await API.analytics();
      setData(res);
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAnalytics();
  }, []);

  const total = data?.total_appointments || 0;
  const completed = data?.status_breakdown?.COMPLETED || 0;
  const completionRate = total > 0 ? Math.round((completed / total) * 100) : 0;
  const peakEntries = Object.entries(data?.peak_hours || {}).sort(([a], [b]) => Number(a) - Number(b));
  const maxPeak = Math.max(...peakEntries.map(([, v]) => v), 1);

  return (
    <>
      <PageHeader
        title="Department Analytics"
        lead="Consultation volume, waiting-time statistics, peak hours, faculty workload, and student satisfaction ratings."
      />

      {loading ? (
        <div className="skeleton" style={{ height: 350 }} />
      ) : data ? (
        <>
          <div className="stats" style={{ marginBottom: 22 }}>
            <div className="stat accent">
              <div className="n">{completed}</div>
              <div className="l">Completed visits ({completionRate}% success rate)</div>
            </div>
            <div className="stat">
              <div className="n">~{data.avg_duration_minutes}m</div>
              <div className="l">Avg consultation duration</div>
            </div>
            <div className="stat">
              <div className="n">★ {data.avg_student_rating}</div>
              <div className="l">Student rating ({data.total_feedback_count} reviews)</div>
            </div>
            <div className="stat">
              <div className="n">{total}</div>
              <div className="l">Total booked appointments</div>
            </div>
          </div>

          <div className="two-col">
            <section className="panel">
              <h2>Peak Consultation Hours</h2>
              <p className="lead">Distribution of student consultation visits throughout the day.</p>
              <div className="bars" style={{ marginTop: 16 }}>
                {peakEntries.map(([hour, count]) => (
                  <div key={hour} className="bar-row compact">
                    <span>
                      <b>{/^\d+$/.test(String(hour)) ? `${String(hour).padStart(2, '0')}:00` : hour}</b>
                    </span>
                    <div className="bar">
                      <i
                        style={{
                          width: `${(count / maxPeak) * 100}%`,
                          background: 'var(--brand)',
                        }}
                      />
                    </div>
                    <b>{count}</b>
                  </div>
                ))}
              </div>
            </section>

            <section className="panel">
              <h2>Appointment Outcome Breakdown</h2>
              <p className="lead">Distribution of completed, active, cancelled, and no-show visits.</p>
              <div style={{ display: 'grid', gap: 12, marginTop: 16 }}>
                {[
                  ['COMPLETED', 'Completed consultations', 'var(--s-available)'],
                  ['APPROVED', 'Approved / scheduled', 'var(--s-class)'],
                  ['PENDING', 'Pending approval', '#d97706'],
                  ['REJECTED', 'Declined requests', 'var(--danger)'],
                  ['CANCELLED', 'Cancelled by student', '#64748b'],
                  ['NO_SHOW', 'No-shows', '#475569'],
                ].map(([k, label, color]) => {
                  const count = data.status_breakdown?.[k] || 0;
                  const pct = total > 0 ? Math.round((count / total) * 100) : 0;
                  return (
                    <div key={k}>
                      <div
                        style={{
                          display: 'flex',
                          justifyContent: 'space-between',
                          fontSize: '13.5px',
                          marginBottom: 4,
                        }}
                      >
                        <span style={{ fontWeight: 600 }}>{label}</span>
                        <b>
                          {count} ({pct}%)
                        </b>
                      </div>
                      <div className="bar">
                        <i style={{ width: `${pct}%`, background: color }} />
                      </div>
                    </div>
                  );
                })}
              </div>
            </section>
          </div>

          <section className="panel">
            <h2>Faculty Workload Leaderboard</h2>
            <p className="lead">Top faculty members with the highest completed student consultations.</p>
            {data.top_faculty_workload?.length ? (
              <div className="table-wrap" style={{ boxShadow: 'none', marginTop: 14 }}>
                <table>
                  <thead>
                    <tr>
                      <th>Rank</th>
                      <th>Faculty Name</th>
                      <th>Login ID</th>
                      <th>Cabin</th>
                      <th>Completed Visits</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.top_faculty_workload.map((f, idx) => (
                      <tr key={idx}>
                        <td>
                          <b>#{idx + 1}</b>
                        </td>
                        <td>
                          <b>{f.faculty__first_name || f.faculty__username}</b>
                        </td>
                        <td>
                          <code>{f.faculty__username}</code>
                        </td>
                        <td>{f.faculty__cabin_number || 'Cabin'}</td>
                        <td>
                          <span className="chip ap-approved">{f.completed_count} consultations</span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : (
              <div className="empty">
                <h3>No workload data yet</h3>
                <p>Completed consultations will be graphed here.</p>
              </div>
            )}
          </section>
        </>
      ) : null}
    </>
  );
}
