/* Profile + password change, shared by all three roles. */
Pages.profile = async function (ctx) {
  const { root } = ctx;
  const head = pageHead('Profile', 'Your account details and password.', false);
  let u;
  try { u = await API.profile(); } catch (e) { root.innerHTML = head + errorBox(e.message); return; }
  const isFaculty = u.role === 'FACULTY';
  const roleName = u.role[0] + u.role.slice(1).toLowerCase();

  root.innerHTML = head + `<div class="profile-grid">
    <section class="panel"><h2>Account</h2><p class="lead">Your name and ID come from the college record.</p>
      <dl class="kv">
        <dt>Name</dt><dd>${esc(displayName(u))}</dd>
        <dt>${u.role === 'STUDENT' ? 'USN' : 'Login ID'}</dt><dd>${esc(u.username)}</dd>
        <dt>Account type</dt><dd>${roleName}</dd>
        ${u.designation ? `<dt>Designation</dt><dd>${esc(u.designation)}</dd>` : ''}
        ${u.department ? `<dt>Department</dt><dd>${esc(u.department)}</dd>` : ''}
      </dl>
      <form id="pf"><div id="pf-msg"></div>
        <div class="field"><label for="p-email">Email</label><input class="input" id="p-email" type="email" value="${esc(u.email || '')}" autocomplete="email"></div>
        ${isFaculty ? `<div class="field"><label for="p-cabin">Cabin number</label><input class="input" id="p-cabin" value="${esc(u.cabin_number || '')}" maxlength="50"><span class="hint">Students see this on your door sign.</span></div>` : ''}
        <button class="btn primary" type="submit">Save details</button></form></section>
    <section class="panel"><h2>Change password</h2><p class="lead">Your Aadhaar number is only a starting password. Choose one that only you know, with letters and numbers.</p>
      <form id="pw"><div id="pw-msg"></div>
        <div class="field"><label for="o-pw">Current password</label><input class="input" id="o-pw" type="password" autocomplete="current-password" required></div>
        <div class="field"><label for="n-pw">New password</label><input class="input" id="n-pw" type="password" autocomplete="new-password" required minlength="8"></div>
        <div class="field"><label for="c-pw">Confirm new password</label><input class="input" id="c-pw" type="password" autocomplete="new-password" required></div>
        <button class="btn primary" type="submit">Update password</button></form></section></div>`;
  const $ = (s) => root.querySelector(s);

  $('#pf').addEventListener('submit', async (e) => {
    e.preventDefault();
    const body = { email: $('#p-email').value.trim() };
    if (isFaculty) body.cabin_number = $('#p-cabin').value.trim();
    try {
      const saved = await API.updateProfile(body);
      Auth.save({ user: saved }); ctx.refreshUser();
      $('#pf-msg').innerHTML = ''; toast('Details saved.');
    } catch (ex) { $('#pf-msg').innerHTML = `<div class="form-error">${esc(ex.message)}</div>`; }
  });
  $('#pw').addEventListener('submit', async (e) => {
    e.preventDefault();
    const msg = $('#pw-msg');
    const n = $('#n-pw').value;
    if (n !== $('#c-pw').value) { msg.innerHTML = '<div class="form-error">The new passwords do not match.</div>'; return; }
    try {
      await API.changePassword({ old_password: $('#o-pw').value.replace(/^([\d\s]+)$/, (m) => m.replace(/\s+/g, '')), new_password: n });
      e.target.reset(); msg.innerHTML = ''; toast('Password updated. Use it next time you sign in.');
    } catch (ex) { msg.innerHTML = `<div class="form-error">${esc(ex.message)}</div>`; }
  });
};
