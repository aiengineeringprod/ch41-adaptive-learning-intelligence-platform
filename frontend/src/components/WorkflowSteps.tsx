export interface StepView {
  agent: string;
  status: string;
  summary: string;
  output_schema_version: string;
  duration_ms?: number;
}

const ORDER = ['learner_context', 'knowledge_tracing', 'content_mapping', 'intervention_planner', 'assessment_coach', 'fairness_evaluator', 'persist'];

/** Animated progress through the orchestrator nodes. Completed steps animate in with a stagger. */
export function WorkflowSteps({ steps, status }: { steps: StepView[]; status: string }) {
  const done = new Map(steps.map((s) => [s.agent, s]));
  const total = ORDER.length;
  const completed = ORDER.filter((n) => done.get(n)?.status === 'succeeded').length;
  const pct = Math.round((completed / total) * 100);
  return (
    <div className="steps" data-testid="workflow-steps">
      <div className="progress" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={pct}>
        <div className="progress-fill" style={{ width: `${pct}%` }} />
      </div>
      <ol className="step-list">
        {ORDER.map((name, i) => {
          const s = done.get(name);
          const cls = s ? s.status : status === 'running' ? 'pending-live' : 'pending';
          return (
            <li key={name} className={`step step-${cls}`} style={{ animationDelay: `${i * 90}ms` }}>
              <span className="step-index">{i + 1}</span>
              <div>
                <div className="step-name">{name.replace(/_/g, ' ')}</div>
                <div className="step-sum">{s ? s.summary : 'waiting'}</div>
              </div>
              {s?.duration_ms !== undefined && <span className="step-ms">{Math.round(s.duration_ms)} ms</span>}
            </li>
          );
        })}
      </ol>
    </div>
  );
}
