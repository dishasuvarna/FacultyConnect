/* Student pages: Faculty board (availability + booking) and My tokens (appointments + queue). */

Pages.board = async function (ctx) {
  const { root } = ctx;
  const head = pageHead('Faculty board', 'See who is in before you walk over. Book a visit and track your place in line.');
  root.innerHTML = head + `<div class="plates">${'<div class="skeleton"></div>'.repeat(6)}</div>`;

  let list; let mine;
  try { [list, mine] = await Promise.all([API.availability(), API.appointments()]); }
  catch (e) { root.innerHTML = head + errorBox(e.message); return; }

  const state = { q: '', status: 'ALL', dept: '' };
  const flash = new Set();
  let apptSig = '';
  const sigOf = (a) => JSON.stringify(a.map((x) => [x.id, x.status, x.queue_position]));
  apptSig = sigOf(mine);

  root.innerHTML = head + `
    <div class="toolbar">
      <div class="search">${icon('search')}<input class="input" id="q" type="search" placeholder="Search by name or cabin" aria-label="Search faculty"></div>
      <select class="input" id="dept" aria-label="Department" style="width:auto" hidden></select>
      <div class="filters" id="chips" role="group" aria-label="Filter by status"></div>
    </div>
    <div class="plates" id="grid"></div>`;
  const $ = (s) => root.querySelector(s);

  function draw() {
    const depts = [...new Set(list.map((f) => f.department).filter(Boolean))].sort();
    const sel = $('#dept');
    if (depts.length > 1) {
      sel.hidden = false;
      sel.innerHTML = `<option value="">All departments</option>` + depts.map((d) => `<option ${state.dept === d ? 'selected' : ''}>${esc(d)}</option>`).join('');
    }
    const q = state.q.trim().toLowerCase();
    const base = list.filter((f) => (!state.dept || f.department === state.dept)
      && (!q || `${f.faculty_name} ${f.cabin_number || ''} ${f.designation || ''}`.toLowerCase().includes(q)));
    const count = (s) => base.filter((f) => f.status === s).length;
    $('#chips').innerHTML = `<button class="pill" data-status="ALL" aria-pressed="${state.status === 'ALL'}">All <b>${base.length}</b></button>`
      + STATUS_ORDER.map((s) => `<button class="pill" data-status="${s}" aria-pressed="${state.status === s}">${lamp(s)}${STATUS[s].label} <b>${count(s)}</b></button>`).join('');

    const shown = base.filter((f) => state.status === 'ALL' || f.status === state.status);
    const active = new Map(mine.filter(isActive).map((a) => [a.faculty, a]));
    $('#grid').innerHTML = shown.length ? shown.map((f) => {
      const a = active.get(f.faculty);
      const badge = a ? `<span class="token-badge">${icon('ticket', 14)}Your place: ${a.queue_position}</span>` : '';
      const foot = a
        ? `<button class="btn sm" data-act="tickets">View token</button>`
        : `<button class="btn sm ${f.status === 'AVAILABLE' ? 'primary' : ''}" data-act="book" data-id="${f.faculty}">Book a visit</button>`;
      return plateMarkup(f, { flash: flash.has(f.faculty), badge, foot });
    }).join('') : `<div style="grid-column:1/-1">${emptyState('No faculty match', 'Clear the search or pick another status.')}</div>`;
  }
  draw();

  $('#q').addEventListener('input', (e) => { state.q = e.target.value; draw(); });
  $('#dept').addEventListener('change', (e) => { state.dept = e.target.value; draw(); });
  root.addEventListener('click', (e) => {
    const chip = e.target.closest('[data-status]');
    if (chip) { state.status = chip.dataset.status; draw(); return; }
    const btn = e.target.closest('[data-act]');
    if (!btn) return;
    if (btn.dataset.act === 'tickets') location.hash = '#/tickets';
    if (btn.dataset.act === 'book') openBook(list.find((f) => f.faculty === Number(btn.dataset.id)));
  });

  async function openBook(f) {
    let qInfo = null;
    try { qInfo = await API.queue(f.faculty); } catch { /* hint is optional */ }
    const st = statusMeta(f.status);
    const waiting = qInfo ? qInfo.queue_length : null;
    const hint = waiting === null ? '' : `<div class="queue-hint">${icon('ticket')}<span>${waiting === 0
      ? 'No one is waiting. You would be first in line.'
      : `${waiting} student${waiting > 1 ? 's' : ''} waiting. You would be number ${waiting + 1}.`}</span></div>`;
    const offline = f.status === 'OFFLINE'
      ? `<div class="queue-hint warn-hint">${icon('clock')}<span>Marked offline right now. Your request waits in their queue until they respond.</span></div>` : '';
    const d = new Date(Date.now() + 60 * 60000); d.setMinutes(Math.ceil(d.getMinutes() / 15) * 15, 0, 0);
    Modal.open(`
      <h2>Book a visit</h2>
      <p class="muted small">Your request joins the queue. The faculty member approves or rejects it.</p>
      <div class="modal-plate"><div><b>${esc(f.faculty_name)}</b><small>${esc(f.designation || '')}${f.cabin_number ? `, cabin ${esc(f.cabin_number)}` : ''}</small></div>
        <span class="st-inline">${lamp(f.status)}${st.label}</span></div>
      ${hint}${offline}
      <form id="book-form"><div id="book-err"></div>
        <div class="field"><label for="b-time">Preferred time</label>
          <input class="input" type="datetime-local" id="b-time" min="${minBookingTime()}" value="${toLocalInput(d)}" required></div>
        <div class="field"><label for="b-reason">What do you need help with?</label>
          <textarea class="input" id="b-reason" minlength="5" maxlength="500" required placeholder="For example: doubt in the DBMS assignment"></textarea></div>
        <div class="modal-actions"><button type="button" class="btn" data-close>Cancel</button>
          <button class="btn primary" type="submit" id="b-send">Send request</button></div>
      </form>`, {
      onMount(el) {
        el.querySelector('#book-form').addEventListener('submit', async (ev) => {
          ev.preventDefault();
          const send = el.querySelector('#b-send'); send.disabled = true;
          try {
            const res = await API.createAppointment({
              faculty: f.faculty,
              requested_time: new Date(el.querySelector('#b-time').value).toISOString(),
              reason: el.querySelector('#b-reason').value.trim(),
            });
            Modal.close();
            toast(`Request sent. You are number ${res.queue_position} in line.`);
            location.hash = '#/tickets';
          } catch (ex) {
            el.querySelector('#book-err').innerHTML = `<div class="form-error">${esc(ex.message)}</div>`;
            send.disabled = false;
          }
        });
      },
    });
  }

  // WebSocket Real-time event handlers for board
  ctx.onRealtime('availability_updated', (c) => {
    const i = list.findIndex((f) => f.faculty === c.faculty);
    if (i < 0) {
      list.push(c);
    } else {
      if (list[i].status !== c.status || list[i].message !== c.message) {
        flash.add(c.faculty);
        setTimeout(() => {
          flash.delete(c.faculty);
          if (!Modal.el?.open) draw();
        }, 2000);
      }
      list[i] = c;
    }
    if (!Modal.el?.open) draw();
    ctx.markFresh();
  });

  ctx.onRealtime('appointment_created', (a) => {
    if (a.student === ctx.user.id) {
      mine = mine.filter((x) => x.id !== a.id).concat([a]);
      if (!Modal.el?.open) draw();
    }
  });

  ctx.onRealtime('appointment_updated', (a) => {
    if (a.student === ctx.user.id) {
      mine = mine.map((x) => (x.id === a.id ? a : x));
      if (!Modal.el?.open) draw();
    }
  });

  ctx.onRealtime('appointment_deleted', (info) => {
    if (info.student === ctx.user.id) {
      mine = mine.filter((x) => x.id !== info.id);
      if (!Modal.el?.open) draw();
    }
  });

  ctx.poll(async () => {
    const latest = list.reduce((m, f) => (f.updated_at > m ? f.updated_at : m), '');
    const [changes, appts] = await Promise.all([API.availability(latest ? { since: latest } : {}), API.appointments()]);
    let dirty = false;
    changes.forEach((c) => {
      const i = list.findIndex((f) => f.faculty === c.faculty);
      if (i < 0) { list.push(c); dirty = true; return; }
      if (list[i].status !== c.status || list[i].message !== c.message) { flash.add(c.faculty); dirty = true; }
      list[i] = c;
    });
    if (sigOf(appts) !== apptSig) { mine = appts; apptSig = sigOf(appts); dirty = true; }
    if (dirty && !Modal.el?.open) draw();
    if (flash.size) setTimeout(() => flash.clear(), 2000);
    ctx.markFresh();
  });
  ctx.markFresh();
};

Pages.tickets = async function (ctx) {
  const { root } = ctx;
  const head = pageHead('My tokens', 'Every visit request you made, with your live place in the queue.');
  root.innerHTML = head + `<div class="tickets"><div class="skeleton"></div><div class="skeleton"></div></div>`;

  let tab = 'active'; let appts = []; let avail = new Map(); let queues = new Map();
  async function load() {
    const [a, av] = await Promise.all([API.appointments(), API.availability()]);
    appts = a; avail = new Map(av.map((f) => [f.faculty, f]));
    const ids = [...new Set(appts.filter(isActive).map((x) => x.faculty))];
    const qs = await Promise.all(ids.map((id) => API.queue(id).catch(() => null)));
    queues = new Map(ids.map((id, i) => [id, qs[i]]));
  }
  try { await load(); } catch (e) { root.innerHTML = head + errorBox(e.message); return; }

  root.innerHTML = head + `<div class="toolbar"><div class="filters" id="tabs" role="group" aria-label="Show"></div>
    <a class="btn primary" href="#/board" style="margin-left:auto">Find faculty</a></div><div class="tickets" id="list"></div>`;
  const $ = (s) => root.querySelector(s);

  function draw() {
    const act = appts.filter(isActive).sort((a, b) => new Date(a.requested_time) - new Date(b.requested_time));
    const hist = appts.filter((a) => !isActive(a)).sort((a, b) => new Date(b.updated_at) - new Date(a.updated_at));
    $('#tabs').innerHTML = [['active', 'Active', act.length], ['history', 'History', hist.length]]
      .map(([k, l, n]) => `<button class="pill" data-tab="${k}" aria-pressed="${tab === k}">${l} <b>${n}</b></button>`).join('');
    const rows = tab === 'active' ? act : hist;
    $('#list').innerHTML = rows.length ? rows.map(ticketMarkup).join('')
      : (tab === 'active'
        ? emptyState('No active requests', 'Pick a faculty member on the board and book a visit. Your token appears here.')
        : emptyState('Nothing in history yet', 'Completed and rejected requests show up here.'));
  }

  function ticketMarkup(a) {
    const av = avail.get(a.faculty);
    const q = queues.get(a.faculty);
    const live = isActive(a);
    const ahead = a.queue_position - 1;
    const stub = live
      ? (a.status === 'SERVING'
        ? `<div class="lbl">Your turn</div><div class="num">${icon('check', 34)}</div><div class="of">go in now</div>`
        : `<div class="lbl">Your place</div><div class="num">${a.queue_position}</div><div class="of">${q ? `of ${q.queue_length}` : 'in line'}</div>`)
      : `<div class="num">${icon(a.status === 'COMPLETED' ? 'check' : 'x', 34)}</div><div class="lbl">${APPT[a.status].label}</div>`;
    return `
    <div class="ticket-wrap"><div class="ticket ${live ? '' : `done ${a.status.toLowerCase()}`}">
      <div class="ticket-main">
        <div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap">${apptChip(a.status)}
          ${av ? `<span class="st-inline small">${lamp(av.status)}${statusMeta(av.status).label} now</span>` : ''}</div>
        <h3>${esc(a.faculty_name || a.faculty_username)}</h3>
        <div class="ticket-meta">
          <span>${icon('calendar', 15)}${fmtDateTime(a.requested_time)}</span>
          ${a.faculty_cabin ? `<span>${icon('pin', 15)}${esc(a.faculty_cabin)}</span>` : ''}
          ${live ? `<span>${icon('clock', 15)}${a.status === 'SERVING' ? 'Being served now' : ahead <= 0 ? 'You are next' : `${ahead} ahead of you`}</span>` : ''}
          ${a.token ? `<span>Token <b>${esc(a.token)}</b></span>` : ''}
        </div>
        ${a.reason ? `<div class="ticket-reason">${esc(a.reason)}</div>` : ''}
        ${live ? `<div class="ticket-actions">
          ${a.status === 'PENDING' ? `<button class="btn sm" data-act="edit" data-id="${a.id}">${icon('pencil', 14)}Edit</button>` : ''}
          ${a.status === 'APPROVED' && !a.checked_in_at ? `<button class="btn sm primary" data-act="checkin" data-id="${a.id}">I have arrived</button>` : ''}
          ${a.status === 'APPROVED' && a.checked_in_at ? '<span class="chip ap-approved">Checked in</span>' : ''}
          ${a.status !== 'SERVING' ? `<button class="btn sm no" data-act="cancel" data-id="${a.id}">Cancel request</button>` : ''}</div>` : ''}
      </div>
      <div class="ticket-stub">${stub}</div>
    </div></div>`;
  }
  draw();

  root.addEventListener('click', async (e) => {
    const tabBtn = e.target.closest('[data-tab]');
    if (tabBtn) { tab = tabBtn.dataset.tab; draw(); return; }
    const btn = e.target.closest('[data-act]');
    if (!btn) return;
    const a = appts.find((x) => x.id === Number(btn.dataset.id));
    if (btn.dataset.act === 'cancel') {
      if (!(await Modal.confirm({ title: 'Cancel this request?', text: `You will leave ${a.faculty_name}’s queue and lose your place.`, action: 'Cancel request', danger: true }))) return;
      try { await API.cancelAppointment(a.id); toast('Request cancelled.'); await load(); draw(); }
      catch (ex) { toast(ex.message, 'err'); }
    }
    if (btn.dataset.act === 'checkin') {
      btn.disabled = true;
      try { await API.checkIn(a.id); toast('You are checked in. Wait to be called.'); await load(); draw(); }
      catch (ex) { toast(ex.message, 'err'); btn.disabled = false; }
    }
    if (btn.dataset.act === 'edit') {
      Modal.open(`<h2>Edit request</h2><p class="muted small">You can change this while it is still pending.</p>
        <form id="edit-form" style="margin-top:16px"><div id="edit-err"></div>
          <div class="field"><label for="e-time">Preferred time</label>
            <input class="input" type="datetime-local" id="e-time" min="${minBookingTime()}" value="${toLocalInput(new Date(a.requested_time))}" required></div>
          <div class="field"><label for="e-reason">Reason</label>
            <textarea class="input" id="e-reason" minlength="5" maxlength="500" required>${esc(a.reason || '')}</textarea></div>
          <div class="modal-actions"><button type="button" class="btn" data-close>Close</button>
            <button class="btn primary" type="submit">Save changes</button></div></form>`, {
        onMount(el) {
          el.querySelector('#edit-form').addEventListener('submit', async (ev) => {
            ev.preventDefault();
            try {
              await API.updateAppointment(a.id, {
                requested_time: new Date(el.querySelector('#e-time').value).toISOString(),
                reason: el.querySelector('#e-reason').value.trim(),
              });
              Modal.close(); toast('Changes saved.'); await load(); draw();
            } catch (ex) { el.querySelector('#edit-err').innerHTML = `<div class="form-error">${esc(ex.message)}</div>`; }
          });
        },
      });
    }
  });

  // WebSocket Real-time event handlers for tickets
  ctx.onRealtime('appointment_updated', (a) => {
    const idx = appts.findIndex((x) => x.id === a.id);
    if (idx >= 0) {
      const prev = appts[idx];
      appts[idx] = a;
      if (prev.status !== a.status) {
        if (a.status === 'APPROVED') toast(`Your visit request with ${a.faculty_name} was approved!`);
        else if (a.status === 'REJECTED') toast(`Your visit request with ${a.faculty_name} was rejected.`, 'err');
        else if (a.status === 'COMPLETED') toast(`Your visit with ${a.faculty_name} was marked complete.`);
        else if (a.status === 'NO_SHOW') toast(`You were marked as a no-show for ${a.faculty_name}.`, 'err');
      }
      draw();
      ctx.markFresh();
    }
  });

  ctx.onRealtime('turn_called', (info) => {
    toast(`It is your turn! Please go to ${info.faculty_name || 'the faculty member'}${info.cabin ? ` (${info.cabin})` : ''}.`);
  });
  ctx.onRealtime('turn_approaching', (info) => {
    toast(`Almost your turn: you are number ${info.queue_position} in line.`);
  });

  ctx.onRealtime('appointment_deleted', (info) => {
    appts = appts.filter((x) => x.id !== info.id);
    draw();
    ctx.markFresh();
  });

  ctx.onRealtime('my_queue_position_updated', (info) => {
    const a = appts.find((x) => x.id === info.appointment_id || (x.faculty === info.faculty_id && isActive(x)));
    if (a) {
      a.queue_position = info.queue_position;
      if (info.queue_position === 1) toast(`You are next in line for ${a.faculty_name}!`);
    }
    if (queues.has(info.faculty_id)) {
      queues.set(info.faculty_id, { ...(queues.get(info.faculty_id) || {}), queue_length: info.queue_length });
    }
    draw();
    ctx.markFresh();
  });

  ctx.onRealtime('queue_updated', (info) => {
    if (queues.has(info.faculty_id)) {
      queues.set(info.faculty_id, { ...(queues.get(info.faculty_id) || {}), queue_length: info.queue_length });
      draw();
      ctx.markFresh();
    }
  });

  ctx.onRealtime('availability_updated', (c) => {
    avail.set(c.faculty, c);
    draw();
    ctx.markFresh();
  });

  ctx.poll(async () => {
    if (Modal.el?.open) return;
    await load(); draw(); ctx.markFresh();
  });
  ctx.markFresh();
};
