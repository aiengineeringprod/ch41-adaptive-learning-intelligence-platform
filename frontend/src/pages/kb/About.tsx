import { ABOUT } from '../../content/about';

export function About() {
  return (
    <section className="page kb">
      <header className="page-head"><h1>About this Project</h1><p className="muted">Purpose, scope, non-goals, and what is and is not production-ready.</p></header>
      <div className="card hero-card">
        <p className="lead">{ABOUT.purpose}</p>
        <p className="muted">Book chapter {ABOUT.chapter.number}: {ABOUT.chapter.book}. Source PRD: <code>prds/{ABOUT.chapter.prd}</code>.</p>
      </div>
      <div className="grid-2">
        <div className="card"><h2>Scope</h2><ul className="bullets">{ABOUT.scope.map((s) => <li key={s}>{s}</li>)}</ul></div>
        <div className="card"><h2>Non-goals and safety boundaries</h2><ul className="bullets">{ABOUT.nonGoals.map((s) => <li key={s}>{s}</li>)}</ul></div>
      </div>
      <div className="grid-2">
        <div className="card ready"><h2>Verified in this build</h2><ul className="bullets">{ABOUT.productionReadiness.ready.map((s) => <li key={s}>{s}</li>)}</ul></div>
        <div className="card notready"><h2>Not production-ready</h2><ul className="bullets">{ABOUT.productionReadiness.notReady.map((s) => <li key={s}>{s}</li>)}</ul></div>
      </div>
    </section>
  );
}
