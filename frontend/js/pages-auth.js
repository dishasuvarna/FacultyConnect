/* Sign-in screen. Students use their USN, faculty use their VTU ID, and admin uses their Admin ID. */
const ROLE_FORM = {
  STUDENT: { idLabel: 'USN', placeholder: '4CB24CS001', hint: 'Sign in with your USN and 12-digit Aadhaar number. Spaces are fine.' },
  FACULTY: { idLabel: 'VTU ID', placeholder: '4CBCS0003227', hint: 'Sign in with your VTU ID and 12-digit Aadhaar number. Spaces are fine.' },
  ADMIN: { idLabel: 'Admin ID', placeholder: 'ADM2026', hint: 'Use the admin password you were given.' },
};

function renderLogin(onSuccess) {
  let role = 'STUDENT';
  const root = document.getElementById('root');
  root.innerHTML = `
  <main class="login">
    <section class="login-art" aria-label="About FacultyConnect">
      <div class="brand"><span class="brand-mark"></span>FacultyConnect</div>
      <div>
        <h1>Know before you knock.</h1>
        <p class="lede">See which faculty are in their cabin, ask for a visit, and watch your place in line move.</p>
      </div>
      <div class="signs" aria-hidden="true">
        <div class="sign"><span class="lamp st-available" style="--d:.5s"></span><b>CSE-101</b><span class="say">Walk in</span></div>
        <div class="sign"><span class="lamp st-class" style="--d:.9s"></span><b>CSE-104</b><span class="say">Back after the bell</span></div>
        <div class="sign"><span class="lamp st-meeting" style="--d:1.3s"></span><b>CSE-109</b><span class="say">Leave a request</span></div>
        <div class="sign"><span class="lamp st-offline" style="--d:1.7s"></span><b>CSE-112</b><span class="say">Not on campus</span></div>
      </div>
    </section>
    <section class="login-panel">
      <div class="login-card">
        <h2>Sign in</h2>
        <p class="sub">Choose how you use FacultyConnect.</p>
        <div class="seg" role="radiogroup" aria-label="Account type">
          ${['STUDENT', 'FACULTY', 'ADMIN'].map((r) => `<button type="button" role="radio" data-role="${r}" aria-checked="${r === role}">${r[0] + r.slice(1).toLowerCase()}</button>`).join('')}
        </div>
        <form id="login-form" novalidate>
          <div id="login-err" role="alert"></div>
          <div class="field"><label for="l-id" id="l-id-label"></label>
            <input class="input" id="l-id" autocomplete="username" autocapitalize="characters" spellcheck="false" required></div>
          <div class="field"><label for="l-pw">Password</label>
            <div class="input-wrap">
              <input class="input" id="l-pw" type="password" autocomplete="current-password" required>
              <button class="toggle" type="button" id="l-toggle" aria-label="Show password">${icon('eye')}</button>
            </div>
            <span class="hint" id="l-hint"></span></div>
          <button class="btn primary" id="l-submit" type="submit">Sign in</button>
        </form>
        <p class="login-foot">Account problems? Ask your department admin to check your ID.</p>
      </div>
    </section>
  </main>`;

  const $ = (id) => root.querySelector(id);
  const apply = () => {
    const cfg = ROLE_FORM[role];
    $('#l-id-label').textContent = cfg.idLabel;
    $('#l-id').placeholder = cfg.placeholder;
    $('#l-hint').textContent = cfg.hint;
    root.querySelectorAll('[data-role]').forEach((b) => b.setAttribute('aria-checked', b.dataset.role === role));
  };
  apply();

  root.querySelectorAll('[data-role]').forEach((b) => b.addEventListener('click', () => {
    role = b.dataset.role; apply(); $('#login-err').innerHTML = ''; $('#l-id').focus();
  }));
  $('#l-toggle').addEventListener('click', () => {
    const pw = $('#l-pw'); pw.type = pw.type === 'password' ? 'text' : 'password';
  });

  $('#login-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const err = $('#login-err');
    const username = $('#l-id').value.trim().toUpperCase();
    let password = $('#l-pw').value;
    if (/^[\d\s]+$/.test(password)) password = password.replace(/\s+/g, ''); // Aadhaar typed with spaces
    if (!username || !password) { err.innerHTML = `<div class="form-error">Enter your ${ROLE_FORM[role].idLabel} and password.</div>`; return; }
    const btn = $('#l-submit'); btn.disabled = true; btn.textContent = 'Signing in';
    try {
      const data = await API.login(username, password);
      if (data.user.role !== role) {
        const actual = data.user.role[0] + data.user.role.slice(1).toLowerCase();
        err.innerHTML = `<div class="form-error">This ID belongs to a ${actual.toLowerCase()} account. Choose “${actual}” above.</div>`;
        return;
      }
      Auth.save(data);
      onSuccess();
    } catch (ex) {
      err.innerHTML = `<div class="form-error">${esc(ex.message)}</div>`;
    } finally {
      btn.disabled = false; btn.textContent = 'Sign in';
    }
  });
}
