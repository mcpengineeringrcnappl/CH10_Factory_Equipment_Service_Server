import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import { Quiz } from './KnowledgeBase';
import { ErrorNotice, FlowDiagram } from './components';
import { ApiError } from './api';
import { topics } from './learning';

describe('Learning and operational states', () => {
  it('requires all seven answers before scoring and shows explanations', () => {
    const topic = topics[0];
    render(<Quiz topic={topic} />);
    expect(screen.getByRole('button', { name: 'Check answers' })).toBeDisabled();
    topic.questions.forEach(item => fireEvent.click(screen.getByRole('radio', { name: item.options[item.correct] })));
    fireEvent.click(screen.getByRole('button', { name: 'Check answers' }));
    expect(screen.getByText('7 of 7 correct')).toBeInTheDocument();
    expect(screen.getByText(topic.questions[0].explanation, { exact: false })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }));
    expect(screen.getByText('0 of 7 answered')).toBeInTheDocument();
  });
  it('shows correlation and a retry command only for retryable errors', () => {
    render(<ErrorNotice error={new ApiError('Access denied', 'forbidden', 'trace-test', false)} retry={() => {}} />);
    expect(screen.getByRole('alert')).toHaveTextContent('trace-test');
    expect(screen.queryByRole('button', { name: 'Retry' })).not.toBeInTheDocument();
  });
  it('provides an accessible architecture infographic', () => {
    render(<FlowDiagram />);
    expect(screen.getByLabelText(/Request flow/)).toBeInTheDocument();
    expect(screen.getByText('MCP server')).toBeInTheDocument();
  });
});