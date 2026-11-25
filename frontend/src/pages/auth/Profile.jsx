import React, { useEffect, useState } from 'react';
import { Auth } from '../../api/client';
import { API } from '../../api/endpoints';
import { PageHeader } from '../../components/Layout';
import { displayName } from '../../components/StatusLamp';
import { useToast } from '../../components/Toast';

export function Profile({ user, onProfileUpdated }) {
  const [profile, setProfile] = useState(user || {});
  const [pref, setPref] = useState({
    email_on_approved: true,
    email_on_rejected: true,
    email_on_turn_approaching: true,
    email_on_turn_called: true,
    email_on_cancelled: false,
    in_app_enabled: true,
  });
  const [firstName, setFirstName] = useState(user?.first_name || '');
  const [cabin, setCabin] = useState(user?.cabin_number || '');
  const [desig, setDesig] = useState(user?.designation || '');
  const [oldPw, setOldPw] = useState('');
  const [newPw, setNewPw] = useState('');
  const [savingProf, setSavingProf] = useState(false);
  const [savingPw, setSavingPw] = useState(false);
  const [savingPref, setSavingPref] = useState(false);
  const toast = useToast();

  useEffect(() => {
    API.profile()
      .then((data) => {
        setProfile(data);
        setFirstName(data.first_name || '');
        setCabin(data.cabin_number || '');
        setDesig(data.designation || '');
      })
      .catch(() => {});

    API.notificationPreferences()
      .then((data) => setPref(data))
      .catch(() => {});
  }, []);

  const handleUpdateProfile = async (e) => {
    e.preventDefault();
    setSavingProf(true);
    try {
      const payload = { first_name: firstName.trim() };
      if (profile.role === 'FACULTY') {
        payload.cabin_number = cabin.trim();
        payload.designation = desig.trim();
      }
      const updated = await API.updateProfile(payload);
      setProfile(updated);
      Auth.save({ user: updated });
      if (onProfileUpdated) onProfileUpdated(updated);
      toast('Profile updated successfully.');
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setSavingProf(false);
    }
  };

  const handleChangePassword = async (e) => {
    e.preventDefault();
    setSavingPw(true);
    try {
      await API.changePassword({ old_password: oldPw, new_password: newPw });
      setOldPw('');
      setNewPw('');
      toast('Password changed successfully.');
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setSavingPw(false);
    }
  };

  const handleTogglePref = async (key) => {
    const updated = { ...pref, [key]: !pref[key] };
    setPref(updated);
    setSavingPref(true);
    try {
      await API.updateNotificationPreferences({ [key]: updated[key] });
      toast('Preferences saved.');
    } catch (err) {
      toast(err.message, 'err');
    } finally {
      setSavingPref(false);
    }
  };

  return (
    <>
      <PageHeader title="Your Profile" subtitle="Account details, notification preferences, and security settings." />

      <div className="profile-grid">
        <section className="panel">
          <h2>Account Details</h2>
          <dl className="kv" style={{ marginTop: '16px' }}>
            <dt>Full Name</dt>
            <dd>{displayName(profile)}</dd>
            <dt>Role</dt>
            <dd><span className="chip ap-approved">{profile.role}</span></dd>
            <dt>{profile.role === 'FACULTY' ? 'VTU ID' : profile.role === 'STUDENT' ? 'USN' : 'Username'}</dt>
            <dd><code>{profile.vtu_id || profile.username}</code></dd>
            {profile.sem && (
              <>
                <dt>Semester</dt>
                <dd>Semester {profile.sem}</dd>
              </>
            )}
            {profile.aadhaar_number && (
              <>
                <dt>Aadhaar</dt>
                <dd><code>{profile.aadhaar_number.replace(/(\d{4})(\d{4})(\d{4})/, '$1 $2 $3')}</code></dd>
              </>
            )}
            <dt>Department</dt>
            <dd>{profile.department || 'Computer Science & Engineering'}</dd>
          </dl>

          <form onSubmit={handleUpdateProfile} style={{ borderTop: '1px solid var(--line)', paddingTop: '16px' }}>
            <h3 style={{ fontSize: '16px', marginBottom: '12px' }}>Edit Information</h3>
            <div className="field">
              <label htmlFor="p-name">Display Name</label>
              <input
                className="input"
                id="p-name"
                value={firstName}
                onChange={(e) => setFirstName(e.target.value)}
                required
              />
            </div>
            {profile.role === 'FACULTY' && (
              <div className="row2">
                <div className="field">
                  <label htmlFor="p-cabin">Cabin Number</label>
                  <input
                    className="input"
                    id="p-cabin"
                    value={cabin}
                    onChange={(e) => setCabin(e.target.value)}
                  />
                </div>
                <div className="field">
                  <label htmlFor="p-desig">Designation</label>
                  <input
                    className="input"
                    id="p-desig"
                    value={desig}
                    onChange={(e) => setDesig(e.target.value)}
                  />
                </div>
              </div>
            )}
            <button className="btn primary" type="submit" disabled={savingProf} style={{ marginTop: '6px' }}>
              {savingProf ? 'Saving...' : 'Save Profile'}
            </button>
          </form>
        </section>

        <div style={{ display: 'flex', flexDirection: 'column', gap: '22px' }}>
          <section className="panel">
            <h2>Notification Alerts</h2>
            <p className="lead">Choose which alerts you receive in the app and by email (email needs an address on your profile).</p>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '12px', marginTop: '16px' }}>
              {[
                ['in_app_enabled', 'Live in-app pop-up alerts'],
                ['email_on_approved', 'Appointment Approved alerts'],
                ['email_on_turn_approaching', 'Turn Approaching (Position ≤ 2) alerts'],
                ['email_on_turn_called', 'Call Next / Ready in cabin alerts'],
                ['email_on_rejected', 'Appointment declined alerts'],
                ['email_on_cancelled', 'Appointment cancelled alerts'],
              ].map(([k, label]) => (
                <label key={k} style={{ display: 'flex', alignItems: 'center', gap: '10px', cursor: 'pointer' }}>
                  <input
                    type="checkbox"
                    checked={Boolean(pref[k])}
                    onChange={() => handleTogglePref(k)}
                    disabled={savingPref}
                  />
                  <span style={{ fontSize: '14px', fontWeight: 500 }}>{label}</span>
                </label>
              ))}
            </div>
          </section>

          <section className="panel">
            <h2>Security</h2>
            <p className="lead">Change password or credentials.</p>
            <form onSubmit={handleChangePassword} style={{ marginTop: '14px' }}>
              <div className="field">
                <label htmlFor="old-pw">Current Password / Aadhaar</label>
                <input
                  className="input"
                  id="old-pw"
                  type="password"
                  required
                  value={oldPw}
                  onChange={(e) => setOldPw(e.target.value)}
                />
              </div>
              <div className="field">
                <label htmlFor="new-pw">New Password</label>
                <input
                  className="input"
                  id="new-pw"
                  type="password"
                  required
                  minLength="8"
                  value={newPw}
                  onChange={(e) => setNewPw(e.target.value)}
                />
              </div>
              <button className="btn" type="submit" disabled={savingPw} style={{ marginTop: '4px' }}>
                {savingPw ? 'Updating...' : 'Update Password'}
              </button>
            </form>
          </section>
        </div>
      </div>
    </>
  );
}
