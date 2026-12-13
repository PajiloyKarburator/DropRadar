// Типы ответов API и функции запросов.

export interface Stats {
  version: number
  period_start: string
  period_end: string
  label_start: string
  transactions: number
  accounts_checked: number
  red: number
  yellow: number
  networks: number
  money_at_risk: number
  threshold: number
  levels: { yellow: number; red: number }
  model_title: string
  pr_auc_demo: number | null
  pr_auc_ibm: number | null
  injected: number
  analyze_seconds: number
}

export interface GNode {
  id: string
  l: string // имя владельца или описание счёта
  k: 'c' | 'e' // c — клиент нашего банка, e — счёт в другом банке
  r: number | null // риск 0..100
  n: number // номер сети (0 — нет)
  nr: '' | 'member' | 'source' | 'sink'
  x?: number // координаты, посчитанные сервером (если есть — браузер граф не раскладывает)
  y?: number
}
export interface GEdge {
  s: string
  t: string
  a: number
  c: number
  n: number
}
export interface GraphData {
  version: number
  nodes: GNode[]
  edges: GEdge[]
}

export interface Reason {
  feature: string
  title: string
  text: string
  weight: number
}
export interface Operation {
  t: string
  dir: 'in' | 'out'
  cp: string
  cp_name: string
  cp_kind: string
  amount: number
  cp_risk: number | null
}
export interface Neighbor {
  id: string
  name: string
  kind: string
  n: number
  sum_in: number
  sum_out: number
  risk: number | null
}
export interface Account {
  id: string
  name: string
  kind: string
  bank: string
  opened: string | null
  network: number
  network_role: string
  scored: boolean
  risk: number | null
  level: 'green' | 'yellow' | 'red' | 'none'
  headline: string | null
  reasons: Reason[]
  counter_reasons: Reason[]
  metrics: { feature: string; title: string; value: number | null }[]
  operations: Operation[]
  operations_total: number
  neighbors: Neighbor[]
  truth: { is_drop: boolean; role: string; segment: string }
}

export interface NetworkMember {
  id: string
  name: string
  risk: number
}
export interface NetworkInfo {
  id: number
  pattern: string
  pattern_title: string
  n_members: number
  n_sources: number
  n_sinks: number
  amount_in: number
  amount_out: number
  max_risk: number
  t_min: string
  t_max: string
  members: NetworkMember[]
}
export interface Flow {
  t: string
  s: string
  d: string
  a: number
  sn: string
  dn: string
}
export interface NetworkDetail extends NetworkInfo {
  flows: Flow[]
  sources: string[]
  sinks: string[]
  description: string
  truth_drops: number
}

export interface TopItem {
  id: string
  name: string
  risk: number
  network: number
  headline: string | null
}

export interface CurvePoint {
  threshold: number
  alerts: number
  tp: number
  fp: number
  fn: number
  precision: number
  recall: number
  networks_caught: number
  networks_total: number
}
export interface Summary {
  n: number
  positives: number
  pr_auc: number | null
  roc_auc: number | null
  precision: number
  recall: number
  alerts: number
  networks_total: number
  networks_caught: number
  at_k: { k: number; precision: number; recall: number }[]
}
export interface Report {
  dataset: string
  model_title: string
  train: { start: string; end: string; accounts: number; positives: number }
  test: { start: string; label_start: string; end: string; accounts: number; positives: number }
  model_metrics: Summary
  rules_metrics: Summary
  plain: string[]
  curve: CurvePoint[]
  rules_curve: CurvePoint[]
  importance?: { feature: string; gain: number }[]
}
export interface Metrics {
  demo: Report | null
  ibm: Report | null
}

export interface Pattern {
  id: string
  title: string
  description: string
}
export interface InjectResult {
  pattern: string
  title: string
  description: string
  drops: { id: string; risk: number }[]
  caught: number
  total: number
  networks: number[]
  transactions: number
  version: number
}
export interface SearchItem {
  id: string
  name: string
  kind: string
  risk: number | null
}

async function get<T>(url: string): Promise<T> {
  const r = await fetch(url)
  if (!r.ok) throw new Error(`${r.status}: ${await r.text()}`)
  return r.json()
}
async function post<T>(url: string, body?: unknown): Promise<T> {
  const r = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!r.ok) throw new Error(`${r.status}: ${await r.text()}`)
  return r.json()
}

export const api = {
  stats: () => get<Stats>('/api/stats'),
  graph: () => get<GraphData>('/api/graph'),
  account: (id: string) => get<Account>(`/api/accounts/${encodeURIComponent(id)}`),
  networks: () => get<NetworkInfo[]>('/api/networks'),
  network: (id: number) => get<NetworkDetail>(`/api/networks/${id}`),
  example: () => get<NetworkDetail>('/api/example'),
  top: (limit = 30) => get<TopItem[]>(`/api/top?limit=${limit}`),
  search: (q: string) => get<SearchItem[]>(`/api/search?q=${encodeURIComponent(q)}`),
  metrics: () => get<Metrics>('/api/metrics'),
  patterns: () => get<Pattern[]>('/api/patterns'),
  inject: (pattern: string) => post<InjectResult>('/api/scenario/inject', { pattern }),
  reset: () => post<Stats>('/api/scenario/reset'),
}
