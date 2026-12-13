// Карта связей: WebGL-отрисовка графа переводов (Sigma.js), раскладка ForceAtlas2,
// анимация «Анализа», фокус на сети и проигрывание движения денег.

import { forwardRef, useEffect, useImperativeHandle, useRef } from 'react'
import Sigma from 'sigma'
import forceAtlas2 from 'graphology-layout-forceatlas2'
import FA2Layout from 'graphology-layout-forceatlas2/worker'
import type { Flow, NetworkDetail } from '../api'
import { edgeKey, hasServerLayout, isLaidOut, markLaidOut, type EdgeAttrs, type FlowGraph, type NodeAttrs } from '../graphStore'

const C = {
  bg: '#0b1426',
  rawClient: '#6d83c9',
  rawExternal: '#3b4a66',
  green: '#37b24d',
  yellow: '#fab005',
  red: '#ff4d4f',
  external: '#4a5568',
  source: '#ffa94d',
  sink: '#c2255c',
  fade: 'rgba(80, 95, 125, 0.18)',
  rawEdge: 'rgba(110, 140, 220, 0.10)',
  edge: 'rgba(130, 150, 180, 0.07)',
  suspEdge: 'rgba(255, 77, 79, 0.85)',
  flowEdge: '#ffe066',
  selEdge: 'rgba(230, 236, 245, 0.7)',
}

export interface GraphViewHandle {
  runAnalysis: () => void
  focusNetwork: (net: NetworkDetail) => void
  playFlows: (flows: Flow[]) => void
  clearFocus: () => void
  resetCamera: () => void
}

interface Props {
  graph: FlowGraph
  analyzed: boolean
  levels: { yellow: number; red: number }
  selected: string | null
  added: string[]
  onSelect: (id: string | null) => void
  onAnalysisDone: () => void
  onFlowStep?: (f: Flow | null, i: number, total: number) => void
  onLayoutState?: (running: boolean) => void
}

interface ViewState {
  phase: 'raw' | 'animating' | 'done'
  t0: number
  reveal: Map<string, number>
  edgeReveal: Map<string, number>
  duration: number
  selected: string | null
  selNbrs: Set<string>
  focus: Set<string> | null
  focusNet: number
  flowActive: string | null
  flowDone: Set<string>
  playing: boolean
}

function riskColor(a: NodeAttrs, levels: { yellow: number; red: number }): string {
  if (a.kind === 'e' || a.risk === null) {
    if (a.netRole === 'source') return C.source
    if (a.netRole === 'sink') return C.sink
    return C.external
  }
  if (a.risk >= levels.red) return C.red
  if (a.risk >= levels.yellow) return C.yellow
  if (a.netRole === 'source') return C.source
  return C.green
}

/** Время появления цвета у каждой точки и линии: сети «расползаются» от источников денег. */
function computeReveal(g: FlowGraph) {
  const reveal = new Map<string, number>()
  const edgeReveal = new Map<string, number>()
  const nets = new Map<number, string[]>()
  g.forEachNode((n, a) => {
    if (a.net) {
      if (!nets.has(a.net)) nets.set(a.net, [])
      nets.get(a.net)!.push(n)
    }
  })
  const ids = [...nets.keys()].sort((a, b) => a - b)
  const step = Math.min(220, 2600 / Math.max(1, ids.length))
  let maxT = 0
  ids.forEach((net, i) => {
    const nodes = nets.get(net)!
    const offset = i * step
    const depth = new Map<string, number>()
    let frontier = nodes.filter((n) => g.getNodeAttribute(n, 'netRole') === 'source')
    frontier.forEach((n) => depth.set(n, 0))
    let d = 0
    while (frontier.length && d < 12) {
      const next: string[] = []
      for (const n of frontier) {
        g.forEachOutEdge(n, (_e, ea, _s, t) => {
          if (ea.net === net && !depth.has(t)) {
            depth.set(t, d + 1)
            next.push(t)
          }
        })
      }
      frontier = next
      d++
    }
    for (const n of nodes) {
      const dd = depth.get(n) ?? (g.getNodeAttribute(n, 'netRole') === 'sink' ? d + 1 : 1)
      const t = offset + dd * 380 + Math.random() * 120
      reveal.set(n, t)
      maxT = Math.max(maxT, t)
    }
  })
  g.forEachEdge((e, ea, s) => {
    if (ea.net) edgeReveal.set(e, (reveal.get(s) ?? 0) + 120)
  })
  const base = maxT + 300
  g.forEachNode((n) => {
    if (!reveal.has(n)) reveal.set(n, base + Math.random() * 1400)
  })
  return { reveal, edgeReveal, duration: base + 1500 }
}

const GraphView = forwardRef<GraphViewHandle, Props>(function GraphView(props, ref) {
  const container = useRef<HTMLDivElement>(null)
  const sigmaRef = useRef<Sigma<NodeAttrs, EdgeAttrs> | null>(null)
  const propsRef = useRef(props)
  propsRef.current = props
  const st = useRef<ViewState>({
    phase: props.analyzed ? 'done' : 'raw',
    t0: 0,
    reveal: new Map(),
    edgeReveal: new Map(),
    duration: 0,
    selected: null,
    selNbrs: new Set(),
    focus: null,
    focusNet: 0,
    flowActive: null,
    flowDone: new Set(),
    playing: false,
  })
  const raf = useRef<number | null>(null)
  const layout = useRef<FA2Layout | null>(null)

  // ------------------------------------------------------------ создание sigma
  useEffect(() => {
    const g = props.graph
    const s = st.current
    const sigma = new Sigma<NodeAttrs, EdgeAttrs>(g, container.current!, {
      settings: {
        labelRenderedSizeThreshold: 14,
        // Линии при перетаскивании видны; если компьютер не тянет (см. ниже), они начнут скрываться
        hideEdgesOnMove: false,
        hideLabelsOnMove: true,
        minCameraRatio: 0.02,
        maxCameraRatio: 3,
        stagePadding: 20,
      },
      nodeReducer: (node, _data, a) => {
        const now = performance.now() - s.t0
        const revealed = s.phase === 'done' || (s.phase === 'animating' && now >= (s.reveal.get(node) ?? Infinity))
        let color = revealed ? riskColor(a, propsRef.current.levels) : a.kind === 'c' ? C.rawClient : C.rawExternal
        let size = a.size
        let z = 0
        let labelVisibility: 'auto' | 'visible' | 'hidden' = 'hidden'
        if (revealed && a.kind === 'c' && a.risk !== null && a.risk >= propsRef.current.levels.yellow) {
          size = 2.5 + a.risk / 22
          z = 2
        } else if (revealed && a.net) {
          size = a.size + 0.8
          z = 1
        }
        if (s.focus) {
          if (s.focus.has(node)) {
            z = 3
            size += 1.5
            if (a.netRole === 'member') labelVisibility = 'visible'
          } else {
            color = C.fade
            size *= 0.8
            z = 0
          }
        }
        if (s.selected) {
          if (node === s.selected) {
            size = Math.max(size, 6) + 4
            z = 5
            labelVisibility = 'visible'
          } else if (s.selNbrs.has(node)) {
            z = 4
            size = Math.max(size, 3)
          } else if (!s.focus || !s.focus.has(node)) {
            color = C.fade
          }
        }
        return {
          color, size, zIndex: z, labelVisibility,
          label: a.label,
          labelColor: '#f1f3f5',
          labelSize: 13,
          backdropColor: '#1c2b45',
          backdropShadowColor: 'rgba(0,0,0,0.6)',
          highlighted: node === s.selected,
        } as never
      },
      edgeReducer: (edge, _data, a) => {
        const now = performance.now() - s.t0
        const g2 = propsRef.current.graph
        let color = C.rawEdge
        let size = 0.5
        let z = 0
        let visibility: 'visible' | 'hidden' = 'visible'
        if (s.phase !== 'raw') {
          const revealed = s.phase === 'done' || now >= (s.edgeReveal.get(edge) ?? Infinity)
          if (a.net && revealed) {
            color = C.suspEdge
            size = 1.6
            z = 2
          } else if (s.phase === 'animating') {
            // Во время анимации обычные линии не рисуем: это в разы меньше работы для слабых компьютеров
            visibility = 'hidden'
          } else {
            color = C.edge
          }
        }
        if (s.focus) {
          if (a.net === s.focusNet) {
            z = 3
            if (s.flowActive === edge) {
              color = C.flowEdge
              size = 5
              z = 5
            } else if (s.playing) {
              color = s.flowDone.has(edge) ? C.suspEdge : 'rgba(255, 77, 79, 0.25)'
              size = s.flowDone.has(edge) ? 2.2 : 1.2
            } else {
              color = C.suspEdge
              size = 2.2
            }
          } else {
            visibility = 'hidden'
          }
        }
        if (s.selected) {
          const src = g2.source(edge)
          const dst = g2.target(edge)
          if (src === s.selected || dst === s.selected) {
            if (!(a.net && s.phase !== 'raw')) color = C.selEdge
            size = Math.max(size, 1.4)
            z = 4
            visibility = 'visible'
          } else if (!s.focus) {
            visibility = 'hidden'
          }
        }
        return { color, size, zIndex: z, visibility } as never
      },
    })
    sigmaRef.current = sigma

    // Адаптивный режим для слабых компьютеров: следим за частотой кадров при движении карты.
    // Если в среднем выходит меньше ~20 кадров в секунду, линии на время перетаскивания скрываются.
    // На нормальных компьютерах ничего не меняется и линии остаются на месте.
    let lastRender = 0
    const intervals: number[] = []
    sigma.on('afterRender', () => {
      const now = performance.now()
      const dt = now - lastRender
      lastRender = now
      const s2 = st.current
      if (s2.phase !== 'done' || s2.playing || dt > 250) return // анимации сами ограничивают частоту кадров
      intervals.push(dt)
      if (intervals.length > 8) intervals.shift()
      if (intervals.length === 8 && !sigma.getSetting('hideEdgesOnMove')) {
        const avg = intervals.reduce((a, b) => a + b, 0) / intervals.length
        if (avg > 50) sigma.setSetting('hideEdgesOnMove', true)
      }
    })

    sigma.on('clickNode', ({ node }) => propsRef.current.onSelect(node))
    sigma.on('clickStage', () => propsRef.current.onSelect(null))
    sigma.on('enterNode', () => {
      container.current!.style.cursor = 'pointer'
    })
    sigma.on('leaveNode', () => {
      container.current!.style.cursor = 'default'
    })

    // Раскладка: первый раз — несколько секунд, «облако» складывается на глазах
    if (!isLaidOut()) runLayout(5500, true)
    return () => {
      if (raf.current) cancelAnimationFrame(raf.current)
      if (layout.current) propsRef.current.onLayoutState?.(false)
      layout.current?.kill()
      layout.current = null
      sigma.kill()
      sigmaRef.current = null
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [props.graph])

  function runLayout(ms: number, first = false) {
    const g = propsRef.current.graph
    layout.current?.kill()
    const settings = forceAtlas2.inferSettings(g)
    const fa = new FA2Layout(g, {
      settings: { ...settings, gravity: 1.5, scalingRatio: 6, slowDown: 6, barnesHutOptimize: true, barnesHutTheta: 0.8 },
    })
    layout.current = fa
    propsRef.current.onLayoutState?.(true)
    fa.start()
    setTimeout(() => {
      if (layout.current === fa) {
        fa.stop()
        fa.kill()
        layout.current = null
        if (first) markLaidOut()
        propsRef.current.onLayoutState?.(false)
      }
    }, ms)
  }

  // Новые точки после добавления схемы — короткая доводка раскладки
  useEffect(() => {
    if (props.added.length && sigmaRef.current && !hasServerLayout()) runLayout(1800)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [props.added])

  // ------------------------------------------------------------ выбор точки
  useEffect(() => {
    const s = st.current
    const g = props.graph
    s.selected = props.selected && g.hasNode(props.selected) ? props.selected : null
    s.selNbrs = s.selected ? new Set(g.neighbors(s.selected)) : new Set()
    const sigma = sigmaRef.current
    if (!sigma) return
    sigma.refresh()
    if (s.selected) {
      const d = sigma.getNodeDisplayData(s.selected)
      if (d) {
        const cam = sigma.getCamera()
        const ratio = Math.min(cam.getState().ratio, 0.35)
        cam.animate({ x: d.x, y: d.y, ratio }, { duration: 600 })
      }
    }
  }, [props.selected, props.graph])

  // Анимация «Анализа». Перерисовываем не всю карту, а только точки и линии, которые
  // «загорелись» с прошлого кадра (partialGraph), и не чаще ~16 раз в секунду.
  // Полная перерисовка 30 000 объектов в каждом кадре подвешивала слабые компьютеры.
  const lastFrame = useRef(0)
  const queue = useRef<{ nodes: [string, number][]; edges: [string, number][]; ni: number; ei: number }>({
    nodes: [], edges: [], ni: 0, ei: 0,
  })
  function prepareQueue() {
    const s = st.current
    const nodes = [...s.reveal.entries()].sort((a, b) => a[1] - b[1])
    const edges = [...s.edgeReveal.entries()].sort((a, b) => a[1] - b[1])
    queue.current = { nodes, edges, ni: 0, ei: 0 }
  }
  function animate() {
    const sigma = sigmaRef.current
    const s = st.current
    if (!sigma) return
    const now = performance.now()
    if (now - lastFrame.current >= 60) {
      lastFrame.current = now
      const t = now - s.t0
      const q = queue.current
      const nodes: string[] = []
      const edges: string[] = []
      while (q.ni < q.nodes.length && q.nodes[q.ni][1] <= t) nodes.push(q.nodes[q.ni++][0])
      while (q.ei < q.edges.length && q.edges[q.ei][1] <= t) edges.push(q.edges[q.ei++][0])
      if (nodes.length || edges.length) sigma.refresh({ partialGraph: { nodes, edges } })
    }
    if (s.phase === 'animating' && performance.now() - s.t0 < s.duration) {
      raf.current = requestAnimationFrame(animate)
    } else {
      s.phase = 'done'
      sigma.refresh()
      propsRef.current.onAnalysisDone()
    }
  }

  function fitNodes(nodes: string[], duration = 800) {
    const sigma = sigmaRef.current
    if (!sigma || !nodes.length) return
    let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity
    for (const n of nodes) {
      const d = sigma.getNodeDisplayData(n)
      if (!d) continue
      x0 = Math.min(x0, d.x); y0 = Math.min(y0, d.y)
      x1 = Math.max(x1, d.x); y1 = Math.max(y1, d.y)
    }
    if (!Number.isFinite(x0)) return
    const ratio = Math.max(0.04, Math.max(x1 - x0, y1 - y0) * 1.5)
    sigma.getCamera().animate({ x: (x0 + x1) / 2, y: (y0 + y1) / 2, ratio }, { duration })
  }

  useImperativeHandle(ref, () => ({
    runAnalysis() {
      const s = st.current
      const g = propsRef.current.graph
      const r = computeReveal(g)
      Object.assign(s, r, { phase: 'animating', t0: performance.now(), focus: null, focusNet: 0 })
      prepareQueue()
      sigmaRef.current?.refresh() // один полный проход: обычные линии скрываются на время анимации
      sigmaRef.current?.getCamera().animate({ x: 0.5, y: 0.5, ratio: 1 }, { duration: 500 })
      if (raf.current) cancelAnimationFrame(raf.current)
      raf.current = requestAnimationFrame(animate)
    },
    focusNetwork(net: NetworkDetail) {
      const s = st.current
      const g = propsRef.current.graph
      const nodes = [...net.members.map((m) => m.id), ...net.sources, ...net.sinks].filter((n) => g.hasNode(n))
      s.focus = new Set(nodes)
      s.focusNet = g.hasNode(net.members[0]?.id) ? g.getNodeAttribute(net.members[0].id, 'net') : net.id
      s.flowDone = new Set()
      s.flowActive = null
      s.playing = false
      if (s.phase !== 'done') s.phase = 'done'
      sigmaRef.current?.refresh()
      fitNodes(nodes)
    },
    playFlows(flows: Flow[]) {
      const s = st.current
      const g = propsRef.current.graph
      const list = flows.filter((f) => g.hasEdge(edgeKey(f.s, f.d)))
      if (!list.length) return
      if (raf.current) cancelAnimationFrame(raf.current)
      s.playing = true
      s.flowDone = new Set()
      const dt = Math.max(70, Math.min(450, 9000 / list.length))
      const t0 = performance.now()
      let last = -1
      const step = () => {
        const i = Math.floor((performance.now() - t0) / dt)
        if (i !== last) {
          for (let j = Math.max(0, last); j < Math.min(i, list.length); j++) s.flowDone.add(edgeKey(list[j].s, list[j].d))
          last = i
          if (i < list.length) {
            s.flowActive = edgeKey(list[i].s, list[i].d)
            propsRef.current.onFlowStep?.(list[i], i, list.length)
          }
          sigmaRef.current?.refresh()
        }
        if (i < list.length) {
          raf.current = requestAnimationFrame(step)
        } else {
          s.flowActive = null
          s.playing = false
          sigmaRef.current?.refresh()
          propsRef.current.onFlowStep?.(null, list.length, list.length)
        }
      }
      raf.current = requestAnimationFrame(step)
    },
    clearFocus() {
      const s = st.current
      s.focus = null
      s.focusNet = 0
      s.flowActive = null
      s.playing = false
      sigmaRef.current?.refresh()
    },
    resetCamera() {
      sigmaRef.current?.getCamera().animate({ x: 0.5, y: 0.5, ratio: 1, angle: 0 }, { duration: 600 })
    },
  }))

  return <div ref={container} style={{ position: 'absolute', inset: 0, background: C.bg }} />
})

export default GraphView
export const GRAPH_COLORS = C
