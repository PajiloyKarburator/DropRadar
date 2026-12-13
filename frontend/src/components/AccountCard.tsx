// Карточка счёта: оценка риска, причины простыми словами, ключевые цифры, операции, соседи.

import {
  Badge, Box, Button, Center, CloseButton, Divider, Group, Loader, Paper, RingProgress, ScrollArea,
  SimpleGrid, Stack, Table, Tabs, Text, ThemeIcon, Tooltip,
} from '@mantine/core'
import { IconAlertTriangle, IconArrowDownLeft, IconArrowUpRight, IconCircleCheck, IconNetwork } from '@tabler/icons-react'
import type { Account } from '../api'
import { LEVEL_COLORS, LEVEL_TITLES, dateTime, money, num, pct, plural } from '../format'
import { Help } from './HelpTip'

function metricValue(feature: string, v: number | null): string {
  if (v === null) return '—'
  if (feature.endsWith('_sum')) return money(v)
  if (feature === 'hold_median_min') {
    if (v < 60) return `${Math.round(v)} мин`
    if (v < 2880) return `${Math.round(v / 60)} ч`
    return `${Math.round(v / 1440)} дн`
  }
  if (feature.startsWith('out_within') || feature.endsWith('_share') || feature === 'g_clustering') return pct(v)
  return num(v)
}

const ROLE_TITLES: Record<string, string> = {
  member: 'участник сети',
  source: 'источник денег сети',
  sink: 'счёт вывода сети',
}

export function AccountCard({
  account, loading, onClose, onSelect, onShowNetwork,
}: {
  account: Account | null
  loading: boolean
  onClose: () => void
  onSelect: (id: string) => void
  onShowNetwork: (id: number) => void
}) {
  if (loading && !account)
    return (
      <Center h={200}><Loader /></Center>
    )
  if (!account) return null
  const a = account
  const color = LEVEL_COLORS[a.level]
  return (
    <Stack gap="sm" id="tour-card">
      <Group justify="space-between" align="flex-start" wrap="nowrap">
        <Box>
          <Text fw={700} size="lg">{a.name}</Text>
          <Text size="xs" c="dimmed">
            {a.kind === 'client' ? 'Клиент банка' : 'Счёт в другом банке'} · {a.id}
            {a.opened && a.kind === 'client' ? ` · открыт ${new Date(a.opened).toLocaleDateString('ru-RU')}` : ''}
          </Text>
        </Box>
        <CloseButton onClick={onClose} aria-label="Закрыть карточку" />
      </Group>

      {a.scored ? (
        <Paper withBorder p="sm" radius="md">
          <Group wrap="nowrap" gap="md">
            <RingProgress
              size={96} thickness={10} roundCaps
              sections={[{ value: a.risk ?? 0, color }]}
              label={<Text ta="center" fw={800} size="xl" c={color}>{Math.round(a.risk ?? 0)}</Text>}
            />
            <Stack gap={4} style={{ flex: 1 }}>
              <Group gap={4}>
                <Text size="xs" c="dimmed">Оценка риска из 100</Text>
                <Help id="risk" />
              </Group>
              <Badge color={a.level === 'red' ? 'red' : a.level === 'yellow' ? 'yellow' : 'green'} size="lg" variant="light">
                {LEVEL_TITLES[a.level]}
              </Badge>
              {a.headline && <Text fw={600} size="sm">{a.headline}</Text>}
            </Stack>
          </Group>
        </Paper>
      ) : (
        <Paper withBorder p="sm" radius="md">
          <Text size="sm">
            Это счёт в другом банке. Мы видим только переводы между ним и нашими клиентами, поэтому риск не оцениваем.
          </Text>
        </Paper>
      )}

      {a.network > 0 && (
        <Button
          leftSection={<IconNetwork size={18} />} color="red" variant="light"
          onClick={() => onShowNetwork(a.network)}
        >
          Показать сеть №{a.network} ({ROLE_TITLES[a.network_role] ?? 'связан с сетью'})
        </Button>
      )}

      <Tabs defaultValue="why" keepMounted={false}>
        <Tabs.List grow>
          <Tabs.Tab value="why">Почему</Tabs.Tab>
          <Tabs.Tab value="ops">Операции ({a.operations_total})</Tabs.Tab>
          <Tabs.Tab value="nbrs">Связи ({a.neighbors.length})</Tabs.Tab>
        </Tabs.List>

        <Tabs.Panel value="why" pt="sm">
          <Stack gap="xs">
            {a.scored && a.level !== 'green' && a.reasons.length > 0 && (
              <>
                <Text fw={600} size="sm">Что насторожило систему</Text>
                {a.reasons.map((r) => (
                  <Group key={r.feature} gap="xs" wrap="nowrap" align="flex-start">
                    <ThemeIcon color="red" variant="light" size="sm" radius="xl"><IconAlertTriangle size={14} /></ThemeIcon>
                    <Text size="sm">{r.text}</Text>
                  </Group>
                ))}
              </>
            )}
            {a.scored && a.counter_reasons.length > 0 && (
              <>
                <Text fw={600} size="sm" mt={4}>
                  {a.level === 'green' ? 'Почему счёт выглядит обычным' : 'Что говорит в пользу клиента'}
                </Text>
                {a.counter_reasons.map((r) => (
                  <Group key={r.feature} gap="xs" wrap="nowrap" align="flex-start">
                    <ThemeIcon color="green" variant="light" size="sm" radius="xl"><IconCircleCheck size={14} /></ThemeIcon>
                    <Text size="sm">{r.text}</Text>
                  </Group>
                ))}
              </>
            )}
            {a.scored && (
              <>
                <Divider my={4} label="Ключевые цифры за период" labelPosition="left" />
                <SimpleGrid cols={2} spacing={6} verticalSpacing={6}>
                  {a.metrics.map((m) => (
                    <Paper key={m.feature} p={6} radius="sm" bg="gray.0">
                      <Text size="xs" c="dimmed" lineClamp={1}>{m.title}</Text>
                      <Text size="sm" fw={600}>{metricValue(m.feature, m.value)}</Text>
                    </Paper>
                  ))}
                </SimpleGrid>
              </>
            )}
            <Tooltip label="В настоящем банке этой метки нет. В демо-данных она известна генератору, чтобы можно было проверить систему." multiline w={280}>
              <Text size="xs" c="dimmed" mt={4}>
                Проверка по демо-данным: {a.truth.is_drop ? `это дроп (${a.truth.role})` : 'это не дроп'}
              </Text>
            </Tooltip>
          </Stack>
        </Tabs.Panel>

        <Tabs.Panel value="ops" pt="sm">
          <ScrollArea h={360}>
            <Table striped highlightOnHover fz="xs" verticalSpacing={4}>
              <Table.Thead>
                <Table.Tr><Table.Th>Когда</Table.Th><Table.Th>Кто / кому</Table.Th><Table.Th ta="right">Сумма</Table.Th></Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {a.operations.map((o, i) => (
                  <Table.Tr key={i} style={{ cursor: o.cp_kind === 'client' || o.cp_kind === 'external' ? 'pointer' : undefined }}
                    onClick={() => (o.cp_kind === 'client' || o.cp_kind === 'external') && onSelect(o.cp)}>
                    <Table.Td style={{ whiteSpace: 'nowrap' }}>{dateTime(o.t)}</Table.Td>
                    <Table.Td>
                      <Group gap={4} wrap="nowrap">
                        {o.dir === 'in'
                          ? <IconArrowDownLeft size={14} color="#2f9e44" />
                          : <IconArrowUpRight size={14} color="#e03131" />}
                        <Text size="xs" lineClamp={1} c={o.cp_risk !== null && o.cp_risk >= 70 ? 'red' : undefined}>{o.cp_name}</Text>
                      </Group>
                    </Table.Td>
                    <Table.Td ta="right" style={{ whiteSpace: 'nowrap' }} c={o.dir === 'in' ? 'green.8' : undefined}>
                      {o.dir === 'in' ? '+' : '−'}{money(o.amount)}
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
            {a.operations_total > a.operations.length && (
              <Text size="xs" c="dimmed" ta="center" mt="xs">Показаны последние {a.operations.length} из {a.operations_total}</Text>
            )}
          </ScrollArea>
        </Tabs.Panel>

        <Tabs.Panel value="nbrs" pt="sm">
          <ScrollArea h={360}>
            <Stack gap={4}>
              {a.neighbors.length === 0 && <Text size="sm" c="dimmed">Переводов людям нет.</Text>}
              {a.neighbors.map((n) => (
                <Paper key={n.id} p={6} withBorder radius="sm" style={{ cursor: 'pointer' }} onClick={() => onSelect(n.id)}>
                  <Group justify="space-between" wrap="nowrap">
                    <Box>
                      <Text size="sm" fw={500}>{n.name}</Text>
                      <Text size="xs" c="dimmed">
                        {n.n} {plural(n.n, 'перевод', 'перевода', 'переводов')}
                        {n.sum_in > 0 && ` · получено ${money(n.sum_in)}`}
                        {n.sum_out > 0 && ` · отправлено ${money(n.sum_out)}`}
                      </Text>
                    </Box>
                    {n.risk !== null && (
                      <Badge color={n.risk >= 70 ? 'red' : n.risk >= 30 ? 'yellow' : 'green'} variant="light">{Math.round(n.risk)}</Badge>
                    )}
                  </Group>
                </Paper>
              ))}
            </Stack>
          </ScrollArea>
        </Tabs.Panel>
      </Tabs>
    </Stack>
  )
}
