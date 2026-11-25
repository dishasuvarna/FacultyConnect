import React, { useEffect, useState } from 'react';
import { API } from '../api/endpoints';
import { Realtime } from '../api/realtime';

const newKey = () => (window.crypto?.randomUUID?.() || `${Date.now()}-${Math.random()}`);

export function IntelligentRequests({ user, faculty = [] }) {
  const isFaculty = user?.role === 'FACULTY' || user?.role === 'ADMIN' || user?.is_staff;
  const [items,setItems]=useState([]);
  const [message,setMessage]=useState('');
  const [facultyId,setFacultyId]=useState('');
  const [deadline,setDeadline]=useState('');
  const [busy,setBusy]=useState(false);
  const [notice,setNotice]=useState(null);
  const [error,setError]=useState('');
  const [lang,setLang]=useState('en-IN');
  const [listening,setListening]=useState(false);
  const [pendingKey,setPendingKey]=useState(null);

  const load=async()=>{ try { setItems(await API.intelligentRequests()); } catch(e){setError(e.message);} };
  useEffect(()=>{
    load();
    const offCreated=Realtime.on('intelligent_request_created',load);
    const offUpdated=Realtime.on('intelligent_request_updated',load);
    return ()=>{offCreated();offUpdated();};
  },[]);
  const dictate=()=>{
    const SR=window.SpeechRecognition || window.webkitSpeechRecognition;
    if(!SR){setError('Speech recognition is not supported in this browser. You can type your request or use the microphone in a supported browser.');return;}
    const rec=new SR(); rec.lang=lang; rec.interimResults=false; rec.continuous=false;
    rec.onstart=()=>setListening(true); rec.onend=()=>setListening(false);
    rec.onerror=()=>{setListening(false);setError('Microphone transcription failed. Please type your request.');};
    rec.onresult=(e)=>setMessage(v=>`${v}${v?' ':''}${e.results[0][0].transcript}`);
    rec.start();
  };
  const submit=async(e)=>{
    e.preventDefault(); if(!message.trim())return;
    setBusy(true);setError('');setNotice(null);
    const key=pendingKey || newKey();
    setPendingKey(key);
    try{
      const res=await API.createIntelligentRequest({message:message.trim(),faculty:facultyId||null,deadline:deadline||null,source:'typed_or_browser_voice'},key);
      setNotice(res);setMessage('');setDeadline('');setPendingKey(null);await load();
    }catch(err){setError(err.message);}
    finally{setBusy(false);}
  };
  const act=async(id,action)=>{
    const reason=['decline','escalate'].includes(action)?window.prompt('Enter the reason (required):'): '';
    if(['decline','escalate'].includes(action)&&!reason?.trim())return;
    try{await API.updateIntelligentRequest(id,{action,reason});await load();}
    catch(e){setError(e.message);}
  };
  const priorityColor={CRITICAL:'#b42318',HIGH:'#c65d12',MEDIUM:'#946200',LOW:'#247447'};
  return <section className="panel" style={{marginTop:22}}>
    <h2>{isFaculty?'AI-assisted request inbox':'Describe an academic or campus issue'}</h2>
    <p className="lead">{isFaculty?'Review original messages, transparent priority recommendations and related reports. Faculty retain final authority.':'Typed and Kannada/English voice requests are supported. You can review and edit the transcript before submitting.'}</p>
    {error&&<div className="form-error" role="alert">{error}</div>}
    {!isFaculty&&<div role="alert" style={{padding:12,margin:'12px 0',border:'1px solid #b42318',borderRadius:8}}>
      <b>Immediate danger or medical emergency?</b> Call India emergency services at <a href="tel:112">112</a> now. Do not wait for AI analysis, a faculty response or this form. Contact campus emergency responders as well.
    </div>}
    {!isFaculty&&<form onSubmit={submit}>
      {faculty.length>0&&<div className="field"><label>Faculty member (optional)</label><select className="input" value={facultyId} onChange={e=>setFacultyId(e.target.value)}><option value="">Unassigned / route later</option>{faculty.map(f=><option key={f.faculty||f.id} value={f.faculty||f.id}>{f.faculty_name}</option>)}</select></div>}
      <div className="field"><label htmlFor="intelligent-message">What happened? Include any deadline and what happens if it is delayed.</label>
        <textarea id="intelligent-message" className="input" rows="4" value={message} onChange={e=>setMessage(e.target.value)} required placeholder="Describe your issue in your own words..." />
      </div>
      <div style={{display:'flex',gap:8,flexWrap:'wrap',alignItems:'center',marginBottom:12}}>
        <select className="input" style={{width:'auto'}} value={lang} onChange={e=>setLang(e.target.value)}><option value="en-IN">English</option><option value="kn-IN">ಕನ್ನಡ (Kannada)</option></select>
        <button type="button" className="btn" onClick={dictate} disabled={listening}>{listening?'Listening…':'🎙 Use microphone'}</button>
        <small>Browser speech recognition; check and edit the transcript before sending.</small>
      </div>
      <div className="field"><label>Deadline (optional)</label><input className="input" type="datetime-local" value={deadline} onChange={e=>setDeadline(e.target.value)} /></div>
      <button className="btn primary" type="submit" disabled={busy||!message.trim()}>{busy?'Submitting…':'Submit request'}</button>
    </form>}
    {notice&&<div className="panel" style={{marginTop:12,border:'1px solid #d9a441'}}>
      {notice.emergency?<><h3 style={{color:'#b42318'}}>Potential emergency — act now</h3><p><b>Call India emergency services: 112</b></p><p>Do not wait for faculty or this application. Move to safety and contact emergency services immediately.</p>{notice.campus_contacts?.map(c=><p key={c.phone}>{c.name} — {c.phone} {c.role}</p>)}</>:<b>Request submitted successfully.</b>}
      <p>{notice.request?.reasoning}</p>
    </div>}
    {!isFaculty&&items.some(r=>r.kind==='SAFETY')&&<div role="alert" style={{padding:12,marginTop:12,border:'2px solid #b42318',borderRadius:8}}>
      <b>Potential safety / medical emergency detected.</b> Call India emergency services at <a href="tel:112">112</a> immediately. Do not wait for a faculty response.
    </div>}
    <div style={{marginTop:18}}>
      <h3>{isFaculty?'Requests assigned to you':'Your submitted requests'}</h3>
      {items.length===0?<p className="lead">No requests yet.</p>:items.map(r=><article key={r.id} className="panel" style={{margin:'10px 0',background:'var(--surface, #fff)'}}>
        <div style={{display:'flex',justifyContent:'space-between',gap:8,flexWrap:'wrap'}}><b>{r.kind.replaceAll('_',' ')}</b><b style={{color:priorityColor[r.priority]}}>{r.priority} · {r.score}/100</b></div>
        {isFaculty&&<p><b>Student:</b> {r.student_name}</p>}
        <p style={{whiteSpace:'pre-wrap'}}>{r.original_message}</p>
        {r.ai_summary&&<p><b>AI summary:</b> {r.ai_summary}</p>}
        {r.reasoning&&<p><b>Reasoning:</b> {r.reasoning}</p>}
        {isFaculty&&r.recommended_priority!==r.priority&&<p><b>AI recommendation:</b> {r.recommended_priority} (faculty override currently applied)</p>}
        <small>Deadline: {r.deadline?new Date(r.deadline).toLocaleString():'Not specified'} · Related reports: {r.affected_students} · Status: {r.status}</small>
        {r.similar_requests?.length>0&&<details><summary>Related reports ({r.affected_students} students)</summary>{r.similar_requests.map(x=><p key={x.id}>#{x.id} · {x.priority} · {x.message}</p>)}</details>}
        {r.response_reason&&<p><b>Faculty response:</b> {r.response_reason}</p>}
        {r.faculty_override_reason&&<p><b>Priority override:</b> {r.priority} — {r.faculty_override_reason}</p>}
        {isFaculty&&['NEW','REVIEWING','INFO'].includes(r.status)&&<div style={{display:'flex',gap:6,flexWrap:'wrap',marginTop:10}}>
          <button className="btn sm primary" onClick={()=>act(r.id,'accept')}>Accept</button>
          <button className="btn sm" onClick={()=>act(r.id,'more_info')}>Request information</button>
          <button className="btn sm" onClick={()=>act(r.id,'decline')}>Decline with reason</button>
          <button className="btn sm" onClick={()=>act(r.id,'escalate')}>Escalate</button>
          <button className="btn sm" onClick={()=>act(r.id,'resolve')}>Resolve</button>
          <button className="btn sm" onClick={async()=>{const p=window.prompt('New priority: CRITICAL, HIGH, MEDIUM or LOW');if(!['CRITICAL','HIGH','MEDIUM','LOW'].includes((p||'').toUpperCase()))return;const reason=window.prompt('Reason for overriding the AI recommendation:');if(!reason?.trim())return;try{await API.updateIntelligentRequest(r.id,{action:'review',priority:p.toUpperCase(),reason});await load();}catch(e){setError(e.message);}}}>Override priority</button>
        </div>}
      </article>)}
    </div>
  </section>;
}
