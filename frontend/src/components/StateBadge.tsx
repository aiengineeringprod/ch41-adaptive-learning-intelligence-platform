/** Workflow and approval states shown distinctly (PRD 8): proposed, approved, executing, succeeded, failed, unknown-outcome. */
export const STATE_LABEL: Record<string, string> = {
  proposed: 'Proposed',
  approved: 'Approved',
  executing: 'Executing',
  succeeded: 'Succeeded',
  failed: 'Failed',
  unknown_outcome: 'Unknown outcome',
  expired: 'Expired',
  rejected: 'Rejected',
  running: 'Running',
  paused: 'Paused',
  cancelled: 'Cancelled',
  timed_out: 'Timed out',
  overridden: 'Overridden',
  suspended: 'Suspended',
};

export function StateBadge({ state }: { state: string }) {
  const label = STATE_LABEL[state] ?? state;
  return (
    <span className={`badge state-${state}`} data-state={state} role="status" aria-label={`state: ${label}`}>
      <span className="dot" aria-hidden="true" />
      {label}
    </span>
  );
}
