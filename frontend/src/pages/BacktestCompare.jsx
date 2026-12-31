import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, ReferenceLine } from 'recharts'
import { GitCompare, BarChart3, RefreshCw } from 'lucide-react'
import { api } from '../lib/api'
import { compareRuns, costAssumptions } from '../lib/backtestComparison'
import { currencySymbolOf } from '../lib/MarketContext'
import { chartColors, tooltipStyle } from '../lib/themeColors'
import {
  PageShell, PageHeader, Card, SectionHeader, FormField, Select, Alert, Button, SkeletonRows,
} from '../components/ui/primitives'
import EmptyState from '../components/ui/EmptyState'
import Term from '../components/Term'

const dateLabel = time => new Date(time).toISOString().slice(0, 10)
const percent = value => value == null ? 'N/A' : `${value.toFixed(2)}%`
const money = (value, currency) => value == null ? 'N/A' : `${value < 0 ? '-' : ''}${currency}${Math.abs(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`

export default function BacktestCompare() {
  const [params, setParams] = useSearchParams()
  const aId = params.get('a') || ''
  const bId = params.get('b') || ''
  const [runs, setRuns] = useState(null)
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    let active = true
    setError('')
    const missing = [...new Set([aId, bId])].filter(id => id && !runs?.some(run => run.id === id))
    if (!runs) {
      api.listBacktests().then(data => { if (active) setRuns(data) })
        .catch(() => { if (active) setError('Could not load backtests.') })
    } else if (missing.length) {
      Promise.all(missing.map(id => api.getBacktest(id))).then(data => { if (active) setRuns([...runs, ...data]) })
        .catch(() => { if (active) setError('A selected backtest is unavailable.') })
    }
    return () => { active = false }
  }, [aId, bId, runs, retry])

  const completed = runs?.filter(run => run.status === 'completed') ?? []
  const first = completed.find(run => run.id === aId)
  const second = completed.find(run => run.id === bId)
  const missing = [aId, bId].some(id => id && !runs?.some(run => run.id === id))
  const pick = (key, id) => {
    const next = new URLSearchParams(params)
    if (id) next.set(key, id)
    else next.delete(key)
    setParams(next, { replace: true })
  }

  return (
    <PageShell>
      <PageHeader
        icon={GitCompare}
        title="Backtest Comparison"
        subtitle="Historical simulation"
      />

      <Card className="p-4 mb-3">
        <div className="grid sm:grid-cols-2 gap-3">
          {['a', 'b'].map(key => {
            const id = key === 'a' ? aId : bId
            const other = key === 'a' ? bId : aId
            return (
              <FormField key={key} htmlFor={`run-${key}`} label={`Backtest ${key.toUpperCase()}`} className="min-w-0">
                <Select id={`run-${key}`} className="truncate" value={id} onChange={event => pick(key, event.target.value)}>
                  <option value="">Select a run</option>
                  {id && !completed.some(run => run.id === id) && <option value={id} disabled>{missing && !error ? 'Loading...' : 'Unavailable'}</option>}
                  {completed.map(run => (
                    <option key={run.id} value={run.id} disabled={run.id === other}>{run.name} ({run.start_date.slice(0, 10)})</option>
                  ))}
                </Select>
              </FormField>
            )
          })}
        </div>
      </Card>

      {error ? (
        <div role="alert" className="flex items-center gap-3 text-sm text-down">
          {error}<Button variant="ghost" icon={RefreshCw} onClick={() => setRetry(value => value + 1)}>Retry</Button>
        </div>
      ) : !runs || missing ? (
        <SkeletonRows count={5} cols={3} />
      ) : first && second && aId !== bId ? (
        <Comparison first={first} second={second} />
      ) : (
        <EmptyState icon={GitCompare} title={completed.length < 2 ? 'Two completed runs required' : 'Select two different completed runs'}
          body={<Link to="/backtests" className="text-accent">Backtests</Link>} />
      )}
    </PageShell>
  )
}

function Comparison({ first, second }) {
  const { A, B, curve, warnings, shared } = compareRuns(first, second)
  const tickCount = Math.min(8, curve.length)
  const ticks = Array.from({ length: tickCount }, (_, index) => (
    curve[Math.round(index * (curve.length - 1) / Math.max(1, tickCount - 1))].time
  ))
  const series = [
    { key: 'A', run: first, stats: A, color: chartColors.accent() },
    { key: 'B', run: second, stats: B, color: chartColors.accent2() },
  ]
  const rows = [
    ['Total return', stats => percent(stats.returnPct)],
    ['Max drawdown', stats => percent(stats.drawdown), 'maxdrawdown'],
    ['Sharpe', stats => stats.sharpe?.toFixed(2) ?? 'N/A', 'sharpe'],
    ['Win rate', stats => percent(stats.winRate), 'winrate'],
    ['Trades', stats => stats.trades ?? 'N/A'],
    ['Trading costs', (stats, currency) => money(stats.costs, currency)],
    ['Costs / start capital', stats => percent(stats.costPct)],
    ['Starting capital', (stats, currency) => money(stats.capital, currency)],
    ['Final equity', (stats, currency) => money(stats.final, currency)],
    ['Cost model', costAssumptions],
    ['Requested dates', (_, currency, run) => `${dateLabel(run.start_date)} to ${dateLabel(run.end_date)}`],
    ['Observed dates', stats => stats.observations ? `${dateLabel(stats.firstSession)} to ${dateLabel(stats.lastSession)}` : 'N/A'],
    ['Saved observations', stats => stats.observations ?? 'N/A'],
    ['Symbols', (_, currency, run) => run.symbols.join(', ')],
  ]
  return (
    <div className="space-y-3">
      {warnings.length > 0 && <Alert variant="warn" title="Comparison limits">{warnings.join('. ')}.</Alert>}
      <Card>
        <SectionHeader icon={BarChart3} title="Return since each start" />
        <p className="px-4 pt-2 text-xs text-ink-3">{shared} of {curve.length} plotted dates have observations from both runs.</p>
        <div className="flex gap-4 px-4 pt-3 text-xs">
          {series.map(({ key, color, run }) => (
            <Link key={key} to={`/backtests/${run.id}`} className="min-w-0 truncate hover:underline" style={{ color }}>{key}: {run.name}</Link>
          ))}
        </div>
        {curve.length ? (
          <div className="h-64 md:h-80 p-2">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={curve} margin={{ top: 10, right: 12 }}>
                <CartesianGrid stroke={chartColors.grid()} vertical={false} />
                <XAxis dataKey="time" type="number" ticks={ticks} domain={['dataMin', 'dataMax']} tickFormatter={dateLabel} minTickGap={24} interval="preserveStartEnd" stroke={chartColors.axis()} fontSize={10} />
                <YAxis tickFormatter={value => `${value}%`} stroke={chartColors.axis()} fontSize={10} width={48} />
                <ReferenceLine y={0} stroke={chartColors.axis()} strokeDasharray="3 4" />
                <Tooltip contentStyle={tooltipStyle()} labelFormatter={dateLabel} formatter={percent} />
                {series.map(({ key, color }) => (
                  <Line key={key} type="linear" dataKey={key} stroke={color} dot={curve.length <= 12}
                    strokeWidth={2} strokeDasharray={key === 'B' ? '6 3' : undefined} isAnimationActive={false} />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
        ) : <div className="p-4 text-sm text-ink-3">No return history available</div>}
      </Card>
      <table className="w-full table-fixed text-xs sm:text-sm [overflow-wrap:anywhere]">
        <thead>
          <tr className="text-right">
            <th scope="col" className="py-2 text-left text-ink-3">Simulation</th>
            {series.map(({ key, color, run }) => <th key={key} scope="col" style={{ color }}>{key}: {run.name}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map(([label, format, term]) => (
            <tr key={label} className="border-t border-line text-right align-top">
              <th scope="row" className="py-2 text-left font-medium text-ink-3">{term ? <Term id={term}>{label}</Term> : label}</th>
              {series.map(({ key, stats, run }) => (
                <td key={key} className="pl-2 py-2 tabular-nums text-ink-1">{format(stats, currencySymbolOf(run.symbols[0]), run)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
