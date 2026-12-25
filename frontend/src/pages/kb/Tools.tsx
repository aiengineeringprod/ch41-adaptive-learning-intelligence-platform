import { TOOLS } from '../../content/tools';

export function Tools() {
  return (
    <section className="page kb">
      <header className="page-head"><h1>Tools &amp; Frameworks</h1><p className="muted">Every technology this project uses, its version (from the lock or manifest), its role, and why it was chosen.</p></header>
      <div className="card">
        <table className="table" data-testid="tools-table">
          <thead><tr><th>Name</th><th>Layer</th><th>Version</th><th>Role</th><th>Why</th><th>Source</th></tr></thead>
          <tbody>
            {TOOLS.map((t) => (
              <tr key={t.name}><td><strong>{t.name}</strong></td><td><span className="tag">{t.layer}</span></td>
                <td><code>{t.version}</code></td><td>{t.role}</td><td>{t.why}</td><td><code>{t.source}</code></td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
