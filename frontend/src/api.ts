import type {
  BenchmarkStatus,
  BotInfo,
  CfrShowcase,
  HandReplay,
  HandSummary,
  LeaderboardEntry,
  PreflopBuckets,
  TableSnapshot,
  TableStatus,
  TrainingMetrics,
} from './types'

/** Vite dev proxies `/api` → backend; production is same-origin. */
const API = import.meta.env.DEV ? '/api' : ''

export class ApiError extends Error {
  status: number
  body: string

  constructor(status: number, body: string) {
    super(body || `HTTP ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.body = body
  }

  get notFound(): boolean {
    return this.status === 404
  }
}

/** Turn whatever the server sent back into a sentence a person can act on. */
function friendly(status: number, text: string): string {
  try {
    const detail = (JSON.parse(text) as { detail?: unknown }).detail
    if (typeof detail === 'string' && detail) return detail
  } catch {
    /* not JSON: fall through */
  }
  if (status >= 500) return `The server hit a problem (error ${status}). Try again in a moment.`
  return text || `Request failed (error ${status}).`
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${API}${path}`, {
      headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
      ...init,
    })
  } catch {
    throw new ApiError(
      0,
      "Can't reach the Bluff server. Check that the backend is running, then try again.",
    )
  }
  if (!res.ok) {
    const text = await res.text()
    throw new ApiError(res.status, friendly(res.status, text || res.statusText))
  }
  return res.json() as Promise<T>
}

export function isNotFound(err: unknown): boolean {
  return err instanceof ApiError && err.notFound
}

/** Spectator pacing; `chatter` (0..1) is how often the animals banter. */
export interface PaceOptions {
  pause_s?: number
  action_delay_s?: number
  chatter?: number
}

export const api = {
  health: () => request<{ status: string }>('/health'),
  bots: () => request<BotInfo[]>('/bots'),
  leaderboard: () => request<LeaderboardEntry[]>('/leaderboard'),
  cfrMetrics: () => request<TrainingMetrics>('/cfr/training-metrics'),
  preflopBuckets: () => request<PreflopBuckets>('/cfr/preflop-buckets'),
  cfrShowcase: () => request<CfrShowcase>('/cfr/showcase'),
  benchmark: () => request<BenchmarkStatus>('/benchmark'),
  runBenchmark: (body: { deals?: number; bots?: string[]; workers?: number } = {}) =>
    request<BenchmarkStatus>('/benchmark/run', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  hands: (params?: { table_id?: string; limit?: number }) => {
    const q = new URLSearchParams()
    if (params?.table_id) q.set('table_id', params.table_id)
    if (params?.limit) q.set('limit', String(params.limit))
    const suffix = q.toString() ? `?${q}` : ''
    return request<HandSummary[]>(`/hands${suffix}`)
  },
  hand: (id: number) => request<HandReplay>(`/hands/${id}`),
  tables: () => request<TableStatus[]>('/tables'),
  table: (id: string) => request<TableStatus>(`/tables/${id}`),
  snapshot: (id: string) => request<TableSnapshot>(`/tables/${id}/snapshot`),
  createTable: (body: {
    bots: string[]
    table_id?: string
    seed?: number
    starting_stack?: number
    small_blind?: number
    big_blind?: number
  }) =>
    request<TableStatus>('/tables', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  sit: (body: {
    bots: string[]
    human_name?: string
    table_id?: string
    seed?: number
    starting_stack?: number
  }) =>
    request<TableStatus>('/tables/sit', {
      method: 'POST',
      body: JSON.stringify(body),
    }),
  start: (tableId: string, opts: PaceOptions = {}) =>
    request<TableStatus>(`/tables/${tableId}/start`, {
      method: 'POST',
      body: JSON.stringify({
        pause_s: opts.pause_s ?? 3.5,
        action_delay_s: opts.action_delay_s ?? 1.35,
        chatter: opts.chatter ?? null,
      }),
    }),
  pace: (tableId: string, opts: PaceOptions) =>
    request<TableStatus>(`/tables/${tableId}/pace`, {
      method: 'POST',
      body: JSON.stringify(opts),
    }),
  stop: (tableId: string) => request<TableStatus>(`/tables/${tableId}/stop`, { method: 'POST' }),
  pause: (tableId: string) => request<TableStatus>(`/tables/${tableId}/pause`, { method: 'POST' }),
  resume: (tableId: string) =>
    request<TableStatus>(`/tables/${tableId}/resume`, { method: 'POST' }),
  step: (tableId: string) => request<TableStatus>(`/tables/${tableId}/step`, { method: 'POST' }),
  play: (tableId: string, hands: number) =>
    request<TableStatus>(`/tables/${tableId}/play`, {
      method: 'POST',
      body: JSON.stringify({ hands }),
    }),
  action: (tableId: string, action: string, amount = 0, table_talk?: string) =>
    request<{ status: string }>(`/tables/${tableId}/action`, {
      method: 'POST',
      body: JSON.stringify({ action, amount, table_talk }),
    }),
}

export function wsUrl(tableId: string): string {
  const proto = window.location.protocol === 'https:' ? 'wss' : 'ws'
  return `${proto}://${window.location.host}/ws/tables/${tableId}`
}
