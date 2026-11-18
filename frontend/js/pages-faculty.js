/* Faculty pages: My desk (status + live queue) and All requests (history). */

const NOTE_PRESETS = ['Back in 10 minutes', 'In lecture until the bell', 'Come after lunch', 'Walk in, I am free'];

Pages.desk = async function (ctx) {
  const { root, user } = ctx;
  const head = pageHead('My desk', 'Set your status. Students see it on their board right away, and their requests land in your queue.');
  root.innerHTML = head + `<div class="skeleton"></div>`;

  let me; let appts;
  try { [me, appts] = await Promise.all([API.myAvailability(), API.appointments()]); }
  catch (e) { root.innerHTML = head + errorBox(e.message); return; }

  root.innerHTML = head + `
    <div class="stats" id="stats"></div>
    <div class="desk-grid">
      <section class="panel" aria-labelledby="st-h">
        <h2 id="st-h">Your status</h2>
        <p class="lead">Tap a status to publish it immediately.</p>
        <div class="status-picker" id="picker" role="radiogroup" aria-label="Status"></div>
        <form id="note-form">
          <div class="field" style="margin-bottom:8px"><label for="note">Note for students</label>
            <input class="input" id="note" maxlength="255" placeholder="For example: In lecture till 3 PM"></div>
          <div class="presets" id="presets"></div>
          <div style="margin-top:14px"><button class="btn primary" type="submit">Save note</button></div>
        </form>
        <h3 style="font-size:16px;margin:26px 0 10px">What students see</h3>
        <div id="preview" style="max-width:340px"></div>
      </section>
      <section class="panel" aria-labelledby="q-h">
        <div style="display:flex;justify-content:space-between;align-items:flex-start;flex-wrap:wrap;gap:8px">
          <div>
            <h2 id="q-h">Waiting now</h2>
            <p class="lead">Students check in when they arrive. Call the next checked-in student when you are ready.</p>
          </div>
          <button class="btn sm" type="button" id="btn-token-checkin">${icon('qr', 14)}Cabin Check-in</button>
        </div>
        <div style="margin:12px 0 14px"><button class="btn primary" type="button" id="call-next">Call next student</button></div>
        <ol class="queue-list" id="queue"></ol>
      </section>
    </div>`;
  const $ = (s) => root.querySelector(s);
  $('#note').value = me.message || '';
  $('#presets').innerHTML = NOTE_PRESETS.map((p) => `<button type="button" class="pill" data-preset="${esc(p)}">${esc(p)}</button>`).join('');

  const asPlate = () => ({ ...me, faculty_name: displayName(user), designation: user.designation, cabin_number: user.cabin_number, department: user.department });

  function drawStatus() {
    $('#picker').innerHTML = STATUS_ORDER.map((s) => `
      <button type="button" role="radio" class="status-opt ${STATUS[s].cls}" data-set="${s}" aria-checked="${me.status === s}">
        ${lamp(s)}<span><b>${STATUS[s].label}</b><small>${STATUS[s].hint}</small></span></button>`).join('');
    $('#preview').innerHTML = `<div class="plates" style="display:block">${plateMarkup(asPlate())}</div>`;
  }

  function drawQueue() {
    const active = appts.filter(isActive).sort((a, b) => a.queue_position - b.queue_position);
    const pending = active.filter((a) => a.status === 'PENDING').length;
    const done = appts.filter((a) => a.status === 'COMPLETED').length;
    $('#stats').innerHTML = `
      <div class="stat accent"><div class="n">${active.length}</div><div class="l">In your queue</div></div>
      <div class="stat"><div class="n">${pending}</div><div class="l">Waiting for your reply</div></div>
      <div class="stat"><div class="n">${active.length - pending}</div><div class="l">Approved, not yet seen</div></div>
      <div class="stat"><div class="n">${done}</div><div class="l">Visits completed</div></div>`;
    $('#queue').innerHTML = active.length ? active.map((a, i) => `
      <li class="q-row ${i === 0 ? 'next' : ''}">
        <div class="q-num">${a.queue_position}${i === 0 ? `<small>${a.status === 'SERVING' ? 'Now' : 'Next'}</small>` : ''}</div>
        <div class="q-who"><b>${esc(a.student_name || a.student_username)}</b>
          <span>${esc(a.student_username)}, ${fmtDateTime(a.requested_time)}${a.token ? `, token ${esc(a.token)}` : ''}${a.checked_in_at ? ', checked in' : ''}</span>
          ${a.reason ? `<span style="display:block;color:var(--ink)">${esc(a.reason)}</span>` : ''}
          <span style="display:block;margin-top:4px">${apptChip(a.status)}</span></div>
        <div class="q-acts">${decisionButtons(a)}</div>
      </li>`).join('') : `<li>${emptyState('Queue is empty', 'New requests from students appear here.')}</li>`;
  }
  drawStatus(); drawQueue();

  async function saveAvailability(patch, message) {
    try { me = await API.setMyAvailability(patch); drawStatus(); toast(message); }
    catch (ex) { toast(ex.message, 'err'); }
  }

  root.addEventListener('click', async (e) => {
    const set = e.target.closest('[data-set]');
    if (set && set.dataset.set !== me.status) { saveAvailability({ status: set.dataset.set }, `You are now ${STATUS[set.dataset.set].label.toLowerCase()}.`); return; }
    const callNext = e.target.closest('#call-next');
    if (callNext) {
      callNext.disabled = true;
      try {
        const called = await API.callNext();
        toast(`Calling ${called.student_name || called.student_username} (token ${called.token}).`);
        appts = await API.appointments(); drawQueue();
      } catch (ex) { toast(ex.message, 'err'); }
      callNext.disabled = false;
      return;
    }
    const tokenBtn = e.target.closest('#btn-token-checkin');
    if (tokenBtn) {
      Modal.open(`
        <h2>Cabin Check-in</h2>
        <p class="muted small">Enter the student's 6-character token from their appointment pass.</p>
        <form id="token-form" style="margin-top:16px"><div id="tf-err"></div>
          <div class="field"><label for="tf-token">Token</label>
            <input class="input" id="tf-token" required maxlength="12" placeholder="e.g. 7K3M9P" autocapitalize="characters" style="font-family:monospace;font-size:20px;letter-spacing:0.1em;text-transform:uppercase"></div>
          <div class="modal-actions">
            <button type="button" class="btn" data-close>Cancel</button>
            <button class="btn primary" type="submit" id="tf-sub">Check in Student</button>
          </div>
        </form>`, {
        onMount(el) {
          el.querySelector('#token-form').addEventListener('submit', async (ev) => {
            ev.preventDefault();
            const sub = el.querySelector('#tf-sub');
            sub.disabled = true;
            try {
              const res = await API.qrCheckIn(el.querySelector('#tf-token').value.trim());
              Modal.close();
              toast(`Checked in: ${res.student_name || res.student_username}`);
              appts = await API.appointments(); drawQueue();
            } catch (ex) {
              el.querySelector('#tf-err').innerHTML = `<div class="form-error">${esc(ex.message)}</div>`;
              sub.disabled = false;
            }
          });
        },
      });
      return;
    }
    const preset = e.target.closest('[data-preset]');
    if (preset) { $('#note').value = preset.dataset.preset; $('#note').focus(); return; }
    const st = e.target.closest('[data-act="status"]');
    if (st) {
      const a = appts.find((x) => x.id === Number(st.dataset.id));
      st.disabled = true;
      try { await changeStatus(a.id, st.dataset.to, a.student_name || a.student_username); appts = await API.appointments(); drawQueue(); }
      catch (ex) { toast(ex.message, 'err'); st.disabled = false; }
    }
  });
  $('#note-form').addEventListener('submit', (e) => {
    e.preventDefault();
    const text = $('#note').value.trim();
    saveAvailability({ message: text }, text ? 'Note saved.' : 'Note cleared.');
  });

  // WebSocket Real-time event handlers for faculty desk
  ctx.onRealtime('appointment_created', (a) => {
    if (a.faculty === user.id) {
      if (!appts.some((x) => x.id === a.id)) {
        appts.push(a);
        toast(`New visit request from ${a.student_name || a.student_username}`);
        drawQueue();
        ctx.markFresh();
      }
    }
  });

  ctx.onRealtime('appointment_updated', (a) => {
    if (a.faculty === user.id) {
      const idx = appts.findIndex((x) => x.id === a.id);
      if (idx >= 0) appts[idx] = a;
      else appts.push(a);
      drawQueue();
      ctx.markFresh();
    }
  });

  ctx.onRealtime('appointment_deleted', (info) => {
    if (info.faculty === user.id) {
      appts = appts.filter((x) => x.id !== info.id);
      toast('A student cancelled their visit request.');
      drawQueue();
      ctx.markFresh();
    }
  });

  ctx.onRealtime('queue_updated', async (info) => {
    if (info.faculty_id === user.id) {
      try {
        appts = await API.appointments();
        drawQueue();
        ctx.markFresh();
      } catch { }
    }
  });

  ctx.onRealtime('availability_updated', (c) => {
    if (c.faculty === user.id) {
      me = c;
      $('#note').value = me.message || '';
      drawStatus();
      ctx.markFresh();
    }
  });

  ctx.poll(async () => { appts = await API.appointments(); drawQueue(); ctx.markFresh(); });
  ctx.markFresh();
};

Pages.history = async function (ctx) {
  const { root } = ctx;
  const head = pageHead('All requests', 'Everything students have asked of you, newest first.');
  root.innerHTML = head + `<div class="skeleton"></div>`;
  let appts;
  try { appts = await API.appointments(); } catch (e) { root.innerHTML = head + errorBox(e.message); return; }
  const state = { q: '', status: 'ALL' };

  root.innerHTML = head + `<div class="toolbar">
    <div class="search">${icon('search')}<input class="input" id="q" type="search" placeholder="Search student or USN" aria-label="Search requests"></div>
    <div class="filters" id="chips"></div></div><div id="table"></div>`;
  const $ = (s) => root.querySelector(s);

  function draw() {
    const q = state.q.trim().toLowerCase();
    const base = appts.filter((a) => !q || `${a.student_name} ${a.student_username} ${a.reason || ''}`.toLowerCase().includes(q));
    const n = (s) => base.filter((a) => a.status === s).length;
    $('#chips').innerHTML = `<button class="pill" data-status="ALL" aria-pressed="${state.status === 'ALL'}">All <b>${base.length}</b></button>`
      + Object.keys(APPT).map((s) => `<button class="pill" data-status="${s}" aria-pressed="${state.status === s}">${APPT[s].label} <b>${n(s)}</b></button>`).join('');
    const rows = base.filter((a) => state.status === 'ALL' || a.status === state.status)
      .sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
    $('#table').innerHTML = rows.length ? `<div class="table-wrap"><table>
      <thead><tr><th>Student</th><th>Preferred time</th><th>Reason</th><th>Token</th><th>Status</th><th>Action</th></tr></thead>
      <tbody>${rows.map((a) => `<tr>
        <td><b>${esc(a.student_name || a.student_username)}</b><span class="sub">${esc(a.student_username)}</span></td>
        <td>${fmtDateTime(a.requested_time)}<span class="sub">Asked ${ago(a.created_at)}</span></td>
        <td style="max-width:280px">${esc(a.reason || 'No reason given')}</td>
        <td>${isActive(a) ? `#${a.queue_position}` : 'None'}</td>
        <td>${apptChip(a.status)}</td>
        <td><div class="row-acts">${decisionButtons(a) || '<span class="muted small">Closed</span>'}</div></td></tr>`).join('')}</tbody></table></div>`
      : emptyState('No requests found', 'Try a different filter or search.');
  }
  draw();

  $('#q').addEventListener('input', (e) => { state.q = e.target.value; draw(); });
  root.addEventListener('click', async (e) => {
    const chip = e.target.closest('[data-status]');
    if (chip) { state.status = chip.dataset.status; draw(); return; }
    const st = e.target.closest('[data-act="status"]');
    if (!st) return;
    const a = appts.find((x) => x.id === Number(st.dataset.id));
    st.disabled = true;
    try { await changeStatus(a.id, st.dataset.to, a.student_name || a.student_username); appts = await API.appointments(); draw(); }
    catch (ex) { toast(ex.message, 'err'); st.disabled = false; }
  });
  // WebSocket Real-time event handlers for faculty history
  ctx.onRealtime('appointment_created', (a) => {
    if (a.faculty === user.id && !appts.some((x) => x.id === a.id)) {
      appts.unshift(a);
      draw();
      ctx.markFresh();
    }
  });

  ctx.onRealtime('appointment_updated', (a) => {
    if (a.faculty === user.id) {
      const idx = appts.findIndex((x) => x.id === a.id);
      if (idx >= 0) appts[idx] = a;
      else appts.unshift(a);
      draw();
      ctx.markFresh();
    }
  });

  ctx.onRealtime('appointment_deleted', (info) => {
    if (info.faculty === user.id) {
      appts = appts.filter((x) => x.id !== info.id);
      draw();
      ctx.markFresh();
    }
  });

  ctx.poll(async () => { appts = await API.appointments(); draw(); ctx.markFresh(); });
  ctx.markFresh();
};
