// Числа, деньги и даты в привычном русском формате.

const nf = new Intl.NumberFormat('ru-RU')

export function num(x: number | null | undefined): string {
  if (x === null || x === undefined || Number.isNaN(x)) return '—'
  return nf.format(Math.round(x))
}

/** 1 234 567 → «1,2 млн ₽» */
export function money(x: number | null | undefined): string {
  if (x === null || x === undefined || Number.isNaN(x)) return '—'
  const a = Math.abs(x)
  if (a >= 1e9) return `${(x / 1e9).toFixed(1).replace('.', ',')} млрд ₽`
  if (a >= 1e6) return `${(x / 1e6).toFixed(1).replace('.', ',')} млн ₽`
  if (a >= 1e4) return `${nf.format(Math.round(x / 1e3))} тыс. ₽`
  return `${nf.format(Math.round(x))} ₽`
}

export function pct(x: number | null | undefined, digits = 0): string {
  if (x === null || x === undefined || Number.isNaN(x)) return '—'
  return `${(x * 100).toFixed(digits).replace('.', ',')} %`
}

export function dateTime(s: string): string {
  const d = new Date(s)
  return d.toLocaleString('ru-RU', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' })
}

export function date(s: string): string {
  return new Date(s).toLocaleDateString('ru-RU', { day: 'numeric', month: 'long' })
}

export function plural(n: number, one: string, few: string, many: string): string {
  const a = Math.abs(Math.trunc(n))
  if (a % 10 === 1 && a % 100 !== 11) return one
  if (a % 10 >= 2 && a % 10 <= 4 && !(a % 100 >= 12 && a % 100 <= 14)) return few
  return many
}

export const LEVEL_COLORS = {
  green: '#2f9e44',
  yellow: '#f59f00',
  red: '#e03131',
  none: '#868e96',
} as const

export const LEVEL_TITLES = {
  green: 'Обычный счёт',
  yellow: 'Требует внимания',
  red: 'Вероятный дроппер',
  none: 'Не оценивается',
} as const

export function levelOf(risk: number | null, levels = { yellow: 30, red: 70 }): keyof typeof LEVEL_COLORS {
  if (risk === null || risk === undefined) return 'none'
  if (risk >= levels.red) return 'red'
  if (risk >= levels.yellow) return 'yellow'
  return 'green'
}
