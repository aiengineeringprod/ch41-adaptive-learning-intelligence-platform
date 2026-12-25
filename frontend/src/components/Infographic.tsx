/** Inline SVG architecture infographic. Animated flow dashes respect prefers-reduced-motion via CSS. */
export function ArchitectureInfographic() {
  const box = (x: number, y: number, w: number, h: number, title: string, sub: string, cls: string) => (
    <g className={`node ${cls}`} transform={`translate(${x},${y})`}>
      <rect width={w} height={h} rx={14} />
      <text x={w / 2} y={h / 2 - 4} textAnchor="middle" className="node-title">{title}</text>
      <text x={w / 2} y={h / 2 + 14} textAnchor="middle" className="node-sub">{sub}</text>
    </g>
  );
  return (
    <svg viewBox="0 0 960 330" className="infographic" role="img" aria-labelledby="arch-title arch-desc">
      <title id="arch-title">Adaptive learning architecture</title>
      <desc id="arch-desc">Browser to nginx, FastAPI, LangGraph orchestrator with agents, PostgreSQL with pgvector, and the MCP server.</desc>
      {box(10, 120, 150, 84, 'React UI', 'menus, workflow, approvals', 'c-ui')}
      {box(200, 120, 150, 84, 'nginx', 'serves UI, proxies /api', 'c-edge')}
      {box(390, 120, 170, 84, 'FastAPI', 'policy, consent, tenancy', 'c-api')}
      {box(600, 20, 180, 96, 'LangGraph', 'context > tracing > mapping > plan > coach > fairness', 'c-agent')}
      {box(600, 190, 180, 96, 'MCP server', 'read tools + approval-gated mutations', 'c-mcp')}
      {box(820, 120, 130, 84, 'PostgreSQL', '+ pgvector', 'c-db')}
      <path className="flow" d="M160 162 H200" />
      <path className="flow" d="M350 162 H390" />
      <path className="flow" d="M560 150 C580 90, 585 70, 600 68" />
      <path className="flow" d="M560 175 C580 230, 585 238, 600 238" />
      <path className="flow" d="M780 68 C800 90, 800 130, 820 150" />
      <path className="flow" d="M780 238 C800 215, 800 190, 820 180" />
      <g className="legend" transform="translate(10,262)">
        <text x="0" y="0" className="legend-text">Evidence is stored raw; mastery is derived. Agents propose; policy and the approval gate decide.</text>
      </g>
    </svg>
  );
}

export function ApprovalFlowInfographic() {
  const steps = ['Propose', 'Approve (other person)', 'Execute once', 'Succeeded / Failed / Unknown'];
  return (
    <svg viewBox="0 0 960 120" className="infographic compact" role="img" aria-label="Approval lifecycle">
      {steps.map((s, i) => (
        <g key={s} transform={`translate(${12 + i * 240},20)`} className="step-node" style={{ animationDelay: `${i * 0.15}s` }}>
          <rect width={210} height={62} rx={12} />
          <text x={105} y={38} textAnchor="middle" className="node-title">{s}</text>
        </g>
      ))}
      {[0, 1, 2].map((i) => (
        <path key={i} className="flow" d={`M${222 + i * 240} 51 H${252 + i * 240}`} />
      ))}
    </svg>
  );
}
