import { useMemo, useState } from 'react';
import { PASS_MARK, QUESTIONS } from '../../content/questions';

/** Multiple choice, immediate feedback per question, and a final score. */
export function CheckUnderstanding() {
  const [picked, setPicked] = useState<Record<string, number>>({});
  const answered = Object.keys(picked).length;
  const score = useMemo(() => QUESTIONS.filter((q) => picked[q.id] === q.answer).length, [picked]);
  const done = answered === QUESTIONS.length;
  const pct = Math.round((answered / QUESTIONS.length) * 100);
  return (
    <section className="page kb">
      <header className="page-head"><h1>Check My Understanding</h1>
        <p className="muted">{QUESTIONS.length} questions grounded in this project. Pick one option; feedback appears at once.</p></header>
      <div className="card">
        <div className="progress" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}><div className="progress-fill" style={{ width: `${pct}%` }} /></div>
        <p className="muted" data-testid="quiz-progress">{answered} of {QUESTIONS.length} answered</p>
      </div>
      {QUESTIONS.map((q, qi) => {
        const choice = picked[q.id];
        const answeredQ = choice !== undefined;
        const correct = answeredQ && choice === q.answer;
        return (
          <fieldset key={q.id} className="card question" data-testid="question">
            <legend><strong>Q{qi + 1}.</strong> {q.prompt}</legend>
            {q.options.map((opt, oi) => (
              <label key={opt} className={`option${answeredQ && oi === q.answer ? ' right' : ''}${answeredQ && oi === choice && oi !== q.answer ? ' wrong' : ''}`}>
                <input type="radio" name={q.id} disabled={answeredQ} checked={choice === oi} onChange={() => setPicked({ ...picked, [q.id]: oi })} />
                <span>{opt}</span>
              </label>
            ))}
            {answeredQ && (
              <p className={`feedback ${correct ? 'ok' : 'no'}`} role="status">
                {correct ? 'Correct. ' : 'Not quite. '}{q.explanation}
              </p>
            )}
          </fieldset>
        );
      })}
      {done && (
        <div className="card score-card" data-testid="final-score">
          <h2>Your score: {score} / {QUESTIONS.length}</h2>
          <p>{score / QUESTIONS.length >= PASS_MARK ? 'You have a solid grasp of the design rules.' : 'Review the Explain the Code and About pages, then try again.'}</p>
          <button className="btn" type="button" onClick={() => setPicked({})}>Start again</button>
        </div>
      )}
    </section>
  );
}
