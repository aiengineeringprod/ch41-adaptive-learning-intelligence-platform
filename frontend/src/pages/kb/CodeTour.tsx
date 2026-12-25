import { ArchitectureInfographic } from '../../components/Infographic';
import tour from '../../content/code-excerpts.json';

interface Excerpt { id: string; group: string; file: string; title: string; explanation: string; lines: [number, number]; code: string }
interface Tour { generated_from: string; folder_map: string[]; request_flow: string[]; excerpts: Excerpt[] }
const data = tour as Tour;

export function CodeTour() {
  return (
    <section className="page kb">
      <header className="page-head"><h1>Explain the Code</h1>
        <p className="muted">A guided tour. Every snippet is a real excerpt copied from the repository by <code>scripts/generate_code_excerpts.py</code> (generated from {data.generated_from}).</p></header>
      <div className="card"><h2>Folder map</h2><pre className="code small">{data.folder_map.join('\n')}</pre></div>
      <div className="card"><h2>Request flow</h2>
        <ol className="flow-list">{data.request_flow.map((s) => <li key={s}>{s}</li>)}</ol>
        <ArchitectureInfographic />
      </div>
      {data.excerpts.map((e) => (
        <article key={e.id} className="card excerpt" data-testid="excerpt">
          <div className="card-head"><h3>{e.title}</h3><span className="tag">{e.group}</span></div>
          <p className="muted"><code>{e.file}</code> lines {e.lines[0]}-{e.lines[1]}</p>
          <p>{e.explanation}</p>
          <pre className="code">{e.code}</pre>
        </article>
      ))}
    </section>
  );
}
