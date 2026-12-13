// Общее состояние приложения: текущий экран, сводка, граф, выбранный счёт, запрошенная сеть.

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, type Stats } from './api'
import { graphVersion, getGraph, syncGraph, type FlowGraph } from './graphStore'

export type Page = 'overview' | 'map' | 'scenario' | 'quality' | 'help'
const PAGES: Page[] = ['overview', 'map', 'scenario', 'quality', 'help']

interface AppState {
  page: Page
  go: (p: Page) => void
  stats: Stats | null
  error: string | null
  reloadStats: () => Promise<Stats | null>
  graph: FlowGraph | null
  added: string[]
  graphLoading: boolean
  analyzed: boolean
  setAnalyzed: (v: boolean) => void
  selected: string | null
  select: (id: string | null) => void
  pendingNetwork: number | null
  showNetwork: (id: number) => void
  clearPendingNetwork: () => void
}

const Ctx = createContext<AppState | null>(null)

function pageFromHash(): Page {
  const h = window.location.hash.replace('#/', '').replace('#', '') as Page
  return PAGES.includes(h) ? h : 'overview'
}

export function AppProvider({ children }: { children: ReactNode }) {
  const [page, setPage] = useState<Page>(pageFromHash)
  const [stats, setStats] = useState<Stats | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [graph, setGraph] = useState<FlowGraph | null>(getGraph())
  const [added, setAdded] = useState<string[]>([])
  const [graphLoading, setGraphLoading] = useState(false)
  const [analyzed, setAnalyzed] = useState(() => sessionStorage.getItem('analyzed') === '1')
  const [selected, setSelected] = useState<string | null>(null)
  const [pendingNetwork, setPendingNetwork] = useState<number | null>(null)

  useEffect(() => {
    const onHash = () => setPage(pageFromHash())
    window.addEventListener('hashchange', onHash)
    return () => window.removeEventListener('hashchange', onHash)
  }, [])

  const go = useCallback((p: Page) => {
    window.location.hash = `#/${p}`
    setPage(p)
  }, [])

  const reloadStats = useCallback(async () => {
    try {
      const s = await api.stats()
      setStats(s)
      setError(null)
      return s
    } catch (e) {
      setError(String(e))
      return null
    }
  }, [])

  useEffect(() => {
    reloadStats()
  }, [reloadStats])

  // Граф загружается заново, когда данные на сервере поменялись (добавлена схема или сброс)
  useEffect(() => {
    if (!stats || stats.version === graphVersion()) return
    setGraphLoading(true)
    api.graph().then((d) => {
      const { graph: g, added: a } = syncGraph(d)
      setGraph(g)
      setAdded(a)
      setGraphLoading(false)
    }).catch((e) => {
      setError(String(e))
      setGraphLoading(false)
    })
  }, [stats])

  const setAnalyzedP = useCallback((v: boolean) => {
    sessionStorage.setItem('analyzed', v ? '1' : '0')
    setAnalyzed(v)
  }, [])

  const showNetwork = useCallback((id: number) => {
    setPendingNetwork(id)
    setSelected(null)
    go('map')
  }, [go])

  const value = useMemo<AppState>(() => ({
    page, go, stats, error, reloadStats, graph, added, graphLoading,
    analyzed, setAnalyzed: setAnalyzedP,
    selected, select: setSelected,
    pendingNetwork, showNetwork, clearPendingNetwork: () => setPendingNetwork(null),
  }), [page, go, stats, error, reloadStats, graph, added, graphLoading, analyzed, setAnalyzedP, selected, pendingNetwork, showNetwork])

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export function useApp(): AppState {
  const c = useContext(Ctx)
  if (!c) throw new Error('useApp вне AppProvider')
  return c
}
