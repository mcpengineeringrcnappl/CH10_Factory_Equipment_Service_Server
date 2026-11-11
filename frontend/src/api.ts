export interface Machine {
  id: string; workspace: string; name: string; line: string;
  status: 'operational' | 'attention' | 'maintenance';
  temperature: number; vibration: number; throughput: number; health: number;
  sensor: string; maintenance_plan: string; observed_at: string; source: string;
}

export interface Preview {
  machine_id: string; reason: string; priority: string; maintenance_plan: string;
  safety: string; side_effect: string;
}

export interface ServiceResult {
  id: string; actor: string; workspace: string; status: string; trace_id: string; created_at: string;
  data: { machine: Machine; preview: Preview | null; summary: string; work_order_id?: string;
    protocol_version: string; workflow: { name: string; version: string; nodes: string[]; mode: string } };
}

export interface Capability {
  name: string; kind: string; description: string; enabled: boolean; owner: string;
  side_effect: boolean; protocol_version: string; input_schema: Record<string, unknown>;
  output_schema?: Record<string, unknown>; uri?: string;
}

export interface AuditEvent {
  id: number; actor: string; action: string; resource: string; decision: string; trace_id: string; created_at: string;
}

export class ApiError extends Error {
  category: string;
  correlationId: string;
  retryable: boolean;
  constructor(message: string, category = 'network', correlationId = 'not-issued', retryable = true) {
    super(message);
    this.category = category;
    this.correlationId = correlationId;
    this.retryable = retryable;
  }
}

export async function api<T>(path: string, actor: string, init: RequestInit = {}): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, { ...init, headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${actor}`, ...init.headers }, signal: init.signal ?? AbortSignal.timeout(25000) });
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error;
    throw new ApiError('The service could not be reached. Retry the request.');
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    const detail = body.error;
    throw new ApiError(detail?.message ?? 'The service returned an unexpected response.', detail?.category ?? 'http', detail?.correlation_id ?? response.headers.get('X-Correlation-ID') ?? 'not-issued', detail?.retryable ?? response.status >= 500);
  }
  return response.json() as Promise<T>;
}

export const query = (workspace: string) => `?workspace=${encodeURIComponent(workspace)}`;
export const humanize = (value: string) => value.replaceAll('_', ' ').replaceAll('.', ' / ');