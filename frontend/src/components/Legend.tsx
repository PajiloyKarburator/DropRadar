// Легенда цветов карты — всегда на виду.

import { Group, Paper, Stack, Text } from '@mantine/core'
import { GRAPH_COLORS as C } from './GraphView'

function Dot({ color, size = 10 }: { color: string; size?: number }) {
  return <span style={{ display: 'inline-block', width: size, height: size, borderRadius: '50%', background: color, flex: 'none' }} />
}

export function Legend({ analyzed, levels }: { analyzed: boolean; levels: { yellow: number; red: number } }) {
  return (
    <Paper id="tour-legend" p="xs" radius="md" style={{ background: 'rgba(15, 26, 48, 0.88)', color: '#e9ecef' }}>
      <Stack gap={4}>
        <Text size="xs" fw={700} c="gray.4">ЛЕГЕНДА</Text>
        {analyzed ? (
          <>
            <Group gap={6}><Dot color={C.green} /><Text size="xs">Обычный счёт (риск до {levels.yellow})</Text></Group>
            <Group gap={6}><Dot color={C.yellow} /><Text size="xs">Требует внимания ({levels.yellow}–{levels.red})</Text></Group>
            <Group gap={6}><Dot color={C.red} size={12} /><Text size="xs">Вероятный дроппер (от {levels.red})</Text></Group>
            <Group gap={6}><Dot color={C.source} /><Text size="xs">Откуда пришли деньги (вероятные жертвы)</Text></Group>
            <Group gap={6}><Dot color={C.sink} /><Text size="xs">Куда выведены деньги</Text></Group>
            <Group gap={6}><Dot color={C.external} /><Text size="xs">Счёт в другом банке</Text></Group>
            <Group gap={6}><span style={{ width: 14, height: 3, background: C.suspEdge, display: 'inline-block' }} /><Text size="xs">Подозрительный перевод</Text></Group>
          </>
        ) : (
          <>
            <Group gap={6}><Dot color={C.rawClient} /><Text size="xs">Клиент банка</Text></Group>
            <Group gap={6}><Dot color={C.rawExternal} /><Text size="xs">Счёт в другом банке</Text></Group>
            <Group gap={6}><span style={{ width: 14, height: 2, background: '#6d83c9', display: 'inline-block' }} /><Text size="xs">Переводы между людьми</Text></Group>
          </>
        )}
      </Stack>
    </Paper>
  )
}
