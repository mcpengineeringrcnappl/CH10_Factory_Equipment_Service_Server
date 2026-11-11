import { describe, expect, it } from 'vitest';
import { topics } from './learning';
import { ApiError, api } from './api';

describe('Knowledge Base coverage', () => {
  it('includes the required dedicated left-menu topics', () => {
    expect(topics.map(topic => topic.label)).toEqual(expect.arrayContaining(['About this Project', 'Explain the Code', 'Term Glossary', 'Tools & Frameworks']));
  });
  for (const topic of topics) {
    it(`has at least seven valid questions for ${topic.label}`, () => {
      expect(topic.questions.length).toBeGreaterThanOrEqual(7);
      for (const item of topic.questions) {
        expect(item.options).toHaveLength(3);
        expect(item.options[item.correct]).toBeTruthy();
        expect(item.explanation.length).toBeGreaterThan(20);
      }
      expect(new Set(topic.questions.map(item => item.question)).size).toBe(topic.questions.length);
    });
  }
  it('keeps actionable API errors', () => {
    const error = new ApiError('Retry safely', 'dependency_unavailable', 'trace-123', true);
    expect(error.correlationId).toBe('trace-123');
    expect(error.retryable).toBe(true);
  });
});