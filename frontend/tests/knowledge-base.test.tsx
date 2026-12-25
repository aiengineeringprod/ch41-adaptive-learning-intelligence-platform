import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { CheckUnderstanding } from '../src/pages/kb/CheckUnderstanding';
import { Glossary } from '../src/pages/kb/Glossary';
import { Tools } from '../src/pages/kb/Tools';
import { QUESTIONS } from '../src/content/questions';
import { GLOSSARY } from '../src/content/glossary';
import { TOOLS } from '../src/content/tools';

describe('Check My Understanding', () => {
  it('has at least seven grounded multiple-choice questions with four options each', () => {
    expect(QUESTIONS.length).toBeGreaterThanOrEqual(7);
    for (const q of QUESTIONS) {
      expect(q.options).toHaveLength(4);
      expect(q.answer).toBeGreaterThanOrEqual(0);
      expect(q.answer).toBeLessThan(4);
      expect(q.explanation.length).toBeGreaterThan(20);
    }
  });

  it('gives immediate feedback and a final score', () => {
    render(<CheckUnderstanding />);
    const first = screen.getAllByTestId('question')[0];
    const radios = first.querySelectorAll('input[type="radio"]');
    const correctIndex = QUESTIONS[0].answer;
    fireEvent.click(radios[correctIndex]);
    expect(first.querySelector('[role="status"]')?.textContent).toMatch(/Correct/);
    for (const [i, q] of QUESTIONS.entries()) {
      const fs = screen.getAllByTestId('question')[i];
      const inputs = fs.querySelectorAll('input[type="radio"]');
      if (i === 0) continue;
      fireEvent.click(inputs[q.answer]);
    }
    expect(screen.getByTestId('final-score').textContent).toContain(`${QUESTIONS.length} / ${QUESTIONS.length}`);
  });
});

describe('Term glossary', () => {
  it('filters terms by search text', () => {
    render(<MemoryRouter><Glossary /></MemoryRouter>);
    const input = screen.getByLabelText('Search terms');
    fireEvent.change(input, { target: { value: 'approval' } });
    const count = screen.getByTestId('glossary-count').textContent ?? '';
    expect(count).toMatch(new RegExp(`^[1-9]\\d* of ${GLOSSARY.length} terms$`));
    const headings = screen.getAllByRole('heading', { level: 3 }).map((h) => h.textContent);
    expect(headings).toContain('Approval gate');
  });
});

describe('Tools & Frameworks', () => {
  it('lists every technology with a version and a manifest source', () => {
    render(<Tools />);
    expect(TOOLS.length).toBeGreaterThanOrEqual(20);
    for (const t of TOOLS) {
      expect(t.version.length).toBeGreaterThan(0);
      expect(t.source.length).toBeGreaterThan(0);
    }
    expect(screen.getByText('FastAPI')).toBeInTheDocument();
    expect(screen.getByText('pgvector')).toBeInTheDocument();
    expect(screen.getByText('LangGraph')).toBeInTheDocument();
  });
});
