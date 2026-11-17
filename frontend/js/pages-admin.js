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
  const head = pageHead('Faculty directory', 'Manage faculty members, VTU login IDs, Aadhaar credentials, and live queues.');
  root.innerHTML = head + `<div class="skeleton"></div>`;

  let facList = [];
  let av = [];
  let appts = [];

  async function reload() {
    [facList, av, appts] = await Promise.all([
      API.users({ role: 'FACULTY' }),
      API.availability(),
      API.appointments(),
    ]);
    draw();
  }

  try {
    [facList, av, appts] = await Promise.all([
      API.users({ role: 'FACULTY' }),
      API.availability(),
      API.appointments(),
    ]);
  } catch (e) {
    root.innerHTML = head + errorBox(e.message);
    return;
  }

  const state = { q: '', status: 'ALL' };
  root.innerHTML = head + `
    <div class="toolbar">
      <div class="search">${icon('search')}<input class="input" id="q" type="search" placeholder="Search name, VTU ID, or cabin" aria-label="Search faculty"></div>
      <div class="filters" id="chips"></div>
      <button class="btn primary" id="btn-add-fac" style="margin-left:auto;display:inline-flex;align-items:center;gap:6px">${icon('plus', 16)}Add Faculty</button>
    </div>
    <div id="table"></div>`;
  const $ = (s) => root.querySelector(s);

  function draw() {
    const q = state.q.trim().toLowerCase();
    const avMap = new Map(av.map((x) => [x.faculty, x]));
    const queued = countBy(appts.filter(isActive), (a) => a.faculty);

    const base = facList.filter((f) => {
      const matchQ = !q || `${f.name || f.first_name} ${f.cabin_number || ''} ${f.vtu_id || f.username}`.toLowerCase().includes(q);
      const st = avMap.get(f.id)?.status || f.availability_status || 'OFFLINE';
      const matchSt = state.status === 'ALL' || st === state.status;
      return matchQ && matchSt;
    });

    const countStatus = (s) => facList.filter((f) => {
      const st = avMap.get(f.id)?.status || f.availability_status || 'OFFLINE';
      return s === 'ALL' || st === s;
    }).length;

    $('#chips').innerHTML = `<button class="pill" data-status="ALL" aria-pressed="${state.status === 'ALL'}">All <b>${facList.length}</b></button>`
      + STATUS_ORDER.map((s) => `<button class="pill" data-status="${s}" aria-pressed="${state.status === s}">${lamp(s)}${STATUS[s].label} <b>${countStatus(s)}</b></button>`).join('');

    $('#table').innerHTML = base.length ? `<div class="table-wrap"><table>
      <thead><tr><th>Faculty Name</th><th>VTU ID</th><th>Aadhaar Number</th><th>Cabin</th><th>Status</th><th>In queue</th><th>Actions</th></tr></thead>
      <tbody>${base.map((f) => {
        const st = avMap.get(f.id)?.status || f.availability_status || 'OFFLINE';
        const msg = avMap.get(f.id)?.message;
        const aadhaarFmt = f.aadhaar_number ? f.aadhaar_number.replace(/(\d{4})(\d{4})(\d{4})/, '$1 $2 $3') : 'Not set';
        return `<tr>
          <td><b>${esc(f.name || f.first_name)}</b><span class="sub">${esc(f.designation || 'Faculty')}</span></td>
          <td><code>${esc(f.vtu_id || f.username)}</code></td>
          <td><code>${esc(aadhaarFmt)}</code></td>
          <td>${esc(f.cabin_number || 'Not set')}</td>
          <td><span class="st-inline">${lamp(st)}${statusMeta(st).label}</span>${msg ? `<span class="sub">${esc(msg)}</span>` : ''}</td>
          <td>${queued[f.id] || 0}</td>
          <td>
            <div class="row-acts" style="display:flex;gap:6px">
              <button class="btn sm" data-act="queue" data-id="${f.id}" title="View queue">Queue</button>
              <button class="btn sm" data-act="edit" data-id="${f.id}" title="Edit faculty">${icon('pencil', 14)}Edit</button>
              <button class="btn sm no" data-act="delete" data-id="${f.id}" title="Delete faculty">${icon('trash', 14)}</button>
            </div>
          </td>
        </tr>`;
      }).join('')}</tbody></table></div>`
      : emptyState('No faculty match', 'Clear the search or pick another filter.');
  }
  draw();

  $('#q').addEventListener('input', (e) => { state.q = e.target.value; draw(); });

  $('#btn-add-fac').addEventListener('click', () => {
    Modal.open(`
      <h2>Add Faculty</h2>
      <p class="muted small">New faculty can immediately sign in using their VTU ID and Aadhaar number.</p>
      <form id="add-fac-form" style="margin-top:14px"><div id="fac-err"></div>
        <div class="field"><label for="f-name">Teacher Name</label>
          <input class="input" id="f-name" required placeholder="e.g. Dr. Demian A. D’Mello"></div>
        <div class="field"><label for="f-vtu">VTU ID (Login ID)</label>
          <input class="input" id="f-vtu" required placeholder="e.g. 4CBCS0003227" autocapitalize="characters"></div>
        <div class="field"><label for="f-aadhaar">12-digit Aadhaar Number (Login Password)</label>
          <input class="input" id="f-aadhaar" required maxlength="14" placeholder="e.g. 160278660114"></div>
        <div class="field"><label for="f-desig">Designation</label>
          <input class="input" id="f-desig" placeholder="e.g. Professor, Assistant Professor" value="Assistant Professor"></div>
        <div class="field"><label for="f-cabin">Cabin Number</label>
          <input class="input" id="f-cabin" placeholder="e.g. CSE-105"></div>
        <div class="field"><label for="f-dept">Department</label>
          <input class="input" id="f-dept" value="Computer Science & Engineering"></div>
        <div class="modal-actions">
          <button type="button" class="btn" data-close>Cancel</button>
          <button class="btn primary" type="submit" id="f-sub">Save Faculty</button>
        </div>
      </form>`, {
      onMount(el) {
        el.querySelector('#add-fac-form').addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const sub = el.querySelector('#f-sub');
          sub.disabled = true;
          try {
            await API.createUser({
              role: 'FACULTY',
              name: el.querySelector('#f-name').value.trim(),
              vtu_id: el.querySelector('#f-vtu').value.trim().toUpperCase(),
              aadhaar_number: el.querySelector('#f-aadhaar').value.trim(),
              designation: el.querySelector('#f-desig').value.trim(),
              cabin_number: el.querySelector('#f-cabin').value.trim(),
              department: el.querySelector('#f-dept').value.trim() || 'Computer Science & Engineering',
            });
            Modal.close();
            toast('Faculty added successfully.');
            await reload();
          } catch (ex) {
            el.querySelector('#fac-err').innerHTML = `<div class="form-error">${esc(ex.message)}</div>`;
            sub.disabled = false;
          }
        });
      },
    });
  });

  root.addEventListener('click', async (e) => {
    const chip = e.target.closest('[data-status]');
    if (chip) { state.status = chip.dataset.status; draw(); return; }

    const btn = e.target.closest('[data-act]');
    if (!btn) return;

    const f = facList.find((x) => x.id === Number(btn.dataset.id));
    if (!f) return;

    if (btn.dataset.act === 'queue') {
      try {
        const q = await API.queue(f.id);
        Modal.open(`<h2>${esc(f.name || f.first_name)}</h2><p class="muted small">${q.queue_length} in queue, first come first served.</p>
          <ol class="queue-list" style="margin-top:16px">${q.queue && q.queue.length ? q.queue.map((a) => `<li class="q-row" style="grid-template-columns:44px 1fr auto">
            <div class="q-num">${a.queue_position}</div><div class="q-who"><b>${esc(a.student_name || a.student_username)}</b><span>${esc(a.student_username)}, ${fmtDateTime(a.requested_time)}</span></div>${apptChip(a.status)}</li>`).join('')
            : `<li>${emptyState('Queue is empty', 'Nobody is waiting for this faculty member.')}</li>`}</ol>
          <div class="modal-actions"><button class="btn" data-close>Close</button></div>`, { wide: true });
      } catch (ex) { toast(ex.message, 'err'); }
      return;
    }

    if (btn.dataset.act === 'edit') {
      Modal.open(`
        <h2>Edit Faculty</h2>
        <p class="muted small">Update details or change Aadhaar number to reset login password.</p>
        <form id="edit-fac-form" style="margin-top:14px"><div id="fe-err"></div>
          <div class="field"><label for="fe-name">Teacher Name</label>
            <input class="input" id="fe-name" required value="${esc(f.name || f.first_name)}"></div>
          <div class="field"><label for="fe-vtu">VTU ID (Login ID)</label>
            <input class="input" id="fe-vtu" required value="${esc(f.vtu_id || f.username)}" autocapitalize="characters"></div>
          <div class="field"><label for="fe-aadhaar">12-digit Aadhaar Number (Leave blank to keep password unchanged)</label>
            <input class="input" id="fe-aadhaar" placeholder="${f.aadhaar_number ? `Current: ${f.aadhaar_number}` : 'Enter 12 digits to set password'}" maxlength="14"></div>
          <div class="field"><label for="fe-desig">Designation</label>
            <input class="input" id="fe-desig" value="${esc(f.designation || '')}"></div>
          <div class="field"><label for="fe-cabin">Cabin Number</label>
            <input class="input" id="fe-cabin" value="${esc(f.cabin_number || '')}"></div>
          <div class="field"><label for="fe-dept">Department</label>
            <input class="input" id="fe-dept" value="${esc(f.department || 'Computer Science & Engineering')}"></div>
          <div class="modal-actions">
            <button type="button" class="btn" data-close>Cancel</button>
            <button class="btn primary" type="submit" id="fe-sub">Save Changes</button>
          </div>
        </form>`, {
        onMount(el) {
          el.querySelector('#edit-fac-form').addEventListener('submit', async (ev) => {
            ev.preventDefault();
            const sub = el.querySelector('#fe-sub');
            sub.disabled = true;
            try {
              const payload = {
                name: el.querySelector('#fe-name').value.trim(),
                vtu_id: el.querySelector('#fe-vtu').value.trim().toUpperCase(),
                designation: el.querySelector('#fe-desig').value.trim(),
                cabin_number: el.querySelector('#fe-cabin').value.trim(),
                department: el.querySelector('#fe-dept').value.trim() || 'Computer Science & Engineering',
              };
              const newAadhaar = el.querySelector('#fe-aadhaar').value.trim();
              if (newAadhaar) payload.aadhaar_number = newAadhaar;

              await API.updateUser(f.id, payload);
              Modal.close();
              toast('Faculty updated successfully.');
              await reload();
            } catch (ex) {
              el.querySelector('#fe-err').innerHTML = `<div class="form-error">${esc(ex.message)}</div>`;
              sub.disabled = false;
            }
          });
        },
      });
      return;
    }

    if (btn.dataset.act === 'delete') {
      const confirmed = await Modal.confirm({
        title: 'Remove Faculty?',
        text: `Delete ${f.name || f.first_name} (${f.vtu_id || f.username})? This will delete their account and availability record.`,
        action: 'Delete',
        danger: true,
      });
      if (confirmed) {
        try {
          await API.deleteUser(f.id);
          toast('Faculty removed.');
          await reload();
        } catch (ex) {
          toast(ex.message, 'err');
        }
      }
    }
  });

  // Real-time updates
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

  ctx.poll(async () => {
    if (Modal.el?.open) return;
    await reload();
    ctx.markFresh();
  });
  ctx.markFresh();
};

Pages.students = async function (ctx) {
  const { root } = ctx;
  const head = pageHead('Student directory', 'Manage enrolled students, USN login credentials, Aadhaar passwords, and semesters.');
  root.innerHTML = head + `<div class="skeleton"></div>`;

  let students = [];

  async function reload() {
    students = await API.users({ role: 'STUDENT' });
    draw();
  }

  try {
    students = await API.users({ role: 'STUDENT' });
  } catch (e) {
    root.innerHTML = head + errorBox(e.message);
    return;
  }

  const state = { q: '', sem: 'ALL' };
  root.innerHTML = head + `
    <div class="toolbar">
      <div class="search">${icon('search')}<input class="input" id="q" type="search" placeholder="Search by student name or USN" aria-label="Search students"></div>
      <div class="filters" id="chips"></div>
      <button class="btn primary" id="btn-add-stu" style="margin-left:auto;display:inline-flex;align-items:center;gap:6px">${icon('plus', 16)}Add Student</button>
    </div>
    <div id="table"></div>`;
  const $ = (s) => root.querySelector(s);

  function draw() {
    const q = state.q.trim().toLowerCase();
    const base = students.filter((s) => {
      const matchQ = !q || `${s.name || s.first_name} ${s.username} ${s.usn || ''}`.toLowerCase().includes(q);
      const matchSem = state.sem === 'ALL' || String(s.sem) === state.sem;
      return matchQ && matchSem;
    });

    const sems = ['ALL', '1', '2', '3', '4', '5', '6', '7', '8'];
    const countSem = (sem) => (sem === 'ALL' ? students.length : students.filter((s) => String(s.sem) === sem).length);

    $('#chips').innerHTML = sems.map((sem) => `
      <button class="pill" data-sem="${sem}" aria-pressed="${state.sem === sem}">
        ${sem === 'ALL' ? 'All' : `Sem ${sem}`} <b>${countSem(sem)}</b>
      </button>`).join('');

    $('#table').innerHTML = base.length ? `<div class="table-wrap"><table>
      <thead><tr><th>Student Name</th><th>USN (Login ID)</th><th>Aadhaar Number (Password)</th><th>Semester</th><th>Department</th><th>Actions</th></tr></thead>
      <tbody>${base.map((s) => {
        const aadhaarFmt = s.aadhaar_number ? s.aadhaar_number.replace(/(\d{4})(\d{4})(\d{4})/, '$1 $2 $3') : 'Not set';
        return `<tr>
          <td><b>${esc(s.name || s.first_name)}</b></td>
          <td><code>${esc(s.username || s.usn)}</code></td>
          <td><code>${esc(aadhaarFmt)}</code></td>
          <td><span class="chip ap-approved">Semester ${esc(s.sem || '5')}</span></td>
          <td>${esc(s.department || 'Computer Science & Engineering')}</td>
          <td>
            <div class="row-acts" style="display:flex;gap:6px">
              <button class="btn sm" data-act="edit" data-id="${s.id}">${icon('pencil', 14)}Edit</button>
              <button class="btn sm no" data-act="delete" data-id="${s.id}">${icon('trash', 14)}</button>
            </div>
          </td>
        </tr>`;
      }).join('')}</tbody></table></div>`
      : emptyState('No students match', 'Clear the search, pick another semester, or add a student.');
  }
  draw();

  $('#q').addEventListener('input', (e) => { state.q = e.target.value; draw(); });

  $('#btn-add-stu').addEventListener('click', () => {
    Modal.open(`
      <h2>Add Student</h2>
      <p class="muted small">New students can immediately sign in using their USN and Aadhaar number.</p>
      <form id="add-stu-form" style="margin-top:14px"><div id="stu-err"></div>
        <div class="field"><label for="s-name">Full Name</label>
          <input class="input" id="s-name" required placeholder="e.g. Rahul Sharma"></div>
        <div class="field"><label for="s-usn">USN (Login ID)</label>
          <input class="input" id="s-usn" required placeholder="e.g. 4CB24CS099" autocapitalize="characters"></div>
        <div class="field"><label for="s-aadhaar">12-digit Aadhaar Number (Login Password)</label>
          <input class="input" id="s-aadhaar" required maxlength="14" placeholder="e.g. 015881399869"></div>
        <div class="field"><label for="s-sem">Semester</label>
          <select class="input" id="s-sem" required>
            ${[1, 2, 3, 4, 5, 6, 7, 8].map((n) => `<option value="${n}" ${n === 5 ? 'selected' : ''}>Semester ${n}</option>`).join('')}
          </select></div>
        <div class="field"><label for="s-dept">Department</label>
          <input class="input" id="s-dept" value="Computer Science & Engineering"></div>
        <div class="modal-actions">
          <button type="button" class="btn" data-close>Cancel</button>
          <button class="btn primary" type="submit" id="s-sub">Save Student</button>
        </div>
      </form>`, {
      onMount(el) {
        el.querySelector('#add-stu-form').addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const sub = el.querySelector('#s-sub');
          sub.disabled = true;
          try {
            await API.createUser({
              role: 'STUDENT',
              name: el.querySelector('#s-name').value.trim(),
              usn: el.querySelector('#s-usn').value.trim().toUpperCase(),
              aadhaar_number: el.querySelector('#s-aadhaar').value.trim(),
              sem: Number(el.querySelector('#s-sem').value),
              department: el.querySelector('#s-dept').value.trim() || 'Computer Science & Engineering',
            });
            Modal.close();
            toast('Student added successfully.');
            await reload();
          } catch (ex) {
            el.querySelector('#stu-err').innerHTML = `<div class="form-error">${esc(ex.message)}</div>`;
            sub.disabled = false;
          }
        });
      },
    });
  });

  root.addEventListener('click', async (e) => {
    const chip = e.target.closest('[data-sem]');
    if (chip) { state.sem = chip.dataset.sem; draw(); return; }

    const btn = e.target.closest('[data-act]');
    if (!btn) return;

    const s = students.find((x) => x.id === Number(btn.dataset.id));
    if (!s) return;

    if (btn.dataset.act === 'edit') {
      Modal.open(`
        <h2>Edit Student</h2>
        <p class="muted small">Update details or change Aadhaar number to reset login password.</p>
        <form id="edit-stu-form" style="margin-top:14px"><div id="se-err"></div>
          <div class="field"><label for="se-name">Full Name</label>
            <input class="input" id="se-name" required value="${esc(s.name || s.first_name)}"></div>
          <div class="field"><label for="se-usn">USN (Login ID)</label>
            <input class="input" id="se-usn" required value="${esc(s.username || s.usn)}" autocapitalize="characters"></div>
          <div class="field"><label for="se-aadhaar">12-digit Aadhaar Number (Leave blank to keep password unchanged)</label>
            <input class="input" id="se-aadhaar" placeholder="${s.aadhaar_number ? `Current: ${s.aadhaar_number}` : 'Enter 12 digits to set password'}" maxlength="14"></div>
          <div class="field"><label for="se-sem">Semester</label>
            <select class="input" id="se-sem" required>
              ${[1, 2, 3, 4, 5, 6, 7, 8].map((n) => `<option value="${n}" ${s.sem === n ? 'selected' : ''}>Semester ${n}</option>`).join('')}
            </select></div>
          <div class="field"><label for="se-dept">Department</label>
            <input class="input" id="se-dept" value="${esc(s.department || 'Computer Science & Engineering')}"></div>
          <div class="modal-actions">
            <button type="button" class="btn" data-close>Cancel</button>
            <button class="btn primary" type="submit" id="se-sub">Save Changes</button>
          </div>
        </form>`, {
        onMount(el) {
          el.querySelector('#edit-stu-form').addEventListener('submit', async (ev) => {
            ev.preventDefault();
            const sub = el.querySelector('#se-sub');
            sub.disabled = true;
            try {
              const payload = {
                name: el.querySelector('#se-name').value.trim(),
                usn: el.querySelector('#se-usn').value.trim().toUpperCase(),
                sem: Number(el.querySelector('#se-sem').value),
                department: el.querySelector('#se-dept').value.trim() || 'Computer Science & Engineering',
              };
              const newAadhaar = el.querySelector('#se-aadhaar').value.trim();
              if (newAadhaar) payload.aadhaar_number = newAadhaar;

              await API.updateUser(s.id, payload);
              Modal.close();
              toast('Student updated successfully.');
              await reload();
            } catch (ex) {
              el.querySelector('#se-err').innerHTML = `<div class="form-error">${esc(ex.message)}</div>`;
              sub.disabled = false;
            }
          });
        },
      });
      return;
    }

    if (btn.dataset.act === 'delete') {
      const confirmed = await Modal.confirm({
        title: 'Remove Student?',
        text: `Delete ${s.name || s.first_name} (${s.username || s.usn})? This will cancel their active appointments.`,
        action: 'Delete',
        danger: true,
      });
      if (confirmed) {
        try {
          await API.deleteUser(s.id);
          toast('Student removed.');
          await reload();
        } catch (ex) {
          toast(ex.message, 'err');
        }
      }
    }
  });

  ctx.poll(async () => {
    if (Modal.el?.open) return;
    await reload();
    ctx.markFresh();
  });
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
