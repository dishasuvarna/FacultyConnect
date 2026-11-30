import React, { useEffect, useState } from 'react';
import { API } from '../api/endpoints';
import { Realtime } from '../api/realtime';

const today = () => {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
};

export function SubstitutionManager({ user }) {
  const [date, setDate] = useState(today());
  const [effectiveEntries, setEffectiveEntries] = useState([]);
  const [faculty, setFaculty] = useState([]);
  const [entryId, setEntryId] = useState('');
  const [substituteId, setSubstituteId] = useState('');
  const [reason, setReason] = useState('');
  const [suggestions, setSuggestions] = useState([]);
  const [items, setItems] = useState([]);
  const [swaps, setSwaps] = useState([]);
  const [peerSchedule, setPeerSchedule] = useState([]);
  const [swapPeerId, setSwapPeerId] = useState('');
  const [swapEntryId, setSwapEntryId] = useState('');
  const [peerEntryId, setPeerEntryId] = useState('');
  const [swapReason, setSwapReason] = useState('');
  const [swapSuggestions, setSwapSuggestions] = useState([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const load = async () => {
    try {
      const [subs, people, effectiveSchedule, periodSwaps] = await Promise.all([
        API.substitutions(),
        API.faculty({ department: user?.department }),
        API.timetable(user.id, { date }),
        API.periodSwaps(),
      ]);
      setEffectiveEntries(effectiveSchedule || []);
      setItems(subs || []);
      setSwaps(periodSwaps || []);
      const list = Array.isArray(people) ? people : (people.results || people.faculty || []);
      setFaculty(list.filter(x => Number(x.faculty || x.id) !== Number(user.id)));
    } catch (e) {
      setError(e.message);
    }
  };

  useEffect(() => {
    load();
    const poll = window.setInterval(load, 15000);
    const onFocus = () => { if (document.visibilityState === 'visible') load(); };
    document.addEventListener('visibilitychange', onFocus);
    return () => {
      window.clearInterval(poll);
      document.removeEventListener('visibilitychange', onFocus);
    };
  }, [date, user?.id]);
  useEffect(() => {
    const off = Realtime.on('timetable_updated', (info) => {
      const ids = info?.faculty_ids || [];
      if (info?.date === date && ids.map(Number).includes(Number(user.id))) load();
    });
    return off;
  }, [date, user?.id]);
  useEffect(() => {
    let live = true;
    if (!swapPeerId) { setPeerSchedule([]); setPeerEntryId(''); return () => { live = false; }; }
    API.timetable(Number(swapPeerId), { date }).then((rows) => {
      if (!live) return;
      const clean = (rows || []).filter(x => !x.is_substitution && !x.is_period_swap);
      setPeerSchedule(clean);
      setPeerEntryId(current => clean.some(x => String(x.id) === String(current)) ? current : (clean[0]?.id ? String(clean[0].id) : ''));
    }).catch(() => { if (live) setPeerSchedule([]); });
    return () => { live = false; };
  }, [swapPeerId, date]);

  const getSwapSuggestions = async () => {
    if (!swapEntryId) { setError('Choose your period first.'); return; }
    setError('');
    try {
      const result = await API.suggestPeriodSwaps({ date, requester_entry: Number(swapEntryId) });
      setSwapSuggestions(result.suggestions || []);
      if (!result.suggestions?.length) setError('No conflict-free period exchange was found. Try another date or period.');
    } catch (e) { setError(e.message); }
  };

  const createSwap = async (e) => {
    e.preventDefault();
    if (!swapEntryId || !swapPeerId || !peerEntryId) { setError('Choose one of your periods and one peer period.'); return; }
    setBusy(true); setError('');
    try {
      await API.createPeriodSwap({ date, peer: Number(swapPeerId), requester_entry: Number(swapEntryId), peer_entry: Number(peerEntryId), reason: swapReason.trim() });
      setSwapReason(''); await load();
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  };

  const actSwap = async (id, action) => {
    try { await API.updatePeriodSwap(id, { action }); await load(); }
    catch (e) { setError(e.message); }
  };

  const getSuggestions = async () => {
    setError('');
    try {
      const result = await API.suggestSubstitutes({ date, ...(entryId ? { entry_id: entryId } : {}) });
      setSuggestions(result.suggestions || []);
      if (result.suggestions?.length) setSubstituteId(String(result.suggestions[0].id));
      if (!result.suggestions?.length) setError('No conflict-free substitute was found for this date.');
    } catch (e) { setError(e.message); }
  };

  const submit = async (e) => {
    e.preventDefault();
    if (!substituteId) { setError('Choose a substitute faculty member.'); return; }
    setBusy(true); setError('');
    try {
      await API.createSubstitution({
        date, substitute_faculty: Number(substituteId),
        timetable_entry: entryId ? Number(entryId) : null, reason: reason.trim(),
      });
      setReason(''); setSuggestions([]); await load();
    } catch (e) { setError(e.message); }
    finally { setBusy(false); }
  };

  const act = async (id, action) => {
    try { await API.updateSubstitution(id, { action }); await load(); }
    catch (e) { setError(e.message); }
  };

  return <section className="panel" style={{ marginTop: 18 }}>
    <h2>Smart faculty substitution planner</h2>
    <p className="lead">Plan a date-specific replacement. Suggestions consider subject expertise, department, open request workload and timetable conflicts. A substitute must accept before the change becomes active.</p>
    {error && <div className="form-error" role="alert">{error}</div>}
    <form onSubmit={submit}>
      <div className="row2">
        <div className="field">
          <label>Absence date</label>
          <input className="input" type="date" min={today()} value={date} onChange={e=>{setDate(e.target.value);setSuggestions([]);setEntryId('');setSubstituteId('');setSwapEntryId('');setSwapPeerId('');setPeerEntryId('');setSwapSuggestions([]);}} required />
        </div>
        <div className="field">
          <label>Schedule block</label>
          <select className="input" value={entryId} onChange={e=>{setEntryId(e.target.value);setSuggestions([]);}}>
            <option value="">Entire day</option>
            {effectiveEntries.filter(x=>!x.is_substitution && !x.is_period_swap).map(x=><option key={x.id} value={x.id}>{x.title || x.entry_type_display} · {x.start_time}–{x.end_time}</option>)}
          </select>
        </div>
      </div>
      <div style={{display:'flex',gap:8,flexWrap:'wrap',alignItems:'end'}}>
        <button type="button" className="btn" onClick={getSuggestions}>Find best-fit substitutes</button>
        <div className="field" style={{flex:1,minWidth:220}}>
          <label>Substitute faculty</label>
          <select className="input" value={substituteId} onChange={e=>setSubstituteId(e.target.value)} required>
            <option value="">Choose faculty</option>
            {faculty.map(f=><option key={f.id || f.faculty} value={f.id || f.faculty}>{f.faculty_name || f.full_name || f.name || f.username}</option>)}
            {suggestions.filter(s=>!faculty.some(f=>Number(f.id||f.faculty)===Number(s.id))).map(s=><option key={s.id} value={s.id}>{s.name} (recommended)</option>)}
          </select>
        </div>
      </div>
      {suggestions.length>0&&<div style={{margin:'8px 0',padding:10,border:'1px solid var(--line)',borderRadius:8}}>
        <b>Recommended matches</b>
        {suggestions.map((s,i)=><div key={s.id} style={{display:'flex',justifyContent:'space-between',gap:8,padding:'5px 0'}}>
          <span>{i+1}. {s.name} · Fit {s.recommendation_score}/100 · {s.expertise_match} expertise matches · {s.open_requests} open requests<div style={{fontSize:11,color:'var(--muted)'}}>{(s.reasons || []).join(' · ')}</div></span>
          <button type="button" className="btn sm" onClick={()=>setSubstituteId(String(s.id))}>Select</button>
        </div>)}
      </div>}
      <div className="field">
        <label>Reason / handover notes (optional)</label>
        <textarea className="input" rows="2" value={reason} onChange={e=>setReason(e.target.value)} placeholder="e.g. On leave; please cover Data Structures lecture." />
      </div>
      <button className="btn primary" disabled={busy || !substituteId}>{busy?'Sending request…':'Send substitution request'}</button>
    </form>

    <h3 style={{marginTop:22}}>Your effective timetable · {date}</h3>
    {effectiveEntries.length===0?<p className="lead">No scheduled blocks for this date. Check that the faculty timetable workbook has been imported and that this date has no accepted cover or exchange.</p>:<div className="tt-effective-grid">{[...effectiveEntries].sort((a,b)=>a.start_time.localeCompare(b.start_time)).map((x,i)=><div className={`tt-effective-card ${x.is_substitution?'substitution':x.is_period_swap?'exchange':''}`} key={`${x.id}-${x.substitution_id || x.period_swap_id || 'own'}-${i}`}>
      <div className="tt-effective-time">{x.start_time} – {x.end_time}</div>
      <b>{x.title || x.entry_type_display}</b>
      <div className="tt-effective-meta">{x.entry_type_display || x.entry_type || 'Scheduled block'}{x.section?` · Section ${x.section}`:''}</div>
      {x.is_substitution&&<div className="tt-effective-tag">Covering for {x.substituted_for_name}</div>}
      {x.is_period_swap&&<div className="tt-effective-tag">Exchanged with {x.swapped_with_name}</div>}
      {x.room&&<div className="tt-effective-meta">Room {x.room}</div>}
    </div>)}</div>}
    <h3 style={{marginTop:24}}>Smart period exchange</h3>
    <p className="lead">Propose a two-way period swap with a colleague. The system checks timetable conflicts and only changes the date-specific effective timetable after your colleague accepts.</p>
    <form onSubmit={createSwap} style={{padding:12,border:'1px solid var(--line)',borderRadius:8}}>
      <div className="row2">
        <div className="field"><label>Your period</label><select className="input" value={swapEntryId} onChange={e=>{setSwapEntryId(e.target.value);setSwapPeerId('');setPeerEntryId('');setSwapSuggestions([]);}} required><option value="">Choose your period</option>{effectiveEntries.filter(x=>!x.is_substitution && !x.is_period_swap).map(x=><option key={x.id} value={x.id}>{x.title || x.entry_type_display} · {x.start_time}–{x.end_time}</option>)}</select></div>
        <div className="field"><label>Colleague</label><select className="input" value={swapPeerId} onChange={e=>{setSwapPeerId(e.target.value);setPeerEntryId('');}} required><option value="">Choose colleague</option>{faculty.map(f=><option key={f.id || f.faculty} value={f.id || f.faculty}>{f.faculty_name || f.full_name || f.name || f.username}</option>)}</select></div>
      </div>
      <div className="field"><label>Colleague's period</label><select className="input" value={peerEntryId} onChange={e=>setPeerEntryId(e.target.value)} required><option value="">Choose colleague's period</option>{peerSchedule.map(x=><option key={x.id} value={x.id}>{x.title || x.entry_type_display} · {x.start_time}–{x.end_time}</option>)}</select></div>
      <button type="button" className="btn" style={{marginBottom:10}} onClick={getSwapSuggestions} disabled={!swapEntryId}>Find feasible exchange suggestions</button>
      {swapSuggestions.length>0&&<div style={{padding:10,border:'1px solid var(--line)',borderRadius:8,marginBottom:10}}>
        <b>Recommended feasible exchanges</b>
        {swapSuggestions.map((s,i)=><div key={`${s.peer_id}-${s.peer_entry_id}`} style={{padding:'8px 0',borderTop:'1px solid var(--line)'}}>
          <div style={{display:'flex',justifyContent:'space-between',gap:8,alignItems:'center'}}><b>{i+1}. {s.peer_name}</b><span className="pill">Fit {s.recommendation_score}/100</span></div>
          <div style={{fontSize:12,marginTop:3}}>{s.peer_title} · {s.peer_start_time}–{s.peer_end_time}</div>
          <div style={{fontSize:11,color:'var(--muted)',marginTop:3}}>{s.reasons.join(' · ')}</div>
          <button type="button" className="btn sm" style={{marginTop:6}} onClick={()=>{setSwapPeerId(String(s.peer_id));setPeerEntryId(String(s.peer_entry_id));}}>Use this exchange</button>
        </div>)}
      </div>}
      <div className="field"><label>Reason / handover note</label><textarea className="input" rows="2" value={swapReason} onChange={e=>setSwapReason(e.target.value)} placeholder="Explain why the exchange would help both schedules." /></div>
      <button className="btn primary" disabled={busy || !swapEntryId || !swapPeerId || !peerEntryId}>{busy?'Sending…':'Propose period exchange'}</button>
    </form>
    <h3 style={{marginTop:20}}>Period exchange requests</h3>
    {swaps.length===0?<p className="lead">No period exchanges yet.</p>:swaps.map(x=><article key={x.id} style={{padding:12,border:'1px solid var(--line)',borderRadius:8,marginTop:8}}>
      <b>{x.date} · {x.requester_name} ↔ {x.peer_name}</b><div style={{fontSize:13,marginTop:4}}>{x.requester_title} ({x.requester_time}) ↔ {x.peer_title} ({x.peer_time})</div>
      <div style={{fontSize:12,color:'var(--muted)',marginTop:3}}>Status: {x.status}{x.reason?` · ${x.reason}`:''}</div>
      {x.status==='PENDING'&&Number(x.peer)===Number(user.id)&&<div style={{display:'flex',gap:8,marginTop:8}}><button className="btn sm primary" onClick={()=>actSwap(x.id,'accept')}>Accept exchange</button><button className="btn sm" onClick={()=>actSwap(x.id,'decline')}>Decline</button></div>}
      {x.status==='PENDING'&&Number(x.requester)===Number(user.id)&&<button className="btn sm" style={{marginTop:8}} onClick={()=>actSwap(x.id,'cancel')}>Cancel proposal</button>}
    </article>)}

    <h3 style={{marginTop:22}}>Substitution requests</h3>
    {items.length===0?<p className="lead">No substitution requests yet.</p>:items.map(x=><article key={x.id} style={{padding:12,border:'1px solid var(--line)',borderRadius:8,marginTop:8}}>
      <div style={{display:'flex',justifyContent:'space-between',gap:8,flexWrap:'wrap'}}>
        <b>{x.date} · {x.class_title}</b><b>{x.status}</b>
      </div>
      <p>{x.original_faculty_name} → {x.substitute_faculty_name}</p>
      {x.reason&&<p>{x.reason}</p>}
      {x.status==='PENDING'&&Number(x.substitute_faculty)===Number(user.id)&&<div style={{display:'flex',gap:8}}>
        <button className="btn sm primary" onClick={()=>act(x.id,'accept')}>Accept</button>
        <button className="btn sm" onClick={()=>act(x.id,'decline')}>Decline</button>
      </div>}
      {(x.status==='PENDING'||(x.status==='ACCEPTED'&&String(x.date)>=today()))&&Number(x.original_faculty)===Number(user.id)&&<button className="btn sm" onClick={()=>act(x.id,'cancel')}>{x.status==='ACCEPTED'?'Withdraw accepted cover':'Cancel request'}</button>}
    </article>)}
  </section>;
}
