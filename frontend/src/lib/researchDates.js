export function calendarDay(value) {
  if (!value) return null
  if (typeof value === 'number') {
    const stamp = new Date(value < 1e11 ? value * 1000 : value)
    return Number.isFinite(stamp.getTime()) ? stamp.toISOString().slice(0, 10) : null
  }
  const day = String(value).slice(0, 10)
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day)) return null
  const stamp = new Date(day)
  return Number.isFinite(stamp.getTime()) && stamp.toISOString().startsWith(day) ? day : null
}

export function dividendGrowth(annual, year = new Date().getFullYear()) {
  const values = new Map(annual.map(row => [Number(row.year), row.total]))
  if (!annual.some(row => Number(row.year) < year - 6)) return null
  for (let offset = 1; offset <= 6; offset++) {
    if (!(values.get(year - offset) > 0)) return null
  }
  return ((values.get(year - 1) / values.get(year - 6)) ** 0.2 - 1) * 100
}

export function exchangeZone(symbol) {
  return /\.(NS|BO)$/i.test(symbol) ? 'Asia/Kolkata' : 'America/New_York'
}

const schedules = {
  us: { zone: 'ET', timeZone: 'America/New_York', pre: '04:00', open: '09:30', close: '16:00', end: '20:00' },
  in: { zone: 'IST', timeZone: 'Asia/Kolkata', pre: '09:00', open: '09:15', close: '15:30', end: '15:30' },
}

export function exchangeSession(market, now = new Date()) {
  const { zone, timeZone, pre, open, close, end } = schedules[market]
  const clock = new Intl.DateTimeFormat('en-US', {
    timeZone, weekday: 'short', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  })
  const { weekday, hour, minute } = Object.fromEntries(clock.formatToParts(now).map(part => [part.type, part.value]))
  const time = `${hour}:${minute}`
  const weekend = weekday === 'Sat' || weekday === 'Sun'
  if (weekend || time >= end || time < pre) {
    const nextDay = weekend || (weekday === 'Fri' && time >= end) ? 'Mon ' : time >= end ? 'Tomorrow ' : ''
    return { state: 'closed', time, zone, next: nextDay + pre, label: 'Closed', variant: 'neutral' }
  }
  if (time < open) return { state: 'pre', time, zone, next: open, label: market === 'in' ? 'Pre-open' : 'Pre-market', variant: 'warn' }
  if (time < close) return { state: 'regular', time, zone, next: close, label: 'Regular', variant: 'up' }
  return { state: 'post', time, zone, next: end, label: 'After hours', variant: 'warn' }
}

export function exchangeDay(value, symbol) {
  if (!value) return null
  if (typeof value === 'string' && !/(?:Z|[+-]\d\d:\d\d)$/i.test(value)) return calendarDay(value)
  const stamp = new Date(typeof value === 'number' && value < 1e11 ? value * 1000 : value)
  if (!Number.isFinite(stamp.getTime())) return null
  return stamp.toLocaleDateString('sv-SE', { timeZone: exchangeZone(symbol) })
}

export function chartBars(input, symbol, intraday) {
  const unique = new Map()
  for (const bar of input) {
    if (!bar?.t || ![bar.o, bar.h, bar.l, bar.c].every(price => Number.isFinite(Number(price)) && price > 0)) continue
    const time = intraday ? Math.floor(typeof bar.t === 'number' && bar.t < 1e11 ? bar.t : new Date(bar.t).getTime() / 1000) : exchangeDay(bar.t, symbol)
    if (time) unique.set(time, { ...bar, t: time })
  }
  const bars = [...unique.values()].sort((left, right) => left.t < right.t ? -1 : 1)
  const gaps = intraday ? null : bars.filter((bar, index) => index && Date.parse(bar.t) - Date.parse(bars[index - 1].t) > 3 * 86400000).length
  return { bars, skipped: input.length - bars.length, gaps }
}