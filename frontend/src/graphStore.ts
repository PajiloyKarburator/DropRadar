// Граф переводов в памяти браузера. Живёт дольше, чем экран карты: позиции точек
// считаются один раз и сохраняются при переходах между экранами и после добавления схем.

import Graph from 'graphology'
import type { GraphData, GNode } from './api'

export interface NodeAttrs {
  x: number
  y: number
  size: number
  label: string
  kind: 'c' | 'e'
  risk: number | null
  net: number
  netRole: GNode['nr']
  isNew?: boolean
}
export interface EdgeAttrs {
  amount: number
  count: number
  net: number
}

export type FlowGraph = Graph<NodeAttrs, EdgeAttrs>

let graph: FlowGraph | null = null
let version = -1
let laidOut = false
let serverLayout = false

export function getGraph(): FlowGraph | null {
  return graph
}
export function graphVersion(): number {
  return version
}
export function isLaidOut(): boolean {
  return laidOut
}
export function markLaidOut(): void {
  laidOut = true
}
/** Координаты пришли с сервера: раскладывать граф в браузере не нужно. */
export function hasServerLayout(): boolean {
  return serverLayout
}

export const edgeKey = (s: string, t: string) => `${s}->${t}`

/** Строит граф или обновляет существующий, сохраняя позиции уже известных точек. */
export function syncGraph(data: GraphData): { graph: FlowGraph; added: string[] } {
  const g: FlowGraph = new Graph<NodeAttrs, EdgeAttrs>({ type: 'directed', multi: false, allowSelfLoops: false })
  const old = graph
  const added: string[] = []
  // соседи для размещения новых точек рядом с уже известными
  const nb = new Map<string, string[]>()
  for (const e of data.edges) {
    if (!nb.has(e.s)) nb.set(e.s, [])
    if (!nb.has(e.t)) nb.set(e.t, [])
    nb.get(e.s)!.push(e.t)
    nb.get(e.t)!.push(e.s)
  }
  for (const n of data.nodes) {
    let x: number, y: number
    let isNew = false
    if (n.x !== undefined && n.y !== undefined) {
      x = n.x
      y = n.y
      if (old && !old.hasNode(n.id)) {
        isNew = true
        added.push(n.id)
      }
    } else if (old && old.hasNode(n.id)) {
      x = old.getNodeAttribute(n.id, 'x')
      y = old.getNodeAttribute(n.id, 'y')
    } else {
      const anchor = old ? (nb.get(n.id) || []).find((m) => old.hasNode(m)) : undefined
      if (anchor && old) {
        x = old.getNodeAttribute(anchor, 'x') + (Math.random() - 0.5) * 20
        y = old.getNodeAttribute(anchor, 'y') + (Math.random() - 0.5) * 20
      } else {
        const a = Math.random() * Math.PI * 2
        const r = Math.sqrt(Math.random()) * (old ? 300 : 100)
        x = Math.cos(a) * r
        y = Math.sin(a) * r
      }
      if (old) {
        isNew = true
        added.push(n.id)
      }
    }
    g.addNode(n.id, {
      x, y,
      size: n.k === 'c' ? 2 : 1.3,
      label: n.l,
      kind: n.k, risk: n.r, net: n.n, netRole: n.nr, isNew,
    })
  }
  for (const e of data.edges) {
    if (!g.hasNode(e.s) || !g.hasNode(e.t)) continue
    g.addDirectedEdgeWithKey(edgeKey(e.s, e.t), e.s, e.t, { amount: e.a, count: e.c, net: e.n })
  }
  serverLayout = data.nodes.length > 0 && data.nodes.every((n) => n.x !== undefined)
  if (serverLayout) laidOut = true
  graph = g
  version = data.version
  return { graph: g, added }
}
