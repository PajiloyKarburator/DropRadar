// Обучающий тур: подсвечивает элементы экрана и объясняет, что с ними делать.

import { driver, type DriveStep } from 'driver.js'
import 'driver.js/dist/driver.css'
import type { Page } from './state'

const COMMON: DriveStep[] = [
  {
    popover: {
      title: 'Добро пожаловать в DropRadar',
      description: 'Система ищет дропперов — людей, через чьи карты прогоняют украденные деньги. Тур займёт меньше минуты.',
    },
  },
  { element: '#nav-overview', popover: { title: 'Обзор', description: 'Главные цифры: сколько клиентов проверено, сколько найдено подозрительных счетов и сетей.' } },
  { element: '#nav-map', popover: { title: 'Карта связей', description: 'Тысячи точек-счетов и переводы между ними. Здесь запускается анализ и открываются карточки счетов.' } },
  { element: '#nav-scenario', popover: { title: 'Сценарий', description: 'Добавьте в данные новую мошенническую схему и проверьте, найдёт ли её система.' } },
  { element: '#nav-quality', popover: { title: 'Качество и эффект', description: 'Сколько дропов ловится и сколько ложных тревог придётся разбирать. Плюс калькулятор эффекта в рублях.' } },
]

const BY_PAGE: Partial<Record<Page, DriveStep[]>> = {
  overview: [
    { element: '#tour-stats', popover: { title: 'Итоги проверки', description: 'Наведите на «?», чтобы прочитать, что означает каждая цифра.' } },
    { element: '#tour-example', popover: { title: 'Показать пример', description: 'Самый быстрый способ понять систему: откроется наглядная дропперская сеть и проиграется движение денег.' } },
  ],
  map: [
    { element: '#tour-analyze', popover: { title: 'Кнопка «Анализ»', description: 'Раскрашивает карту по оценке риска: красные цепочки — подозрительные переводы.' } },
    { element: '#tour-map', popover: { title: 'Карта', description: 'Нажмите на красную точку, чтобы узнать, почему счёт подозрителен. Колёсико мыши — масштаб, перетаскивание — сдвиг.' } },
    { element: '#tour-legend', popover: { title: 'Легенда', description: 'Зелёный — обычный счёт, жёлтый — требует внимания, красный — вероятный дроппер.' } },
    { element: '#tour-search', popover: { title: 'Поиск', description: 'Найдите счёт по номеру или имени владельца.' } },
  ],
  quality: [
    { element: '#tour-threshold', popover: { title: 'Порог тревоги', description: 'Двигайте ползунок и смотрите, как меняется число пойманных дропов и ложных тревог.' } },
    { element: '#tour-calc', popover: { title: 'Калькулятор', description: 'Подставьте свои допущения — система посчитает эффект в рублях.' } },
  ],
  scenario: [
    { element: '#tour-patterns', popover: { title: 'Схемы отмывания', description: 'Выберите любую и нажмите «Добавить в данные». Через несколько секунд система покажет, нашла ли она новую сеть.' } },
  ],
}

export function startTour(page: Page) {
  const steps = [
    ...COMMON,
    ...(BY_PAGE[page] ?? []),
    { element: '#tour-help', popover: { title: 'Если что-то непонятно', description: 'Эта кнопка снова запустит тур. Термины с пунктирным подчёркиванием и значки «?» объясняют сложные слова.' } },
  ].filter((s) => !s.element || document.querySelector(s.element as string))
  const d = driver({
    showProgress: true,
    progressText: '{{current}} из {{total}}',
    nextBtnText: 'Далее',
    prevBtnText: 'Назад',
    doneBtnText: 'Готово',
    steps,
  })
  d.drive()
  localStorage.setItem('tour-done', '1')
}
