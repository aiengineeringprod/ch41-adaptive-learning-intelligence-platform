/** Typed fetch wrapper. All calls go through the nginx `/api` proxy (or the Vite dev proxy). */

export interface Problem {
  status: number;
  code: string;
  detail: string;
  correlation_id?: string;
}

export class ApiProblem extends Error {
  readonly problem: Problem;
  constructor(problem: Problem) {
    super(`${problem.status} ${problem.code}: ${problem.detail}`);
    this.problem = problem;
  }
}

export interface Session {
  token: string;
  subject: string;
  role: 'learner' | 'instructor' | 'admin' | 'analyst';
  tenant_id: string;
  label: string;
}

const BASE = '/api';

export async function apiCall<T>(
  path: string,
  opts: { method?: string; body?: unknown; token?: string; headers?: Record<string, string> } = {},
): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json', ...(opts.headers ?? {}) };
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json';
  if (opts.token) headers.Authorization = `Bearer ${opts.token}`;
  const res = await fetch(`${BASE}${path}`, {
    method: opts.method ?? 'GET',
    headers,
    body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
  });
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) {
    const p = data ?? {};
    throw new ApiProblem({
      status: res.status,
      code: p.code ?? 'error',
      detail: p.detail ?? res.statusText,
      correlation_id: p.correlation_id,
    });
  }
  return data as T;
}

export const newIdempotencyKey = (): string =>
  (globalThis.crypto?.randomUUID?.() ?? `k-${Date.now()}-${Math.random().toString(16).slice(2)}`);
