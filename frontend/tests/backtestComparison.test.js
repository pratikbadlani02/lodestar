import test from 'node:test'
import assert from 'node:assert/strict'
import { compareRuns, equityHistory, summarizeHistory } from '../src/lib/backtestComparison.js'

const run = {
  start_date: '2025-01-01T00:00:00Z', end_date: '2025-01-04T00:00:00Z',
  symbols: ['IBM', 'MSFT'], initial_capital: '1000',
  equity_curve: [
    { t: '2025-01-03T05:00:00Z', equity: '1100' },
    { t: '2025-01-01T05:00:00Z', equity: 1000 },
    { t: '2025-01-04T05:00:00Z', equity: 950 },
  ],
}

test('aligns timestamps, retains unmatched observations and normalizes different starting balances', () => {
  const other = { ...run, initial_capital: '2000', equity_curve: [
    { t: '2025-01-02T05:00:00Z', equity: 2000 },
    { t: '2025-01-03T00:00:00-05:00', equity: 2100 },
  ] }
  assert.deepEqual(compareRuns(run, other).curve, [
    { time: Date.parse('2025-01-01'), A: 0, B: null },
    { time: Date.parse('2025-01-02'), A: null, B: 0 },
    { time: Date.parse('2025-01-03'), A: 10, B: 5 },
    { time: Date.parse('2025-01-04'), A: -5, B: null },
  ])
})

test('compares exchange sessions and reports uneven observed coverage', () => {
  const india = { ...run, symbols: ['INFY.NS'], equity_curve: [
    { t: '2025-01-01T18:30:00Z', equity: 1000 }, { t: '2025-01-02T18:30:00Z', equity: 1100 },
  ] }
  const us = { ...run, symbols: ['IBM'], equity_curve: [{ t: '2025-01-03T05:00:00Z', equity: 900 }] }
  const result = compareRuns(india, us)
  assert.deepEqual(result.curve, [
    { time: Date.parse('2025-01-02'), A: 0, B: null },
    { time: Date.parse('2025-01-03'), A: 10, B: -10 },
  ])
  assert.equal(result.shared, 1)
  assert.equal(result.A.observations, 2)
  assert.ok(result.warnings.includes('Different observed sessions'))
  assert.ok(result.warnings.some(text => text.includes('currencies')))
})

test('reports costs relative to capital without deducting them again or treating unknown as free', () => {
  const first = { ...run, total_costs: '12.50', total_return_pct: '-5', sharpe_ratio: null, total_trades: 0, win_rate_pct: 0 }
  const other = { ...run, total_costs: null, sharpe_ratio: '0', total_trades: 4, win_rate_pct: '0' }
  const { A, B } = compareRuns(first, other)
  assert.equal(A.costPct, 1.25)
  assert.equal(A.returnPct, -5)
  assert.equal(B.costPct, null)
  assert.equal(A.sharpe, null)
  assert.equal(B.sharpe, 0)
  assert.equal(A.winRate, null)
  assert.equal(B.winRate, 0)
})

test('identifies mismatched windows, universes and cost assumptions without guessing defaults', () => {
  const first = { ...run, total_costs: 0, params: { slippage_bps: 0, commission_per_trade: 0, commission_pct: 0 } }
  assert.deepEqual(compareRuns(first, { ...first, symbols: ['MSFT', 'IBM'] }).warnings, [])
  const other = { ...first, symbols: ['IBM'], start_date: '2024-12-10', params: { ...first.params, slippage_bps: 8 } }
  assert.deepEqual(compareRuns(first, other).warnings, ['Different test windows', 'Different symbol sets', 'Different cost assumptions'])
  assert.ok(compareRuns(first, run).warnings.includes('Incomplete cost assumptions'))
})

test('warns before comparing old and corrected trade accounting', () => {
  const updated = { ...run, equity_curve: run.equity_curve.map(point => ({ ...point })) }
  updated.equity_curve.at(-1).simulation_version = 2
  const comparison = compareRuns(run, updated)
  assert.equal(comparison.A.legacy, true)
  assert.equal(comparison.B.legacy, false)
  assert.ok(comparison.warnings.some(text => text.includes('simulation versions')))
})

test('flags legacy curves that diverge from settled equity without rewriting observations', () => {
  const comparison = compareRuns({ ...run, final_equity: '945.50' }, run)
  assert.ok(comparison.warnings.includes('A: chart ends at a different equity than the saved result'))
  assert.equal(comparison.curve.at(-1).A, -5)
})

test('detail uses the last dated balance and preserves a real zero without plotting gaps as losses', () => {
  const history = equityHistory({ ...run, final_equity: 920, equity_curve: [
    { t: '2025-01-03', equity: '1000' }, { t: '2025-01-01', equity: 0 },
    { t: '2025-01-04', equity: null }, { t: 'unknown', equity: 920 },
  ] })
  assert.deepEqual(history.points, [
    { time: Date.parse('2025-01-01'), equity: 0 },
    { time: Date.parse('2025-01-03'), equity: 1000 },
  ])
  assert.equal(history.warning, 'chart ends at a different equity than the saved result')
  assert.equal(equityHistory({ ...run, final_equity: '950' }).warning, null)
  assert.equal(equityHistory({}).warning, 'no dated equity observations')
})

test('detail plots the exchange date of each timestamp without moving date-only labels', () => {
  const india = equityHistory({ equity_curve: [{ t: '2025-03-06T18:30:00Z', equity: 1000 }] }, 'Asia/Kolkata')
  assert.equal(india.points[0].time, Date.parse('2025-03-07'))
  const us = equityHistory({ equity_curve: [{ t: '2025-03-07', equity: 1000 }] }, 'America/New_York')
  assert.equal(us.points[0].time, Date.parse('2025-03-07'))
})

test('history ranks only recorded metrics and plots only completed pairs', () => {
  const result = summarizeHistory([
    { status: 'completed', id: 'loss', name: 'Loss', total_return_pct: '-8', sharpe_ratio: '-0.6' },
    { status: 'completed', total_return_pct: 2, sharpe_ratio: null },
    { status: 'completed', total_return_pct: null, sharpe_ratio: '' },
    { status: 'failed', total_return_pct: 50, sharpe_ratio: 2 },
  ])
  assert.equal(result.count, 3)
  assert.equal(result.returnCount, 2)
  assert.equal(result.avgReturn, -3)
  assert.equal(result.positivePct, 50)
  assert.equal(result.bestSharpe, -0.6)
  assert.deepEqual(result.scatter, [{ id: 'loss', name: 'Loss', x: -0.6, y: -8 }])
  const missing = summarizeHistory([{ status: 'completed' }])
  assert.equal(missing.bestReturn, null)
  assert.equal(missing.avgReturn, null)
  assert.equal(missing.positivePct, null)
  assert.equal(missing.bestSharpe, null)
})