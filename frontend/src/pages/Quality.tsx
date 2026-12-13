// Экран «Качество и эффект»: ползунок порога, метрики на проверочном периоде,
// сравнение с правилами, метрики на IBM AML, калькулятор эффекта в рублях.

import {
  Alert, Box, Card, Code, Group, NumberInput, Paper, SegmentedControl, SimpleGrid, Slider, Stack, Table, Text, ThemeIcon, Title,
} from '@mantine/core'
import { IconAlertTriangle, IconBell, IconCircleCheck, IconInfoCircle, IconNetwork } from '@tabler/icons-react'
import { useEffect, useMemo, useState } from 'react'
import {
  Bar, BarChart, CartesianGrid, LabelList, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { api, type Metrics, type Report } from '../api'
import { Help, Term } from '../components/HelpTip'
import { PageIntro } from '../components/PageIntro'
import { date, money, num, pct, plural } from '../format'

// Категориальные цвета из проверенной палитры (слоты 1 и 2)
const SERIES = { a: '#257de0', b: '#f47230' }
const AXIS = { stroke: '#d0d4da', tick: { fill: '#666666', fontSize: 12 } }

function Big({ icon, color, title, value, hint, help }: { icon: React.ReactNode; color: string; title: string; value: string; hint: string; help?: string }) {
  return (
    <Paper withBorder p="md" radius="md">
      <Group wrap="nowrap" align="flex-start">
        <ThemeIcon size={40} radius="md" variant="light" color={color}>{icon}</ThemeIcon>
        <Box>
          <Text size="sm" c="dimmed">{title}{help && <Help id={help} inline />}</Text>
          <Text fw={800} size="26px" lh={1.15}>{value}</Text>
          <Text size="xs" c="dimmed">{hint}</Text>
        </Box>
      </Group>
    </Paper>
  )
}

function ReportView({ report }: { report: Report }) {
  const [thr, setThr] = useState(50)
  const p = report.curve.find((c) => c.threshold === thr) ?? report.curve[50]
  const rules = report.rules_curve.find((c) => c.threshold === 50) ?? report.rules_curve[50]
  const chart = report.curve.map((c) => ({ threshold: c.threshold, precision: c.precision * 100, recall: c.recall * 100 }))
  const m = report.model_metrics
  const r = report.rules_metrics
  // Случайная проверка: доля дропов среди всех проверенных счетов
  const base = report.test.positives / Math.max(1, report.test.accounts)
  const lift = (prec: number) => (base > 0 ? Math.round(prec / base) : 0)
  const times = (n: number) => `${n} ${plural(n, 'раз', 'раза', 'раз')}`
  const top100 = m.at_k.find((k) => k.k === 100)
  const isIbm = report.dataset.startsWith('IBM')
  const checkDays = Math.max(1, Math.round((Date.parse(report.test.end) - Date.parse(report.test.label_start)) / 86400000))
  const compare = [
    { name: 'Модель (LightGBM)', value: m.pr_auc ?? 0 },
    { name: 'Правила-эталон', value: r.pr_auc ?? 0 },
  ]

  return (
    <Stack gap="lg">
      {isIbm && (
        <Alert color="blue" variant="light" icon={<IconInfoCircle />} title="Независимая проверка на чужих данных">
          <Text size="sm">
            Датасет IBM создан независимо от нас: схемы отмывания там устроены иначе, много межбанковских операций,
            а дропы составляют всего {pct(base, 1)} счетов. Поэтому цифры здесь скромнее, чем на демо-данных, и правильнее
            сравнивать их со случайной проверкой: наугад из 100 счетов дропом оказался бы примерно
            {' '}{(base * 100).toFixed(1).replace('.', ',')}.
          </Text>
        </Alert>
      )}
      <Card withBorder radius="md" p="lg" id="tour-threshold">
        <Group gap={4} mb={4}>
          <Title order={4}>Порог тревоги: {thr}</Title>
          <Help id="threshold" />
        </Group>
        <Text size="sm" c="dimmed" mb="md">
          Счёт отправляется аналитику, если его риск не ниже порога. Сдвиньте ползунок влево — система поймает больше
          дропов, но аналитикам придётся разбирать больше <Term id="false_alarm">ложных тревог</Term>. Вправо — наоборот.
        </Text>
        <Slider
          value={thr} onChange={setThr} min={1} max={99} step={1} size="lg" color="red"
          marks={[{ value: 10, label: '10' }, { value: 30, label: '30' }, { value: 50, label: '50' }, { value: 70, label: '70' }, { value: 90, label: '90' }]}
          mb="xl"
        />
        <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }}>
          <Big icon={<IconBell />} color="blue" title="Тревог для проверки" value={num(p.alerts)}
            hint={`за ${checkDays} ${plural(checkDays, 'день', 'дня', 'дней')} проверки`} help="alert" />
          <Big icon={<IconCircleCheck />} color="green" title="Из них настоящих дропов" value={num(p.tp)}
            hint={`точность ${pct(p.precision)}`} help="precision" />
          <Big icon={<IconAlertTriangle />} color="orange" title="Ложных тревог" value={num(p.fp)}
            hint={`пропущено дропов: ${num(p.fn)}`} help="false_alarm" />
          <Big icon={<IconNetwork />} color="grape" title="Сетей обнаружено" value={`${p.networks_caught} из ${p.networks_total}`}
            hint={`найдено ${pct(p.recall)} дропов`} help="recall" />
        </SimpleGrid>
        <Paper bg="blue.0" p="sm" radius="md" mt="md">
          <Text size="sm">
            <b>Простыми словами:</b> при пороге {thr} из 100 проверок примерно <b>{Math.round(p.precision * 100)}</b> попадают
            в настоящих дропов, а система находит <b>{Math.round(p.recall * 100)} %</b> всех дропов.
            {' '}Для сравнения, правила-эталон при своих настройках дают точность {pct(rules.precision)} и полноту {pct(rules.recall)}.
          </Text>
        </Paper>
        <Paper bg="green.0" p="sm" radius="md" mt="xs">
          <Text size="sm">
            <b>По сравнению со случайной проверкой:</b> наугад дропом оказывается {pct(base, 1)} счетов, а среди тревог
            при пороге {thr} — {pct(p.precision)}, то есть в <b>{times(lift(p.precision))}</b> чаще.
            {top100 && <> Среди 100 самых подозрительных счетов дропов {pct(top100.precision)} — в <b>{times(lift(top100.precision))}</b> больше, чем наугад.</>}
          </Text>
        </Paper>
      </Card>

      <SimpleGrid cols={{ base: 1, md: 2 }}>
        <Card withBorder radius="md" p="lg">
          <Group gap={4}><Title order={5}>Точность и полнота при разных порогах</Title><Help text="Синяя линия — какая доля тревог настоящие (точность). Оранжевая — какая доля дропов найдена (полнота). Вертикальная линия — выбранный порог." /></Group>
          <Box h={280} mt="sm">
            <ResponsiveContainer>
              <LineChart data={chart} margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
                <CartesianGrid stroke="#eef0f3" vertical={false} />
                <XAxis dataKey="threshold" {...AXIS} label={{ value: 'порог', position: 'insideBottomRight', offset: -4, fill: '#666', fontSize: 12 }} />
                <YAxis domain={[0, 100]} unit=" %" width={52} {...AXIS} />
                <Tooltip formatter={(v) => `${Number(v).toFixed(0)} %`} labelFormatter={(l) => `Порог ${l}`} />
                <Legend />
                <ReferenceLine x={thr} stroke="#191919" strokeDasharray="4 4" />
                <Line type="monotone" dataKey="precision" name="Точность" stroke={SERIES.a} strokeWidth={2} dot={false} activeDot={{ r: 5 }} isAnimationActive={false} />
                <Line type="monotone" dataKey="recall" name="Полнота" stroke={SERIES.b} strokeWidth={2} dot={false} activeDot={{ r: 5 }} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          </Box>
        </Card>
        <Card withBorder radius="md" p="lg">
          <Group gap={4}><Title order={5}>Модель против правил-эталона</Title><Help id="pr_auc" /></Group>
          <Text size="sm" c="dimmed">Общая оценка качества <Term id="pr_auc">PR-AUC</Term>: чем ближе к 1, тем лучше.</Text>
          <Box h={180} mt="sm">
            <ResponsiveContainer>
              <BarChart data={compare} layout="vertical" margin={{ top: 4, right: 48, bottom: 4, left: 8 }}>
                <XAxis type="number" domain={[0, 1]} {...AXIS} />
                <YAxis type="category" dataKey="name" width={140} {...AXIS} />
                <Tooltip formatter={(v) => Number(v).toFixed(3)} cursor={{ fill: '#f1f3f5' }} />
                <Bar dataKey="value" name="PR-AUC" fill={SERIES.a} radius={[0, 4, 4, 0]} barSize={28} isAnimationActive={false}>
                  <LabelList dataKey="value" position="right" formatter={(v) => Number(v).toFixed(2)} fill="#191919" fontSize={13} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </Box>
          <Table fz="sm" mt="xs">
            <Table.Thead><Table.Tr><Table.Th /><Table.Th>Модель</Table.Th><Table.Th>Правила</Table.Th></Table.Tr></Table.Thead>
            <Table.Tbody>
              {m.at_k.map((k, i) => (
                <Table.Tr key={k.k}>
                  <Table.Td>Точность среди {k.k} самых подозрительных</Table.Td>
                  <Table.Td>{pct(k.precision)}</Table.Td>
                  <Table.Td>{pct(r.at_k[i]?.precision)}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Card>
      </SimpleGrid>

      <Text size="xs" c="dimmed">
        Проверка честная: модель обучена на раннем периоде ({date(report.train.start)} — {date(report.train.end)},
        {' '}{report.train.positives} дропов), а проверяется на позднем ({date(report.test.label_start)} — {date(report.test.end)},
        {' '}{num(report.test.accounts)} счетов, {report.test.positives} дропов). Признаки считаются только по прошлому.
      </Text>
      <Calculator tp={p.tp} alerts={p.alerts} checked={report.test.accounts} />
    </Stack>
  )
}

function Calculator({ tp, alerts, checked }: { tp: number; alerts: number; checked: number }) {
  const [avgTheft, setAvgTheft] = useState<number>(150000)
  const [checkCost, setCheckCost] = useState<number>(1500)
  const [clients, setClients] = useState<number>(1_000_000)
  const [share, setShare] = useState<number>(50)
  const scale = clients / Math.max(1, checked)
  const prevented = tp * scale * (share / 100)
  const saved = prevented * avgTheft
  const cost = alerts * scale * checkCost
  const effect = saved - cost
  return (
    <Card withBorder radius="md" p="lg" id="tour-calc">
      <Title order={4} mb={4}>Калькулятор эффекта в рублях (за месяц)</Title>
      <Text size="sm" c="dimmed" mb="md">
        Эффект = средняя сумма хищения × число предотвращённых случаев − стоимость проверки всех тревог.
        Числа из демо-данных масштабируются на размер вашего банка. Меняйте допущения — результат пересчитается.
      </Text>
      <SimpleGrid cols={{ base: 1, sm: 2, lg: 4 }} mb="md">
        <NumberInput label="Клиентов в банке" value={clients} onChange={(v) => setClients(Number(v) || 0)} thousandSeparator=" " min={1000} step={100000} />
        <NumberInput label="Средняя сумма через одного дропа, ₽" value={avgTheft} onChange={(v) => setAvgTheft(Number(v) || 0)} thousandSeparator=" " min={0} step={10000} />
        <NumberInput label="Стоимость проверки одной тревоги, ₽" value={checkCost} onChange={(v) => setCheckCost(Number(v) || 0)} thousandSeparator=" " min={0} step={100} />
        <NumberInput label="Сколько хищений удаётся остановить, %" value={share} onChange={(v) => setShare(Number(v) || 0)} min={0} max={100} suffix=" %" />
      </SimpleGrid>
      <SimpleGrid cols={{ base: 1, sm: 3 }}>
        <Paper bg="green.0" p="md" radius="md">
          <Text size="sm" c="dimmed">Сохранено денег клиентов</Text>
          <Text fw={800} size="xl">{money(saved)}</Text>
          <Text size="xs" c="dimmed">≈ {num(prevented)} остановленных дропов</Text>
        </Paper>
        <Paper bg="orange.0" p="md" radius="md">
          <Text size="sm" c="dimmed">Затраты на проверки</Text>
          <Text fw={800} size="xl">{money(cost)}</Text>
          <Text size="xs" c="dimmed">≈ {num(alerts * scale)} тревог</Text>
        </Paper>
        <Paper bg={effect >= 0 ? 'blue.0' : 'red.0'} p="md" radius="md">
          <Text size="sm" c="dimmed">Итоговый эффект</Text>
          <Text fw={800} size="xl" c={effect >= 0 ? 'blue.8' : 'red.8'}>{money(effect)}</Text>
          <Text size="xs" c="dimmed">в месяц при текущем пороге</Text>
        </Paper>
      </SimpleGrid>
    </Card>
  )
}

export function Quality() {
  const [metrics, setMetrics] = useState<Metrics | null>(null)
  const [src, setSrc] = useState<'demo' | 'ibm'>('demo')
  useEffect(() => {
    api.metrics().then(setMetrics)
  }, [])
  const report = useMemo(() => (metrics ? metrics[src] : null), [metrics, src])

  return (
    <Box p="xl" maw={1200} mx="auto">
      <Stack gap="lg">
        <Group justify="space-between">
          <Title order={2}>Качество и эффект</Title>
          <SegmentedControl value={src} onChange={(v) => setSrc(v as 'demo' | 'ibm')}
            data={[{ value: 'demo', label: 'Демо-данные' }, { value: 'ibm', label: 'IBM AML (открытый датасет)' }]} />
        </Group>
        <PageIntro id="quality">
          Здесь видно, насколько хорошо работает система и чего стоит её внедрение. Главный компромисс любой системы
          поиска мошенников — между пойманными дропами и ложными тревогами: ползунок порога показывает его наглядно.
          Метрики посчитаны на периоде, которого модель при обучении не видела.
        </PageIntro>
        {!metrics ? null : report ? (
          <ReportView report={report} />
        ) : (
          <Alert color="gray" icon={<IconInfoCircle />} title="Метрики на IBM AML ещё не посчитаны">
            <Text size="sm">
              Скачайте с Kaggle датасет «IBM Transactions for Anti Money Laundering» (файлы <Code>HI-Small_Trans.csv</Code> и
              {' '}<Code>HI-Small_Patterns.txt</Code>) в папку <Code>data/raw/</Code> и выполните команду
              {' '}<Code>python -m dropradar ibm</Code>. После перезапуска приложения метрики появятся здесь.
            </Text>
          </Alert>
        )}
      </Stack>
    </Box>
  )
}
