import test from 'node:test'
import assert from 'node:assert/strict'
import { calendarDay, dividendGrowth, chartBars } from '../src/lib/researchDates.js'

test('calendar labels preserve exchange dates and accept Unix seconds', () => {
  assert.equal(calendarDay('2025-01-02T00:00:00+05:30'), '2025-01-02')
  assert.equal(calendarDay(1735689600), '2025-01-01')
  assert.equal(calendarDay('2025-02-30'), null)
  assert.equal(calendarDay('TBD'), null)
})

test('five-year dividend growth requires full calendar-year coverage and ignores the current year', () => {
  const annual = Array.from({ length: 8 }, (_, index) => ({ year: String(2019 + index), total: index === 7 ? 500 : index === 6 ? 32 : 1 }))
  assert.equal(dividendGrowth(annual, 2026), 100)
  assert.equal(dividendGrowth(annual.slice(2), 2026), null)
})

test('daily candles use exchange dates, omit bad prices and flag long gaps', () => {
  const bar = { t: '2025-01-01T18:30:00Z', o: 10, h: 10, l: 9, c: 10, v: 1 }
  const result = chartBars([bar, { ...bar, t: '2025-01-03', c: null }, { ...bar, t: '2025-01-10' }], 'INFY.NS', false)
  assert.deepEqual(result.bars.map(row => row.t), ['2025-01-02', '2025-01-10'])
  assert.equal(result.skipped, 1)
  assert.equal(result.gaps, 1)
})