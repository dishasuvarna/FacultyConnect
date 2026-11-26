import React, { useEffect, useState } from 'react';
import { API } from '../../api/endpoints';
import { PageHeader } from '../../components/Layout';
import { useToast } from '../../components/Toast';

const TASKS = [
  { id: 'lesson_plan', label: 'Lesson plan', description: 'Plan a structured class with outcomes, teaching stages and assessment.' },
  { id: 'assignment', label: 'Assignment', description: 'Draft questions, instructions and a marking rubric.' },
  { id: 'question_paper', label: 'Question paper', description: 'Create a balanced paper draft with sections and marks.' },
  { id: 'quiz', label: 'Quiz', description: 'Prepare topic questions and an answer-key review area.' },
  { id: 'summarize', label: 'Summarise notes', description: 'Extract key points from pasted notes or an uploaded document.' },
];

export function AcademicAssistant() {
  const [task, setTask] = useState('lesson_plan');
  const [subject, setSubject] = useState('');
  const [topic, setTopic] = useState('');
  const [level, setLevel] = useState('Undergraduate');
  const [outcomes, setOutcomes] = useState('');
  const [count, setCount] = useState('5');
  const [marks, setMarks] = useState('50');
  const [sourceText, setSourceText] = useState('');
  const [file, setFile] = useState(null);
  const [result, setResult] = useState(null);
  const [history, setHistory] = useState([]);
  const [busy, setBusy] = useState(false);
  const toast = useToast();

  const loadHistory = async () => {
    try { setHistory(await API.academicAssistant()); } catch (e) { toast(e.message, 'err'); }
  };
  useEffect(() => { loadHistory(); }, []);

  const generate = async (e) => {
    e.preventDefault();
    if (!subject.trim() || !topic.trim()) { toast('Enter both subject and topic.', 'err'); return; }
    if (task === 'summarize' && !sourceText.trim() && !file) { toast('Paste notes or upload a document to summarise.', 'err'); return; }
    const data = new FormData();
    data.append('task', task); data.append('subject', subject); data.append('topic', topic);
    data.append('level', level); data.append('outcomes', outcomes); data.append('count', count);
    data.append('marks', marks); data.append('source_text', sourceText);
    if (file) data.append('file', file);
    setBusy(true);
    try {
      const response = await API.generateAcademicArtifact(data);
      setResult(response);
      await loadHistory();
      toast(response.provider === 'OPENAI' ? 'Draft generated using AI.' : (response.notice || 'Draft generated using the built-in fallback.'));
    } catch (err) { toast(err.message, 'err'); }
    finally { setBusy(false); }
  };

  const copyResult = async () => {
    if (!result?.output) return;
    try { await navigator.clipboard.writeText(result.output); toast('Draft copied.'); }
    catch { toast('Could not access clipboard. Select and copy the draft manually.', 'err'); }
  };

  return <>
    <PageHeader title="AI Academic Work Assistant" subtitle="Create teaching materials, assessments and revision summaries. Review every draft before sharing it with students." isLive={false} />
    <section className="panel" style={{ marginBottom: 20 }}>
      <h2>What would you like to prepare?</h2>
      <p className="lead">Choose a task and provide the course context. Outputs are saved to your recent drafts.</p>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(180px,1fr))', gap: 10, marginBottom: 20 }}>
        {TASKS.map(item => <button type="button" key={item.id} className={`btn ${task === item.id ? 'primary' : ''}`} style={{ minHeight: 76, display: 'block', textAlign: 'left', whiteSpace: 'normal' }} onClick={() => { setTask(item.id); setResult(null); }}>
          <b style={{ display: 'block', marginBottom: 4 }}>{item.label}</b><small style={{ opacity: .85 }}>{item.description}</small>
        </button>)}
      </div>
      <form onSubmit={generate}>
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit,minmax(220px,1fr))', gap: 14 }}>
          <div className="field"><label htmlFor="aa-subject">Subject</label><input id="aa-subject" className="input" value={subject} onChange={e => setSubject(e.target.value)} placeholder="e.g. Database Management Systems" required /></div>
          <div className="field"><label htmlFor="aa-topic">Topic / unit</label><input id="aa-topic" className="input" value={topic} onChange={e => setTopic(e.target.value)} placeholder="e.g. Normalisation" required /></div>
          <div className="field"><label htmlFor="aa-level">Student level</label><select id="aa-level" className="input" value={level} onChange={e => setLevel(e.target.value)}><option>Undergraduate</option><option>Beginner</option><option>Intermediate</option><option>Advanced</option></select></div>
          {task !== 'summarize' && <>
            <div className="field"><label htmlFor="aa-count">Number of questions / prompts</label><input id="aa-count" type="number" min="1" max="30" className="input" value={count} onChange={e => setCount(e.target.value)} /></div>
            <div className="field"><label htmlFor="aa-marks">Total marks</label><input id="aa-marks" type="number" min="5" max="200" className="input" value={marks} onChange={e => setMarks(e.target.value)} /></div>
          </>}
        </div>
        <div className="field"><label htmlFor="aa-outcomes">Learning outcomes / special instructions</label><textarea id="aa-outcomes" className="input" rows="3" value={outcomes} onChange={e => setOutcomes(e.target.value)} placeholder="Optional: what should students learn or demonstrate?" /></div>
        {task === 'summarize' && <>
          <div className="field"><label htmlFor="aa-source">Paste academic notes</label><textarea id="aa-source" className="input" rows="7" value={sourceText} onChange={e => setSourceText(e.target.value)} placeholder="Paste text from your notes here..." /></div>
          <div className="field"><label htmlFor="aa-file">Or upload notes (PDF, DOCX, TXT, MD; max 10 MB)</label><input id="aa-file" type="file" accept=".pdf,.docx,.txt,.md" onChange={e => setFile(e.target.files?.[0] || null)} />{file && <small>{file.name}</small>}</div>
        </>}
        <button className="btn primary" type="submit" disabled={busy}>{busy ? 'Preparing draft…' : 'Generate academic material'}</button>
      </form>
    </section>

    {result && <section className="panel" style={{ marginBottom: 20 }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
        <div><h2>Generated draft</h2><p className="lead">{result.subject} · {result.topic} · {result.provider === 'OPENAI' ? 'AI-generated' : 'Rules-based fallback'}</p></div>
        <button type="button" className="btn" onClick={copyResult}>Copy draft</button>
      </div>
      <label htmlFor="aa-output" className="field" style={{ display: 'block' }}>Edit the generated draft<textarea id="aa-output" className="input" rows={22} value={result.output} onChange={(e) => setResult({ ...result, output: e.target.value })} style={{ minHeight: 420, lineHeight: 1.6, fontFamily: 'ui-monospace, SFMono-Regular, Menlo, monospace' }} /></label>
      <p className="lead" style={{ marginTop: 12 }}>Faculty review required: verify technical accuracy, syllabus coverage, marks, answer keys and institutional requirements before distributing.</p>
    </section>}

    <section className="panel">
      <h2>Recent drafts</h2><p className="lead">Your latest 20 generated materials.</p>
      {history.length ? <div style={{ display: 'grid', gap: 8 }}>{history.map(item => <button key={item.id} type="button" className="btn" style={{ justifyContent: 'space-between', textAlign: 'left' }} onClick={() => { setResult(item); setTask(item.task); }}><span><b>{item.topic || item.task}</b><small style={{ display: 'block' }}>{item.subject} · {item.task.replace('_',' ')} · {item.provider}</small></span><small>{new Date(item.created_at).toLocaleString()}</small></button>)}</div> : <p className="lead">No drafts yet. Generate your first academic material above.</p>}
    </section>
  </>;
}
