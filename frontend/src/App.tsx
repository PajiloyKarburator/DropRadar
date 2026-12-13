// Каркас приложения: шапка, навигация по экранам, тур при первом запуске.

import { Alert, AppShell, Box, Button, Center, Group, Loader, NavLink, Stack, Text, Title } from '@mantine/core'
import { IconAlertCircle, IconBook, IconChartBar, IconFlask, IconHelp, IconHome, IconMap2, IconRadar } from '@tabler/icons-react'
import { useEffect } from 'react'
import { HelpPage } from './pages/Help'
import { MapPage } from './pages/MapPage'
import { Overview } from './pages/Overview'
import { Quality } from './pages/Quality'
import { Scenario } from './pages/Scenario'
import { useApp, type Page } from './state'
import { startTour } from './tour'

const NAV: { id: Page; label: string; hint: string; icon: React.ReactNode }[] = [
  { id: 'overview', label: 'Обзор', hint: 'итоги и пример', icon: <IconHome size={20} /> },
  { id: 'map', label: 'Карта связей', hint: 'граф переводов', icon: <IconMap2 size={20} /> },
  { id: 'scenario', label: 'Сценарий', hint: 'добавить сеть', icon: <IconFlask size={20} /> },
  { id: 'quality', label: 'Качество и эффект', hint: 'метрики, порог, рубли', icon: <IconChartBar size={20} /> },
  { id: 'help', label: 'Справка', hint: 'глоссарий и вопросы', icon: <IconBook size={20} /> },
]

export default function App() {
  const app = useApp()

  // Тур при первом запуске — когда данные загрузились
  useEffect(() => {
    if (app.stats && !localStorage.getItem('tour-done')) {
      const t = setTimeout(() => startTour(app.page), 800)
      return () => clearTimeout(t)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [!!app.stats])

  return (
    <AppShell header={{ height: 56 }} navbar={{ width: 230, breakpoint: 0 }} padding={0}>
      <AppShell.Header bg="#0b1426" style={{ borderBottom: 'none' }}>
        <Group h="100%" px="md" justify="space-between">
          <Group gap="xs">
            <IconRadar color="#4dabf7" size={28} />
            <Title order={3} c="white">DropRadar</Title>
            <Text c="gray.5" size="sm" visibleFrom="sm">поиск дропперов по графу переводов</Text>
          </Group>
          <Button id="tour-help" variant="light" color="blue" leftSection={<IconHelp size={18} />} onClick={() => startTour(app.page)}>
            Как пользоваться
          </Button>
        </Group>
      </AppShell.Header>

      <AppShell.Navbar p="xs">
        <Stack gap={4}>
          {NAV.map((n) => (
            <NavLink
              id={`nav-${n.id}`} key={n.id} active={app.page === n.id} label={n.label} description={n.hint}
              leftSection={n.icon} onClick={() => app.go(n.id)} style={{ borderRadius: 8 }} color="red" variant="light"
            />
          ))}
        </Stack>
        {app.stats && (
          <Box mt="auto" p="xs">
            <Text size="xs" c="dimmed">Модель: {app.stats.model_title}</Text>
            <Text size="xs" c="dimmed">Данные: синтетические, {app.stats.accounts_checked.toLocaleString('ru-RU')} клиентов</Text>
            {app.stats.injected > 0 && <Text size="xs" c="red">Добавлено схем: {app.stats.injected}</Text>}
          </Box>
        )}
      </AppShell.Navbar>

      <AppShell.Main style={{ height: '100vh', display: 'flex', flexDirection: 'column' }}>
        <Box style={{ flex: 1, minHeight: 0, overflow: app.page === 'map' ? 'hidden' : 'auto' }}>
          {app.error && !app.stats ? (
            <Center h="100%">
              <Alert color="red" icon={<IconAlertCircle />} title="Сервер не отвечает" maw={520}>
                Не удалось получить данные: {app.error}. Проверьте, что сервер запущен (start.bat / start.sh), и обновите страницу.
              </Alert>
            </Center>
          ) : !app.stats ? (
            <Center h="100%"><Stack align="center"><Loader /><Text c="dimmed">Загружаем данные и модель…</Text></Stack></Center>
          ) : app.page === 'overview' ? (
            <Overview onTour={() => startTour('overview')} />
          ) : app.page === 'map' ? (
            <MapPage />
          ) : app.page === 'scenario' ? (
            <Scenario />
          ) : app.page === 'quality' ? (
            <Quality />
          ) : (
            <HelpPage />
          )}
        </Box>
      </AppShell.Main>
    </AppShell>
  )
}
