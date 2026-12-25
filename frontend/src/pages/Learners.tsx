import { useEffect, useState, type FormEvent } from 'react';
import { apiCall, newIdempotencyKey, type Session } from '../lib/api';
import { useAuth } from '../lib/auth';
import { useApi } from '../lib/useApi';
import { ErrorBanner } from '../components/ErrorBanner';

interface Item { code: string; skill_code: string; prompt: string; choices: string[]; difficulty: number; hint: string }
interface Persona { label: string; subject: string; role: string }
interface AttemptOut { correct: boolean; feedback: string; skill_code: string; mastery: { p_mastery: number; interval_low: number; interval_high: number; uncertainty: number; evidence_count: number } }

export function Learners() {
  const { session } = useAuth();
  const items = useApi<Item[]>('/v1/curriculum/items');
  const [learners, setLearners] = useState<Persona[]>([]);
  const [learnerId, setLearnerId] = useState('');
  const [itemCode, setItemCode] = useState('');
  const [answer, setAnswer] = useState('A');
  const [result, setResult] = useState<AttemptOut | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [newPseudo, setNewPseudo] = useState('learner-new-01');
  const [created, setCreated] = useState<string | null>(null);
  const [exported, setExported] = useState<string | null>(null);

  useEffect(() => {
    if (!session) return;
    apiCall<Persona[]>('/v1/demo/personas').then((all) => {
      const ls = all.filter((p) => p.role === 'learner');
      setLearners(ls);
      setLearnerId(session.role === 'learner' ? session.subject : ls[0]?.subject ?? '');
    }).catch(setError);
  }, [session]);

  useEffect(() => {
    if (items.data?.length && !itemCode) setItemCode(items.data[0].code);
  }, [items.data, itemCode]);

  const selected = items.data?.find((i) => i.code === itemCode);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!session) return;
    setError(null);
    try {
      const out = await apiCall<AttemptOut>('/v1/attempts', {
        method: 'POST', token: session.token, headers: { 'Idempotency-Key': newIdempotencyKey() },
        body: { learner_id: learnerId, item_code: itemCode, selected_answer: answer },
      });
      setResult(out);
    } catch (err) {
      setError(err);
    }
  }

  async function createLearner(e: FormEvent) {
    e.preventDefault();
    if (!session) return;
    try {
      const out = await apiCall<{ id: string }>('/v1/learners', {
        method: 'POST', token: session.token,
        body: { pseudonym: newPseudo, class_id: 'class-stats-101', age_band: '18_plus' },
      });
      setCreated(out.id);
    } catch (err) {
      setError(err);
    }
  }

  async function exportData() {
    if (!session || !learnerId) return;
    try {
      const out = await apiCall<unknown>(`/v1/learners/${learnerId}/export`, { token: session.token });
      setExported(JSON.stringify(out, null, 2));
    } catch (err) {
      setError(err);
    }
  }

  return (
    <section className="page">
      <header className="page-head">
        <h1>Learners &amp; Attempts</h1>
        <p className="muted">Evidence capture: each attempt is scored server-side against a protected answer key, which is never returned.</p>
      </header>
      <ErrorBanner error={error ?? items.error} />
      <div className="grid-2">
        <form className="card form" onSubmit={submit}>
          <h2>Submit an attempt</h2>
          <label>Learner
            <select value={learnerId} onChange={(e) => setLearnerId(e.target.value)} disabled={session?.role === 'learner'}>
              {learners.map((l) => <option key={l.subject} value={l.subject}>{l.label}</option>)}
            </select>
          </label>
          <label>Item
            <select value={itemCode} onChange={(e) => setItemCode(e.target.value)}>
              {(items.data ?? []).map((i) => <option key={i.code} value={i.code}>{i.code} - {i.skill_code}</option>)}
            </select>
          </label>
          {selected && <p className="prompt">{selected.prompt}</p>}
          <fieldset className="choices">
            <legend>Your answer</legend>
            {(selected?.choices ?? ['', '', '', '']).map((c, idx) => {
              const letter = 'ABCD'[idx];
              return (
                <label key={letter} className="choice">
                  <input type="radio" name="answer" value={letter} checked={answer === letter} onChange={() => setAnswer(letter)} />
                  <span><strong>{letter}.</strong> {c}</span>
                </label>
              );
            })}
          </fieldset>
          <button className="btn primary" type="submit" disabled={!learnerId || !itemCode}>Submit attempt</button>
        </form>
        <div className="card">
          <h2>Result</h2>
          {result ? (
            <div className="result-pop" data-testid="attempt-result">
              <span className={`badge ${result.correct ? 'state-succeeded' : 'state-failed'}`}>{result.correct ? 'Correct' : 'Not yet'}</span>
              <p className="feedback">{result.feedback}</p>
              <div className="mastery-meter">
                <div className="mastery-fill" style={{ width: `${Math.round(result.mastery.p_mastery * 100)}%` }} />
              </div>
              <p className="muted">
                {result.skill_code}: mastery {(result.mastery.p_mastery * 100).toFixed(1)}% (95% interval {(result.mastery.interval_low * 100).toFixed(0)}-{(result.mastery.interval_high * 100).toFixed(0)}%),
                uncertainty {result.mastery.uncertainty.toFixed(2)}, evidence {result.mastery.evidence_count}
              </p>
            </div>
          ) : <p className="muted">Submit an attempt to see the feedback and the mastery update.</p>}
        </div>
      </div>
      <div className="grid-2">
        <div className="card">
          <h2>Privacy: export a learner's data</h2>
          <button className="btn" type="button" onClick={exportData} disabled={!learnerId}>Export JSON</button>
          {exported && <pre className="code small" data-testid="export-json">{exported}</pre>}
        </div>
        {session?.role !== 'learner' && (
          <form className="card form" onSubmit={createLearner}>
            <h2>Register a pseudonymous learner</h2>
            <label>Pseudonym <input value={newPseudo} onChange={(e) => setNewPseudo(e.target.value)} pattern="[a-z0-9-]+" /></label>
            <button className="btn" type="submit">Create learner</button>
            {created && <p className="muted">Created learner id {created}. Consent is recorded separately.</p>}
          </form>
        )}
      </div>
    </section>
  );
}
