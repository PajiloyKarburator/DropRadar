// Экран «Карта связей»: граф, кнопка «Анализ», поиск, карточка счёта, список сетей.

import {
  Autocomplete, Badge, Box, Button, Center, Group, Loader, Paper, ScrollArea, Stack, Text, Title, Tooltip,
} from '@mantine/core'
import { IconFocusCentered, IconPlayerPlay, IconRadar, IconSearch, IconSparkles, IconX } from '@tabler/icons-react'
import { useEffect, useRef, useState } from 'react'
import { api, type Account, type Flow, type NetworkDetail, type NetworkInfo, type SearchItem } from '../api'
import { AccountCard } from '../components/AccountCard'
import GraphView, { type GraphViewHandle } from '../components/GraphView'
import { Term } from '../components/HelpTip'
import { Legend } from '../components/Legend'
import { PageIntro } from '../components/PageIntro'
import { dateTime, money, plural } from '../format'
import { useApp } from '../state'

export function MapPage() {
  const app = useApp()
  const view = useRef<GraphViewHandle>(null)
  const [account, setAccount] = useState<Account | null>(null)
  const [accLoading, setAccLoading] = useState(false)
  const [animating, setAnimating] = useState(false)
  const [layoutRunning, setLayoutRunning] = useState(false)
  const [networks, setNetworks] = useState<NetworkInfo[]>([])
  const [net, setNet] = useState<NetworkDetail | null>(null)
  const [flow, setFlow] = useState<{ f: Flow | null; i: number; total: number } | null>(null)
  const [q, setQ] = useState('')
  const [found, setFound] = useState<SearchItem[]>([])
  const levels = app.stats?.levels ?? { yellow: 30, red: 70 }

  // Список сетей
  useEffect(() => {
    if (app.analyzed) api.networks().then(setNetworks)
  }, [app.analyzed, app.stats?.version])

  // Карточка выбранного счёта
  useEffect(() => {
    if (!app.selected) {
      setAccount(null)
      return
    }
    setAccLoading(true)
    api.account(app.selected).then((a) => setAccount(a)).finally(() => setAccLoading(false))
  }, [app.selected, app.stats?.version])

  // Поиск счёта
  useEffect(() => {
    const t = setTimeout(() => {
      if (q.trim().length >= 2) api.search(q).then(setFound)
      else setFound([])
    }, 200)
    return () => clearTimeout(t)
  }, [q])

  // Запрошенная с другого экрана сеть (кнопка «Показать пример», сценарий)
  useEffect(() => {
    if (!app.graph || app.pendingNetwork === null || layoutRunning) return
    const id = app.pendingNetwork
    app.clearPendingNetwork()
    if (!app.analyzed) app.setAnalyzed(true)
    openNetwork(id, true)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [app.graph, app.pendingNetwork, layoutRunning])

  async function openNetwork(id: number, play = false) {
    const d = id === -1 ? await api.example() : await api.network(id)
    setNet(d)
    app.select(null)
    setTimeout(() => {
      view.current?.focusNetwork(d)
      if (play) setTimeout(() => view.current?.playFlows(d.flows), 1000)
    }, 50)
  }

  function closeNetwork() {
    setNet(null)
    setFlow(null)
    view.current?.clearFocus()
  }

  function runAnalysis() {
    setAnimating(true)
    closeNetwork()
    view.current?.runAnalysis()
  }

  if (!app.graph)
    return (
      <Center h="100%"><Stack align="center"><Loader /><Text c="dimmed">Загружаем граф переводов…</Text></Stack></Center>
    )

  return (
    <Box style={{ display: 'flex', height: '100%' }}>
      <Box style={{ position: 'relative', flex: 1, minWidth: 0 }} id="tour-map">
        <GraphView
          ref={view}
          graph={app.graph}
          analyzed={app.analyzed}
          levels={levels}
          selected={app.selected}
          added={app.added}
          onSelect={(id) => app.select(id)}
          onAnalysisDone={() => { setAnimating(false); app.setAnalyzed(true) }}
          onFlowStep={(f, i, total) => setFlow({ f, i, total })}
          onLayoutState={setLayoutRunning}
        />

        {/* Панель инструментов */}
        <Group style={{ position: 'absolute', top: 12, left: 12, right: 12 }} gap="xs" align="flex-start">
          <Button
            id="tour-analyze" size="md" color="red" leftSection={<IconRadar size={20} />}
            onClick={runAnalysis} loading={animating} disabled={layoutRunning}
          >
            {app.analyzed ? 'Повторить анализ' : 'Анализ'}
          </Button>
          <Button size="md" variant="white" leftSection={<IconSparkles size={18} />} onClick={() => { if (!app.analyzed) app.setAnalyzed(true); openNetwork(-1, true) }} disabled={layoutRunning}>
            Показать пример
          </Button>
          <Autocomplete
            id="tour-search"
            w={260} size="md" placeholder="Найти счёт или имя" leftSection={<IconSearch size={16} />}
            value={q} onChange={setQ}
            data={found.map((f) => ({ value: f.id, label: `${f.name} · ${f.id}${f.risk !== null ? ` · риск ${Math.round(f.risk)}` : ''}` }))}
            onOptionSubmit={(v) => { app.select(v); setQ('') }}
            filter={({ options }) => options}
          />
          <Tooltip label="Показать весь граф">
            <Button size="md" variant="default" onClick={() => { closeNetwork(); app.select(null); view.current?.resetCamera() }}>
              <IconFocusCentered size={18} />
            </Button>
          </Tooltip>
        </Group>

        {layoutRunning && (
          <Paper style={{ position: 'absolute', top: 70, left: 12 }} px="sm" py={6} radius="md" bg="rgba(15,26,48,0.85)">
            <Group gap="xs"><Loader size="xs" color="blue" /><Text size="sm" c="gray.3">Раскладываем граф: связанные счета притягиваются друг к другу…</Text></Group>
          </Paper>
        )}
        {!app.analyzed && !animating && !layoutRunning && (
          <Paper style={{ position: 'absolute', top: 70, left: 12, maxWidth: 420 }} p="sm" radius="md" bg="rgba(15,26,48,0.85)">
            <Text size="sm" c="gray.2">
              Каждая точка — счёт, каждая линия — переводы между людьми за период.
              По одной операции дропа не видно. Нажмите <b>«Анализ»</b>, чтобы система нашла подозрительные цепочки.
            </Text>
          </Paper>
        )}

        <Box style={{ position: 'absolute', left: 12, bottom: 12 }}>
          <Legend analyzed={app.analyzed || animating} levels={levels} />
        </Box>

        {/* Панель выбранной сети */}
        {net && (
          <Paper style={{ position: 'absolute', right: 12, top: 70, width: 340 }} p="md" radius="md" shadow="lg">
            <Group justify="space-between" mb={4}>
              <Title order={5}>Сеть №{net.id}: {net.pattern_title}</Title>
              <Button size="compact-sm" variant="subtle" color="gray" onClick={closeNetwork}><IconX size={16} /></Button>
            </Group>
            <Text size="sm" c="dimmed" mb="xs">{net.description}</Text>
            <Stack gap={2} mb="sm">
              <Text size="sm"><b>{net.n_members}</b> {plural(net.n_members, 'подозрительный счёт', 'подозрительных счёта', 'подозрительных счетов')}</Text>
              <Text size="sm"><b>{net.n_sources}</b> <Term id="source">{plural(net.n_sources, 'источник денег', 'источника денег', 'источников денег')}</Term> → <b>{net.n_sinks}</b> <Term id="sink">{plural(net.n_sinks, 'счёт вывода', 'счёта вывода', 'счетов вывода')}</Term></Text>
              <Text size="sm">Через сеть прошло <b>{money(net.amount_in)}</b></Text>
              <Text size="sm">Период: {dateTime(net.t_min)} — {dateTime(net.t_max)}</Text>
            </Stack>
            <Button fullWidth leftSection={<IconPlayerPlay size={16} />} onClick={() => view.current?.playFlows(net.flows)} mb="xs">
              Показать движение денег
            </Button>
            {flow && flow.f && (
              <Paper p="xs" bg="dark.7" radius="sm">
                <Text size="xs" c="yellow.4" fw={600}>{dateTime(flow.f.t)} · перевод {flow.i + 1} из {flow.total}</Text>
                <Text size="xs" c="gray.3">{flow.f.sn} → {flow.f.dn}: {money(flow.f.a)}</Text>
              </Paper>
            )}
            <Text size="xs" c="dimmed" mt="xs">Нажмите на точку, чтобы открыть карточку счёта.</Text>
          </Paper>
        )}
      </Box>

      {/* Правая панель: карточка счёта или список сетей */}
      <Box w={420} style={{ borderLeft: '1px solid var(--mantine-color-gray-3)', display: 'flex', flexDirection: 'column' }} bg="white">
        <ScrollArea style={{ flex: 1 }} p="md">
          <Stack gap="md">
            {!app.selected && (
              <PageIntro id="map">
                Это карта переводов между людьми за последние полтора месяца. Дропы выдают себя не отдельной
                операцией, а <b>формой связей</b>: деньги приходят от множества незнакомых людей и за минуты уходят дальше.
                Нажмите на любую точку, чтобы узнать, почему система считает счёт подозрительным или обычным.
              </PageIntro>
            )}
            {app.selected ? (
              <AccountCard
                account={account} loading={accLoading}
                onClose={() => app.select(null)}
                onSelect={(id) => app.select(id)}
                onShowNetwork={(id) => openNetwork(id, true)}
              />
            ) : app.analyzed ? (
              <Stack gap="xs" id="tour-networks">
                <Group justify="space-between">
                  <Title order={5}>Найденные <Term id="network">сети</Term></Title>
                  <Badge color="red" variant="light">{networks.length}</Badge>
                </Group>
                {networks.map((n) => (
                  <Paper key={n.id} withBorder p="xs" radius="md" style={{ cursor: 'pointer' }} onClick={() => openNetwork(n.id, true)}
                    bg={net?.id === n.id ? 'red.0' : undefined}>
                    <Group justify="space-between" wrap="nowrap">
                      <Box>
                        <Text size="sm" fw={600}>№{n.id} · {n.pattern_title}</Text>
                        <Text size="xs" c="dimmed">
                          {n.n_members} {plural(n.n_members, 'счёт', 'счёта', 'счетов')} · {n.n_sources} {plural(n.n_sources, 'источник', 'источника', 'источников')} · {money(n.amount_in)}
                        </Text>
                      </Box>
                      <Badge color="red">{Math.round(n.max_risk)}</Badge>
                    </Group>
                  </Paper>
                ))}
              </Stack>
            ) : (
              <Paper withBorder p="md" radius="md">
                <Text size="sm" c="dimmed">
                  Выберите счёт на карте, чтобы увидеть подробности, или нажмите «Анализ», чтобы найти дропперские сети.
                </Text>
              </Paper>
            )}
          </Stack>
        </ScrollArea>
      </Box>
    </Box>
  )
}
