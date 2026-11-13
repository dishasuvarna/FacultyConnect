/* Admin pages: Overview (lamp wall), Faculty directory, All appointments. */

const countBy = (arr, fn) => arr.reduce((m, x) => { const k = fn(x); m[k] = (m[k] || 0) + 1; return m; }, {});

Pages.overview = async function (ctx) {
  const { root } = ctx;
  const head = pageHead('Department overview', 'Live view of every faculty cabin and every queue.');
  root.innerHTML = head + `<div class="skeleton"></div>`;
  let av; let appts;
  try { [av, appts] = await Promise.all([API.availability(), API.appointments()]); }
  catch (e) { root.innerHTML = head + errorBox(e.message); return; }

  function draw() {
    const byStatus = countBy(av, (f) => f.status);
    const active = appts.filter(isActive);
    const perFaculty = countBy(active, (a) => a.faculty);
    const longest = Object.entries(perFaculty).sort((a, b) => b[1] - a[1]).slice(0, 6)
      .map(([id, n]) => ({ n, f: av.find((x) => x.faculty === Number(id)) })).filter((x) => x.f);
    const max = longest[0]?.n || 1;
    const recent = [...appts].sort((a, b) => new Date(b.updated_at) - new Date(a.updated_at)).slice(0, 8);

    root.innerHTML = head + `
      <div class="stats">
        <div class="stat accent"><div class="n">${byStatus.AVAILABLE || 0}</div><div class="l">of ${av.length} faculty available now</div></div>
        <div class="stat"><div class="n">${active.length}</div><div class="l">Students waiting in queues</div></div>
        <div class="stat"><div class="n">${appts.filter((a) => a.status === 'COMPLETED').length}</div><div class="l">Visits completed</div></div>
        <div class="stat"><div class="n">${appts.filter((a) => a.status === 'REJECTED').length}</div><div class="l">Requests rejected</div></div>
      </div>
      <div class="two-col">
        <section class="panel" aria-labelledby="lw">
          <h2 id="lw">Lamp wall</h2><p class="lead">One lamp per faculty cabin. Hover or focus a lamp for the name.</p>
          <div class="lamp-wall">${av.map((f) => `<button class="lamp-cell" title="${esc(f.faculty_name)}: ${statusMeta(f.status).label}" aria-label="${esc(f.faculty_name)}, ${statusMeta(f.status).label}">${lamp(f.status)}</button>`).join('')}</div>
          <div class="legend">${STATUS_ORDER.map((s) => `<span>${lamp(s)}${STATUS[s].label} ${byStatus[s] || 0}</span>`).join('')}</div>
        </section>
        <section class="panel" aria-labelledby="lq">
          <h2 id="lq">Longest queues</h2><p class="lead">Faculty with the most students waiting.</p>
          ${longest.length ? `<div class="bars">${longest.map(({ n, f }) => `<div class="bar-row"><span>${esc(f.faculty_name)}</span><div class="bar"><i style="width:${(n / max) * 100}%"></i></div><b>${n}</b></div>`).join('')}</div>`
            : emptyState('No queues right now', 'Queues fill as students book visits.')}
        </section>
      </div>
      <section class="panel" style="margin-top:22px"><h2>Recent activity</h2><p class="lead">The latest changes across all appointments.</p>
        ${recent.length ? `<div class="table-wrap" style="box-shadow:none"><table style="min-width:560px"><tbody>${recent.map((a) => `<tr>
          <td><b>${esc(a.student_name || a.student_username)}</b><span class="sub">${esc(a.student_username)}</span></td>
          <td>${esc(a.faculty_name || a.faculty_username)}</td><td>${apptChip(a.status)}</td><td class="muted">${ago(a.updated_at)}</td></tr>`).join('')}</tbody></table></div>`
          : emptyState('No activity yet', 'Appointments will appear here.')}
      </section>`;
  }
  draw();
  // WebSocket Real-time event handlers for admin overview
  ctx.onRealtime('availability_updated', (c) => {
    const idx = av.findIndex((x) => x.faculty === c.faculty);
    if (idx >= 0) av[idx] = c;
    else av.push(c);
    draw();
    ctx.markFresh();
  });

  ctx.onRealtime('appointment_created', (a) => {
    if (!appts.some((x) => x.id === a.id)) {
      appts.unshift(a);
      draw();
      ctx.markFresh();
    }
  });

  ctx.onRealtime('appointment_updated', (a) => {
    const idx = appts.findIndex((x) => x.id === a.id);
    if (idx >= 0) appts[idx] = a;
    else appts.unshift(a);
    draw();
    ctx.markFresh();
  });

  ctx.onRealtime('appointment_deleted', (info) => {
    appts = appts.filter((x) => x.id !== info.id);
    draw();
    ctx.markFresh();
  });

  ctx.onRealtime('queue_updated', async () => {
    try {
      appts = await API.appointments();
      draw();
      ctx.markFresh();
    } catch {}
  });

  ctx.poll(async () => { [av, appts] = await Promise.all([API.availability(), API.appointments()]); draw(); ctx.markFresh(); });
  ctx.markFresh();
};

Pages.directory = async function (ctx) {
  const { root } = ctx;
  const head = pageHead('Faculty', 'Status, cabin and queue length for every faculty member.');
  root.innerHTML = head + `<div class="skeleton"></div>`;
  let av; let appts;
  try { [av, appts] = await Promise.all([API.availability(), API.appointments()]); }
  catch (e) { root.innerHTML = head + errorBox(e.message); return; }
  const state = { q: '', status: 'ALL' };
  root.innerHTML = head + `<div class="toolbar">
    <div class="search">${icon('search')}<input class="input" id="q" type="search" placeholder="Search name or cabin" aria-label="Search faculty"></div>
    <div class="filters" id="chips"></div></div><div id="table"></div>`;
  const $ = (s) => root.querySelector(s);

  function draw() {
    const q = state.q.trim().toLowerCase();
    const base = av.filter((f) => !q || `${f.faculty_name} ${f.cabin_number || ''} ${f.faculty_username}`.toLowerCase().includes(q));
    const n = (s) => base.filter((f) => f.status === s).length;
    $('#chips').innerHTML = `<button class="pill" data-status="ALL" aria-pressed="${state.status === 'ALL'}">All <b>${base.length}</b></button>`
      + STATUS_ORDER.map((s) => `<button class="pill" data-status="${s}" aria-pressed="${state.status === s}">${lamp(s)}${STATUS[s].label} <b>${n(s)}</b></button>`).join('');
    const queued = countBy(appts.filter(isActive), (a) => a.faculty);
    const rows = base.filter((f) => state.status === 'ALL' || f.status === state.status);
    $('#table').innerHTML = rows.length ? `<div class="table-wrap"><table>
      <thead><tr><th>Faculty</th><th>Faculty ID</th><th>Cabin</th><th>Status</th><th>In queue</th><th>Action</th></tr></thead>
      <tbody>${rows.map((f) => `<tr>
        <td><b>${esc(f.faculty_name)}</b><span class="sub">${esc(f.designation || '')}</span></td>
        <td>${esc(f.faculty_username)}</td><td>${esc(f.cabin_number || 'Not set')}</td>
        <td><span class="st-inline">${lamp(f.status)}${statusMeta(f.status).label}</span>${f.message ? `<span class="sub">${esc(f.message)}</span>` : ''}</td>
        <td>${queued[f.faculty] || 0}</td>
        <td><button class="btn sm" data-act="queue" data-id="${f.faculty}">View queue</button></td></tr>`).join('')}</tbody></table></div>`
      : emptyState('No faculty match', 'Clear the search or pick another status.');
  }
  draw();
  $('#q').addEventListener('input', (e) => { state.q = e.target.value; draw(); });
  root.addEventListener('click', async (e) => {
    const chip = e.target.closest('[data-status]');
    if (chip) { state.status = chip.dataset.status; draw(); return; }
    const btn = e.target.closest('[data-act="queue"]');
    if (!btn) return;
    const f = av.find((x) => x.faculty === Number(btn.dataset.id));
    try {
      const q = await API.queue(f.faculty);
      Modal.open(`<h2>${esc(f.faculty_name)}</h2><p class="muted small">${q.queue_length} in queue, first come first served.</p>
        <ol class="queue-list" style="margin-top:16px">${q.queue.length ? q.queue.map((a) => `<li class="q-row" style="grid-template-columns:44px 1fr auto">
          <div class="q-num">${a.queue_position}</div><div class="q-who"><b>${esc(a.student_name || a.student_username)}</b><span>${esc(a.student_username)}, ${fmtDateTime(a.requested_time)}</span></div>${apptChip(a.status)}</li>`).join('')
          : `<li>${emptyState('Queue is empty', 'Nobody is waiting for this faculty member.')}</li>`}</ol>
        <div class="modal-actions"><button class="btn" data-close>Close</button></div>`, { wide: true });
    } catch (ex) { toast(ex.message, 'err'); }
  });
  // WebSocket Real-time event handlers for admin overview
  ctx.onRealtime('availability_updated', (c) => {
    const idx = av.findIndex((x) => x.faculty === c.faculty);
    if (idx >= 0) av[idx] = c;
    else av.push(c);
    draw();
    ctx.markFresh();
  });

  ctx.onRealtime('appointment_created', (a) => {
    if (!appts.some((x) => x.id === a.id)) {
      appts.unshift(a);
      draw();
      ctx.markFresh();
    }
  });

  ctx.onRealtime('appointment_updated', (a) => {
    const idx = appts.findIndex((x) => x.id === a.id);
    if (idx >= 0) appts[idx] = a;
    else appts.unshift(a);
    draw();
    ctx.markFresh();
  });

  ctx.onRealtime('appointment_deleted', (info) => {
    appts = appts.filter((x) => x.id !== info.id);
    draw();
    ctx.markFresh();
  });

  ctx.onRealtime('queue_updated', async () => {
    try {
      appts = await API.appointments();
      draw();
      ctx.markFresh();
    } catch {}
  });

  ctx.poll(async () => { [av, appts] = await Promise.all([API.availability(), API.appointments()]); draw(); ctx.markFresh(); });
  ctx.markFresh();
};

Pages.appointments = async function (ctx) {
  const { root } = ctx;
  const head = pageHead('All appointments', 'Review, decide on or remove any appointment in the department.');
  root.innerHTML = head + `<div class="skeleton"></div>`;
  let appts; let av;
  try { [appts, av] = await Promise.all([API.appointments(), API.availability()]); }
  catch (e) { root.innerHTML = head + errorBox(e.message); return; }
  const state = { q: '', status: 'ALL', faculty: '' };
  root.innerHTML = head + `<div class="toolbar">
    <div class="search">${icon('search')}<input class="input" id="q" type="search" placeholder="Search student, USN or faculty" aria-label="Search appointments"></div>
    <select class="input" id="fac" aria-label="Faculty" style="width:auto;max-width:240px"><option value="">All faculty</option>
      ${av.map((f) => `<option value="${f.faculty}">${esc(f.faculty_name)}</option>`).join('')}</select>
    <div class="filters" id="chips"></div></div><div id="table"></div>`;
  const $ = (s) => root.querySelector(s);

  function draw() {
    const q = state.q.trim().toLowerCase();
    const base = appts.filter((a) => (!state.faculty || a.faculty === Number(state.faculty))
      && (!q || `${a.student_name} ${a.student_username} ${a.faculty_name}`.toLowerCase().includes(q)));
    const n = (s) => base.filter((a) => a.status === s).length;
    $('#chips').innerHTML = `<button class="pill" data-status="ALL" aria-pressed="${state.status === 'ALL'}">All <b>${base.length}</b></button>`
      + Object.keys(APPT).map((s) => `<button class="pill" data-status="${s}" aria-pressed="${state.status === s}">${APPT[s].label} <b>${n(s)}</b></button>`).join('');
    const rows = base.filter((a) => state.status === 'ALL' || a.status === state.status)
      .sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
    $('#table').innerHTML = rows.length ? `<div class="table-wrap"><table style="min-width:900px">
      <thead><tr><th>Student</th><th>Faculty</th><th>Preferred time</th><th>Token</th><th>Status</th><th>Actions</th></tr></thead>
      <tbody>${rows.map((a) => `<tr>
        <td><b>${esc(a.student_name || a.student_username)}</b><span class="sub">${esc(a.student_username)}</span></td>
        <td>${esc(a.faculty_name || a.faculty_username)}<span class="sub">${esc(a.faculty_cabin || '')}</span></td>
        <td>${fmtDateTime(a.requested_time)}<span class="sub" style="max-width:240px">${esc(a.reason || '')}</span></td>
        <td>${isActive(a) ? `#${a.queue_position}` : 'None'}</td><td>${apptChip(a.status)}</td>
        <td><div class="row-acts">${decisionButtons(a)}<button class="btn sm" data-act="delete" data-id="${a.id}" aria-label="Delete appointment">${icon('trash', 15)}</button></div></td></tr>`).join('')}</tbody></table></div>`
      : emptyState('No appointments found', 'Try a different filter or search.');
  }
  draw();
  $('#q').addEventListener('input', (e) => { state.q = e.target.value; draw(); });
  $('#fac').addEventListener('change', (e) => { state.faculty = e.target.value; draw(); });
  root.addEventListener('click', async (e) => {
    const chip = e.target.closest('[data-status]');
    if (chip) { state.status = chip.dataset.status; draw(); return; }
    const btn = e.target.closest('[data-act]');
    if (!btn) return;
    const a = appts.find((x) => x.id === Number(btn.dataset.id));
    try {
      if (btn.dataset.act === 'status') {
        btn.disabled = true;
        await changeStatus(a.id, btn.dataset.to, a.student_name || a.student_username);
      } else if (btn.dataset.act === 'delete') {
        if (!(await Modal.confirm({ title: 'Delete this appointment?', text: `${a.student_name || a.student_username} with ${a.faculty_name}. This cannot be undone.`, action: 'Delete', danger: true }))) return;
        await API.deleteAppointment(a.id); toast('Appointment deleted.');
      }
      appts = await API.appointments(); draw();
    } catch (ex) { toast(ex.message, 'err'); btn.disabled = false; }
  });
  // WebSocket Real-time event handlers for all appointments
  ctx.onRealtime('appointment_created', (a) => {
    if (!appts.some((x) => x.id === a.id)) {
      appts.unshift(a);
      if (!Modal.el?.open) draw();
      ctx.markFresh();
    }
  });

  ctx.onRealtime('appointment_updated', (a) => {
    const idx = appts.findIndex((x) => x.id === a.id);
    if (idx >= 0) appts[idx] = a;
    else appts.unshift(a);
    if (!Modal.el?.open) draw();
    ctx.markFresh();
  });

  ctx.onRealtime('appointment_deleted', (info) => {
    appts = appts.filter((x) => x.id !== info.id);
    if (!Modal.el?.open) draw();
    ctx.markFresh();
  });

  ctx.onRealtime('queue_updated', async () => {
    try {
      appts = await API.appointments();
      if (!Modal.el?.open) draw();
      ctx.markFresh();
    } catch {}
  });

  ctx.poll(async () => { if (Modal.el?.open) return; appts = await API.appointments(); draw(); ctx.markFresh(); });
  ctx.markFresh();
};
