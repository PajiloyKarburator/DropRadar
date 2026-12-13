// Экран «Сценарий»: добавить в данные новую мошенническую схему и посмотреть, найдёт ли её система.

import { Alert, Badge, Box, Button, Card, Group, Loader, Paper, SimpleGrid, Stack, Text, ThemeIcon, Title } from '@mantine/core'
import { IconAlertCircle, IconCircleCheck, IconMap2, IconPlus, IconRefresh } from '@tabler/icons-react'
import { useEffect, useState } from 'react'
import { api, type InjectResult, type Pattern } from '../api'
import { PageIntro } from '../components/PageIntro'
import { plural } from '../format'
import { useApp } from '../state'

// Мини-схема для каждой схемы: кто кому переводит
const DIAGRAMS: Record<string, string> = {
  fan_in: '👤👤👤👤 → 🔴 → 🏦',
  fan_out: '👤 → 🔴 → 🏦🏦🏦🏦',
  chain: '👤 → 🔴 → 🔴 → 🔴 → 🏦',
  multilevel: '👤👤 → 🔴🔴🔴 → 🔴 → 🏦',
  dormant: '💤 … 👤👤👤 → 🔴 → 🏦',
  camouflage: '💼🛒 + 👤👤 → 🔴 → 🏦',
}

// Пояснения, если система нашла схему не полностью или не нашла вовсе
const MISS_HINTS: Record<string, string> = {
  fan_in: 'Если жертв было мало, а деньги лежали на счёте несколько часов, сборщик похож на обычного продавца с сайта объявлений.',
  fan_out: 'Один крупный перевод и быстрая раздача похожи на перевод денег между своими счетами.',
  chain: 'Последние звенья цепочки получают деньги не от жертв, а от других дропов, поэтому выглядят спокойнее. Найдя одно звено, аналитик проходит по цепочке на карте.',
  multilevel: 'Дропы второго уровня получают деньги от немногих отправителей. Их выдаёт связь с подозрительными счетами первого уровня.',
  dormant: 'Если после пробуждения было мало операций, сигнал получается слабым.',
  camouflage:
    'Это самый трудный случай: дроп живёт обычной жизнью, получает зарплату и делает покупки, а чужие деньги выводит через несколько часов. ' +
    'По одним переводам такого человека почти не отличить от обычного клиента. В банке его помогают поймать другие источники: ' +
    'смена устройства, вход из необычного места, жалобы пострадавших.',
}

export function Scenario() {
  const app = useApp()
  const [patterns, setPatterns] = useState<Pattern[]>([])
  const [busy, setBusy] = useState<string | null>(null)
  const [results, setResults] = useState<InjectResult[]>([])
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    api.patterns().then(setPatterns)
  }, [])

  async function inject(p: string) {
    setBusy(p)
    setError(null)
    try {
      const r = await api.inject(p)
      setResults((x) => [r, ...x])
      await app.reloadStats()
    } catch (e) {
      setError(String(e))
    } finally {
      setBusy(null)
    }
  }

  async function reset() {
    setBusy('reset')
    await api.reset()
    setResults([])
    await app.reloadStats()
    setBusy(null)
  }

  return (
    <Box p="xl" maw={1200} mx="auto">
      <Stack gap="lg">
        <Group justify="space-between">
          <Title order={2}>Сценарий: добавить мошенническую сеть</Title>
          <Button variant="default" leftSection={<IconRefresh size={16} />} onClick={reset} loading={busy === 'reset'}
            disabled={!app.stats?.injected && !results.length}>
            Вернуть исходные данные
          </Button>
        </Group>
        <PageIntro id="scenario">
          Выберите схему отмывания — генератор добавит в данные новых дропов, их жертв и счета вывода, будто это произошло
          в последние дни. Модель при этом не переобучается: она видит эту сеть впервые. Система пересчитает признаки
          (несколько секунд) и покажет, нашла ли она новую сеть.
        </PageIntro>
        {error && <Alert color="red" icon={<IconAlertCircle />}>{error}</Alert>}

        {results.length > 0 && (
          <Stack gap="xs">
            {results.map((r, i) => {
              const ok = r.caught > 0
              const full = r.caught === r.total
              return (
                <Paper key={i} withBorder p="md" radius="md" bg={ok ? 'green.0' : 'yellow.0'}>
                  <Group justify="space-between" wrap="nowrap">
                    <Group wrap="nowrap">
                      <ThemeIcon size="lg" radius="xl" color={ok ? 'green' : 'yellow'}>
                        {ok ? <IconCircleCheck /> : <IconAlertCircle />}
                      </ThemeIcon>
                      <Box>
                        <Text fw={600}>
                          {r.title}: {ok
                            ? `система нашла ${r.caught} из ${r.total} ${plural(r.total, 'дропа', 'дропов', 'дропов')}`
                            : 'система не распознала схему'}
                        </Text>
                        <Text size="sm" c="dimmed">
                          Добавлено {r.transactions} {plural(r.transactions, 'перевод', 'перевода', 'переводов')}.
                          {' '}Риск новых счетов: {r.drops.map((d) => Math.round(d.risk)).join(', ')}.
                          {!ok && r.drops.some((d) => d.risk >= 30) && ' Порог тревоги не пройден, но счёт попал в жёлтую зону «требует внимания».'}
                          {r.networks.length > 0 && !ok && ' Сеть всё же видна на карте: в неё попали связанные с дропом счета.'}
                        </Text>
                        {!full && MISS_HINTS[r.pattern] && (
                          <Text size="sm" mt={4}>
                            <b>{ok ? 'Почему найдены не все: ' : 'Почему не нашла: '}</b>{MISS_HINTS[r.pattern]}
                          </Text>
                        )}
                      </Box>
                    </Group>
                    {r.networks.length > 0 && (
                      <Button leftSection={<IconMap2 size={16} />} onClick={() => app.showNetwork(r.networks[0])}>
                        Показать на карте
                      </Button>
                    )}
                  </Group>
                </Paper>
              )
            })}
          </Stack>
        )}

        <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }} id="tour-patterns">
          {patterns.map((p) => (
            <Card key={p.id} withBorder radius="md" p="lg">
              <Stack gap="sm" h="100%">
                <Group justify="space-between">
                  <Title order={4}>{p.title}</Title>
                  {p.id === 'camouflage' && <Badge color="yellow" variant="light">сложная</Badge>}
                </Group>
                <Paper bg="gray.0" p="sm" radius="sm"><Text ta="center" size="xl">{DIAGRAMS[p.id]}</Text></Paper>
                <Text size="sm" c="dimmed" style={{ flex: 1 }}>{p.description}</Text>
                <Button leftSection={busy === p.id ? <Loader size="xs" color="white" /> : <IconPlus size={16} />}
                  onClick={() => inject(p.id)} disabled={!!busy} color="red" variant={busy === p.id ? 'filled' : 'light'}>
                  {busy === p.id ? 'Пересчитываем…' : 'Добавить в данные'}
                </Button>
              </Stack>
            </Card>
          ))}
        </SimpleGrid>
        <Text size="xs" c="dimmed">🔴 — дроп, 👤 — пострадавший, 🏦 — счёт для вывода в другом банке, 💤 — долгий простой, 💼🛒 — обычная жизнь: зарплата и покупки.</Text>
      </Stack>
    </Box>
  )
}
