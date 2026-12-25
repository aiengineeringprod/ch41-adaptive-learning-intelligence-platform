import { render, screen } from '@testing-library/react';
import { StateBadge, STATE_LABEL } from '../src/components/StateBadge';

describe('StateBadge', () => {
  it.each([
    ['proposed', 'Proposed'],
    ['approved', 'Approved'],
    ['executing', 'Executing'],
    ['succeeded', 'Succeeded'],
    ['failed', 'Failed'],
    ['unknown_outcome', 'Unknown outcome'],
  ])('renders %s distinctly as %s', (state, label) => {
    render(<StateBadge state={state} />);
    const badge = screen.getByRole('status');
    expect(badge).toHaveTextContent(label);
    expect(badge).toHaveAttribute('data-state', state);
  });

  it('covers every approval state from the PRD', () => {
    for (const s of ['proposed', 'approved', 'executing', 'succeeded', 'failed', 'unknown_outcome']) {
      expect(STATE_LABEL[s]).toBeTruthy();
    }
  });
});
