import React, { useState } from 'react';
import { Auth } from '../../api/client';
import { API } from '../../api/endpoints';

const DEMOS = [
  { label: 'Dr. Demian A. D’Mello', role: 'FACULTY', u: '4CBCS0003227', p: '160278660114', desc: 'Faculty • CSE' },
  { label: 'Dr. Karthik Pai B H', role: 'FACULTY', u: '4NMIS0015827', p: '837502685563', desc: 'Faculty • CSE' },
  { label: 'A Jathish Krishna', role: 'STUDENT', u: '4CB24CS001', p: '015881399869', desc: 'Student • Sem 5' },
  { label: 'Abhinav Ravindra', role: 'STUDENT', u: '4CB24CS002', p: '087973091141', desc: 'Student • Sem 5' },
  { label: 'Department Admin', role: 'ADMIN', u: 'ADM2026', p: '987654321012', desc: 'Administrator' },
];

export function Login({ onLogin, onLoginSuccess }) {
  const [role, setRole] = useState('STUDENT');
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  const notifyLogin = onLogin || onLoginSuccess;

  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setError('');
    try {
      const data = await API.login(username.trim(), password.trim());
      Auth.save({ access: data.access, refresh: data.refresh, user: data.user });
      if (notifyLogin) notifyLogin(data.user);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const handleDemoFill = (item) => {
    setRole(item.role);
    setUsername(item.u);
    setPassword(item.p);
    setError('');
  };

  return (
    <div className="login">
      <div className="login-art">
        <div className="brand">
          <span className="brand-mark" />
          FacultyConnect
        </div>
        <h1>Know who is in. Visit without the wait.</h1>
        <p className="lead">
          Real-time faculty availability, digital queue tokens, and timetable calendar for the
          Department of Computer Science & Engineering.
        </p>
        <div className="signs">
          <div className="plate">
            <div className="plate-top">
              <span className="cabin">Cabin CSE-103</span>
              <span className="state">
                <span className="lamp st-available" />
                Available
              </span>
            </div>
            <div className="plate-body">
              <h3>Dr. Demian A. D’Mello</h3>
              <div className="role">Professor • CSE</div>
              <div className="plate-note">Walk in, consultation open</div>
            </div>
          </div>
        </div>
      </div>

      <div className="login-form-wrap">
        <form className="login-box" onSubmit={handleSubmit}>
          <h2>Sign in</h2>
          <p className="muted small">Log in with your institution credentials.</p>

          <div className="role-switch" role="tablist" aria-label="Sign in as">
            {[
              ['STUDENT', 'Student'],
              ['FACULTY', 'Faculty'],
              ['ADMIN', 'Admin'],
            ].map(([r, label]) => (
              <button
                key={r}
                type="button"
                role="tab"
                aria-selected={role === r}
                className={`role-btn ${role === r ? 'active' : ''}`}
                onClick={() => {
                  setRole(r);
                  setUsername('');
                  setPassword('');
                  setError('');
                }}
              >
                {label}
              </button>
            ))}
          </div>

          {error && <div className="form-error">{error}</div>}

          <div className="field">
            <label htmlFor="u-id">
              {role === 'FACULTY' ? 'VTU ID (Login ID)' : role === 'STUDENT' ? 'USN (Login ID)' : 'Admin ID'}
            </label>
            <input
              className="input"
              id="u-id"
              required
              autoCapitalize="characters"
              placeholder={role === 'FACULTY' ? 'e.g. 4CBCS0003227' : role === 'STUDENT' ? 'e.g. 4CB24CS001' : 'ADM2026'}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
          </div>

          <div className="field">
            <label htmlFor="u-pw">
              {role === 'ADMIN' ? 'Password' : '12-digit Aadhaar Number (Login Password)'}
            </label>
            <input
              className="input"
              id="u-pw"
              type="password"
              required
              placeholder={role === 'ADMIN' ? '••••••••' : '12-digit Aadhaar (spaces allowed)'}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </div>

          <button className="btn primary" type="submit" disabled={loading}>
            {loading ? 'Signing in...' : 'Sign in'}
          </button>

          <div className="demo">
            <span className="demo-title">Quick demo accounts</span>
            <div className="demo-list">
              {DEMOS.map((d, i) => (
                <button key={i} type="button" className="demo-btn" onClick={() => handleDemoFill(d)}>
                  <span>
                    <b>{d.label}</b>
                    <small>{d.desc}</small>
                  </span>
                  <code>{d.u}</code>
                </button>
              ))}
            </div>
          </div>
        </form>
      </div>
    </div>
  );
}
