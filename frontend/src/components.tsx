import { Activity, ArrowRight, CheckCircle2, Database, LoaderCircle, Server, ShieldCheck, Workflow } from 'lucide-react';
import { useEffect, useState } from 'react';
import { ApiError, api, humanize } from './api';

export function useRemote<T>(path: string | null, actor: string) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [loading, setLoading] = useState(Boolean(path));
  const [revision, setRevision] = useState(0);
  useEffect(() => {
    if (!path) { setLoading(false); setData(null); setError(null); return; }
    const controller = new AbortController();
    setLoading(true); setError(null); setData(null);
    api<T>(path, actor, { signal: controller.signal }).then(setData).catch(error => {
      if (!controller.signal.aborted) setError(error);
    }).finally(() => { if (!controller.signal.aborted) setLoading(false); });
    return () => controller.abort();
  }, [path, actor, revision]);
  return { data, error, loading, reload: () => setRevision(value => value + 1) };
}

export function ErrorNotice({ error, retry }: { error: Error | null; retry?: () => void }) {
  if (!error) return null;
  return <div className="error-notice" role="alert"><div><strong>{error instanceof ApiError ? humanize(error.category) : 'Request failed'}</strong><p>{error.message}</p>{error instanceof ApiError && <code>Correlation: {error.correlationId}</code>}</div>{retry && (!(error instanceof ApiError) || error.retryable) && <button className="secondary" onClick={retry}>Retry</button>}</div>;
}

export function Loading({ label = 'Retrieving plant context' }: { label?: string }) {
  return <div className="loading" role="status"><LoaderCircle size={20} className="spin" />{label}</div>;
}

export function Status({ value }: { value: string }) {
  return <span className={`status ${value}`}><span />{humanize(value)}</span>;
}

export function FlowDiagram({ compact = false }: { compact?: boolean }) {
  const steps = [{ icon: Activity, title: 'React host', note: 'Context & confirmation' }, { icon: Workflow, title: 'FastAPI + graph', note: 'Validate, retrieve, preview' }, { icon: Server, title: 'MCP server', note: 'Tools, resources, prompts' }, { icon: Database, title: 'PostgreSQL', note: 'Scoped records & audit' }];
  return <div className={`flow-diagram ${compact ? 'compact' : ''}`} aria-label="Request flow: React host to FastAPI and LangGraph to MCP server to PostgreSQL">
    {steps.map((step, index) => <div className="flow-step" key={step.title}><div className="flow-icon"><step.icon size={22} /></div><div><span className="step-number">0{index + 1}</span><strong>{step.title}</strong>{!compact && <small>{step.note}</small>}</div>{index < steps.length - 1 && <ArrowRight className="flow-arrow" size={17} />}</div>)}
  </div>;
}

export function BoundaryNote() {
  return <div className="boundary-note"><ShieldCheck size={19} /><span>Synthetic observations. Planning records only. No equipment control.</span><CheckCircle2 size={16} /></div>;
}