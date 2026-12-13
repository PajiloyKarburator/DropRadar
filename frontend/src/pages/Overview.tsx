// Экран «Обзор»: что это за система, ключевые цифры, быстрые действия.

import { Badge, Box, Button, Card, Group, Paper, SimpleGrid, Stack, Text, ThemeIcon, Title } from '@mantine/core'
import { IconAlertTriangle, IconCash, IconMap2, IconNetwork, IconSparkles, IconUsers, IconHelp } from '@tabler/icons-react'
import { useEffect, useState } from 'react'
import { api, type TopItem } from '../api'
import { Help, Term } from '../components/HelpTip'
import { PageIntro } from '../components/PageIntro'
import { date, money, num } from '../format'
import { useApp } from '../state'

function StatCard({ icon, color, title, value, hint, help }: { icon: React.ReactNode; color: string; title: string; value: string; hint?: string; help?: string }) {
  return (
    <Card withBorder radius="md" p="md">
      <Group justify="space-between" align="flex-start" wrap="nowrap">
        <Stack gap={2} style={{ minWidth: 0 }}>
          <Text size="sm" c="dimmed">{title}{help && <Help text={help} inline />}</Text>
          <Text fw={800} size="28px" lh={1.1}>{value}</Text>
          {hint && <Text size="xs" c="dimmed">{hint}</Text>}
        </Stack>
        <ThemeIcon size={44} radius="md" variant="light" color={color}>{icon}</ThemeIcon>
      </Group>
    </Card>
  )
}

export function Overview({ onTour }: { onTour: () => void }) {
  const app = useApp()
  const s = app.stats
  const [top, setTop] = useState<TopItem[]>([])
  useEffect(() => {
    api.top(8).then(setTop)
  }, [s?.version])

  return (
    <Box p="xl" maw={1200} mx="auto">
      <Stack gap="lg">
        <Paper radius="lg" p="xl" style={{ background: 'linear-gradient(120deg, #0b1426 0%, #1c2b45 60%, #3b1d2e 100%)', color: 'white' }}>
          <Title order={1} mb="xs">Поиск дропперов по графу переводов</Title>
          <Text size="lg" maw={760} c="gray.3">
            <Term id="dropper">Дропперы</Term> — люди, через чьи карты прогоняют украденные деньги. По одной операции их
            не отличить от обычных клиентов, но в сети переводов они образуют характерные узоры: деньги приходят от многих
            незнакомых людей и почти сразу уходят дальше. DropRadar строит <Term id="graph">граф переводов</Term>, находит
            такие узоры и объясняет каждое решение простыми словами.
          </Text>
          <Group mt="lg">
            <Button id="tour-example" size="lg" color="red" leftSection={<IconSparkles />} onClick={() => app.showNetwork(-1)}>
              Показать пример
            </Button>
            <Button size="lg" variant="white" leftSection={<IconMap2 />} onClick={() => app.go('map')}>Открыть карту</Button>
            <Button size="lg" variant="outline" color="gray.0" leftSection={<IconHelp />} onClick={onTour}>Как пользоваться</Button>
          </Group>
        </Paper>

        <PageIntro id="overview">
          Здесь собраны итоги проверки: сколько клиентов банка проанализировано, сколько среди них вероятных дропперов и
          какую сумму успели прогнать через найденные сети. Данные синтетические: их создал генератор с заложенными
          мошенническими схемами, поэтому можно проверить, правильно ли система их находит.
        </PageIntro>

        <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }} id="tour-stats">
          <StatCard icon={<IconUsers />} color="blue" title="Проверено клиентов" value={num(s?.accounts_checked)}
            hint={s ? `${num(s.transactions)} переводов с ${date(s.period_start)} по ${date(s.period_end)}` : undefined} />
          <StatCard icon={<IconAlertTriangle />} color="red" title="Вероятных дропперов" value={num(s?.red)}
            hint={s ? `ещё ${num(s.yellow)} требуют внимания` : undefined}
            help="Счета с оценкой риска 70 и выше. Именно их стоит проверить в первую очередь." />
          <StatCard icon={<IconNetwork />} color="grape" title="Найдено сетей" value={num(s?.networks)}
            help="Группы подозрительных счетов, связанных переводами. Одиночный дроп со своими жертвами — тоже сеть." />
          <StatCard icon={<IconCash />} color="orange" title="Прошло через сети" value={money(s?.money_at_risk)}
            help="Сумма, поступившая в найденные сети извне — в основном деньги пострадавших." />
        </SimpleGrid>

        <SimpleGrid cols={{ base: 1, md: 2 }}>
          <Card withBorder radius="md" p="lg">
            <Title order={4} mb="sm">Как это работает</Title>
            <Stack gap="sm">
              {[
                ['1', 'Граф переводов', 'Все переводы за период складываются в карту: точки — счета, линии — переводы.'],
                ['2', 'Признаки', 'Для каждого счёта считаются 47 признаков: как быстро уходят деньги, сколько незнакомых отправителей, знакомы ли контрагенты между собой и др.'],
                ['3', 'Модель', 'Градиентный бустинг, обученный на прошлом периоде, ставит каждому счёту оценку риска от 0 до 100.'],
                ['4', 'Сети и объяснения', 'Подозрительные счета объединяются в сети, а по каждому решению система называет 3–5 причин.'],
              ].map(([n, t, d]) => (
                <Group key={n} wrap="nowrap" align="flex-start">
                  <ThemeIcon radius="xl" size="md" color="dark">{n}</ThemeIcon>
                  <Box><Text fw={600} size="sm">{t}</Text><Text size="sm" c="dimmed">{d}</Text></Box>
                </Group>
              ))}
            </Stack>
          </Card>
          <Card withBorder radius="md" p="lg">
            <Group justify="space-between" mb="sm">
              <Title order={4}>Самые подозрительные счета</Title>
              <Help text="Нажмите на строку, чтобы открыть карточку счёта на карте." />
            </Group>
            <Stack gap={6}>
              {top.map((t) => (
                <Paper key={t.id} p="xs" withBorder radius="sm" style={{ cursor: 'pointer' }}
                  onClick={() => { if (!app.analyzed) app.setAnalyzed(true); app.select(t.id); app.go('map') }}>
                  <Group justify="space-between" wrap="nowrap">
                    <Box style={{ minWidth: 0 }}>
                      <Text size="sm" fw={600}>{t.name} <Text span size="xs" c="dimmed">{t.id}</Text></Text>
                      <Text size="xs" c="dimmed" lineClamp={1}>{t.headline ?? 'Подозрительная структура переводов'}</Text>
                    </Box>
                    <Badge color="red" size="lg" miw={48} style={{ flex: 'none' }}>{Math.round(t.risk)}</Badge>
                  </Group>
                </Paper>
              ))}
            </Stack>
          </Card>
        </SimpleGrid>
      </Stack>
    </Box>
  )
}
