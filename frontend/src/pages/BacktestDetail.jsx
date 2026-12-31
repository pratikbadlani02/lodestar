import { useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { ArrowLeft, BarChart3, GitCompare, RefreshCw } from 'lucide-react'
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from 'recharts'
import { api } from '../lib/api'
import { chartColors, tooltipStyle } from '../lib/themeColors'
import {
  PageShell, PageHeader, Card, SectionHeader, Button,
  Stat, StatGrid, Alert, StatusBadge, SkeletonRows,
} from '../components/ui/primitives'
import { currencySymbolOf } from '../lib/MarketContext'
import { costAssumptions, equityHistory, summarizeRun } from '../lib/backtestComparison'
import { startPolling } from '../lib/polling'

const dateLabel = time => new Date(time).toISOString().slice(0, 10)
const percent = value => value == null ? 'N/A' : `${Number(value).toFixed(2)}%`
const tone = value => value > 0 ? 'up' : value < 0 ? 'down' : undefined

export default function BacktestDetail() {
  const { id } = useParams()
  return <RunDetail key={id} id={id} />
}

function RunDetail({ id }) {
  const [bt, setBt] = useState(null)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    let active = true
    let loading = false
    const stop = startPolling(async () => {
      if (loading) return
      loading = true
      try {
        const run = await api.getBacktest(id)
        if (!active) return
        setBt(run)
        if (!['pending', 'running'].includes(run.status)) stop()
      } catch {
        if (active) {
          setFailed(true)
          stop()
        }
      } finally {
        loading = false
      }
    }, 3000)
    return () => { active = false; stop() }
  }, [id, attempt])

  const completed = bt?.status === 'completed'
  const summary = completed ? summarizeRun(bt) : null
  const { points: curve, warning } = completed ? equityHistory(bt) : { points: [] }
  const title = bt?.name || (failed ? 'Backtest unavailable' : 'Loading…')

  // Currency follows the backtested instrument (Indian symbols carry .NS/.BO).
  const ccy = currencySymbolOf(bt?.symbols?.[0])
  const money = value => value == null ? 'N/A' : `${value < 0 ? '-' : ''}${ccy}${Math.abs(value).toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`

  return (
    <PageShell>
      <PageHeader
        breadcrumbs={[{ label: 'Backtests', to: '/backtests' }, { label: title }]}
        title={title}
        subtitle={bt ? `${bt.strategy_type} · ${bt.symbols.join(', ')}` : ''}
        badge={bt ? <StatusBadge status={bt.status} /> : null}
        actions={
          <div className="flex items-center gap-3 text-xs text-accent">
            {completed && <Link className="inline-flex items-center gap-1" to={`/backtest-compare?a=${encodeURIComponent(id)}`}><GitCompare size={14} />Compare</Link>}
            <Link className="inline-flex items-center gap-1" to="/backtests"><ArrowLeft size={14} />Back</Link>
          </div>
        }
      />

      {failed ? (
        <Alert variant="error" title={bt ? 'Status refresh failed' : 'Could not load this run'}>
          <Button variant="ghost" icon={RefreshCw} onClick={() => { setFailed(false); setAttempt(value => value + 1) }}>Retry</Button>
        </Alert>
      ) : !bt ? (
        <Card className="p-5"><SkeletonRows count={4} cols={5} /></Card>
      ) : !completed ? (
        bt.status === 'failed'
          ? <Alert variant="error" title="Backtest failed">{bt.error || 'No result was saved.'}</Alert>
          : <Alert title={bt.status === 'pending' ? 'Simulation queued' : 'Simulation in progress'} />
      ) : (
        <div className="space-y-3">
          <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-ink-3">
            <span>{bt.start_date.slice(0, 10)} to {bt.end_date.slice(0, 10)}</span>
            <span>Starting capital: {money(summary.capital)}</span>
            <span>Trades: {summary.trades ?? 'N/A'}</span>
          </div>
          <StatGrid cols={6}>
            <Stat label="Final Equity" value={money(summary.final)} big />
            <Stat
              label="Total Return"
              value={percent(summary.returnPct)}
              variant={tone(summary.returnPct)}
              big
            />
            <Stat label="Sharpe" term="sharpe" value={summary.sharpe?.toFixed(2) ?? 'N/A'} big />
            <Stat
              label="Max Drawdown" term="maxdrawdown"
              value={percent(summary.drawdown)}
              variant={tone(summary.drawdown)}
              big
            />
            <Stat label="Win Rate" term="winrate" value={percent(summary.winRate)} big />
            <Stat
              label="Trading Costs"
              value={money(summary.costs)}
              sub={summary.costPct !== null ? `${percent(summary.costPct)} of starting capital` : null}
              big
            />
          </StatGrid>

          <div className="text-xs text-ink-3">{costAssumptions(summary, ccy)}</div>
          {bt.error && <Alert variant="error" title="Backtest error">{bt.error}</Alert>}
          {warning && <Alert variant="warn" title="Equity history incomplete">
            {curve.length ? `Chart closes at ${money(curve.at(-1).equity)}. Saved final equity is ${money(summary.final)}. Rerun before relying on this curve.` : 'No dated equity observations were saved.'}
          </Alert>}

          {curve.length > 0 && (
            <Card>
              <SectionHeader icon={BarChart3} title="Equity Curve" />
              <div className="p-4">
                <ResponsiveContainer width="100%" height={300}>
                  <LineChart data={curve}>
                    <CartesianGrid stroke={chartColors.grid()} />
                    <XAxis dataKey="time" type="number" domain={['dataMin', 'dataMax']} ticks={curve.map(point => point.time)} interval="preserveStartEnd" minTickGap={24} tickFormatter={dateLabel} stroke={chartColors.axis()} fontSize={10} />
                    <YAxis stroke={chartColors.axis()} fontSize={10} domain={['auto', 'auto']} />
                    <Tooltip contentStyle={tooltipStyle()} labelFormatter={dateLabel} formatter={value => [money(value), 'Equity']} />
                    <Line type="linear" dataKey="equity" stroke={chartColors.accent()} dot={curve.length === 1} strokeWidth={2} isAnimationActive={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Card>
          )}

          {summary.trades !== 0 && <TradeHistory id={id} count={summary.trades} ccy={ccy} money={money} />}
        </div>
      )}
    </PageShell>
  )
}

function TradeHistory({ id, count, ccy, money }) {
  const [trades, setTrades] = useState(null)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  useEffect(() => {
    let active = true
    api.getBacktestTrades(id).then(rows => { if (active) setTrades(rows) })
      .catch(() => { if (active) setFailed(true) })
    return () => { active = false }
  }, [id, attempt])

  if (failed) return (
    <Alert variant="error" title="Trade history unavailable">
      <Button variant="ghost" icon={RefreshCw} onClick={() => { setFailed(false); setAttempt(value => value + 1) }}>Retry trades</Button>
    </Alert>
  )
  if (!trades) return <SkeletonRows count={2} cols={4} />
  return (
    <>
      {count !== null && trades.length < count && <Alert variant="warn" title="Incomplete trade history">{trades.length} of {count} trade records available.</Alert>}
      {trades.length > 0 && (
        <Card className="overflow-hidden">
          <SectionHeader title={`Trades (${trades.length})`} />
          <div className="overflow-auto max-h-96">
            <table className="w-full text-xs t-dense whitespace-nowrap">
              <thead className="sticky top-0 bg-surf-1/95 backdrop-blur z-10">
                <tr>
                  <th className="text-left">Symbol</th>
                  <th className="text-left">Entry</th>
                  <th className="text-left">Exit</th>
                  <th className="text-right">Entry {ccy}</th>
                  <th className="text-right">Exit {ccy}</th>
                  <th className="text-right">Qty</th>
                  <th className="text-right">P/L</th>
                  <th className="text-right">P/L %</th>
                </tr>
              </thead>
              <tbody>
                {trades.map((trade, index) => (
                  <tr key={trade.id ?? index}>
                    <td className="font-mono font-semibold">{trade.symbol}</td>
                    <td className="font-mono text-ink-3">{trade.entry_time?.slice(0, 10) ?? '—'}</td>
                    <td className="font-mono text-ink-3">{trade.exit_time?.slice(0, 10) ?? '—'}</td>
                    <td className="text-right font-mono tabular">{money(trade.entry_price)}</td>
                    <td className="text-right font-mono tabular">{money(trade.exit_price)}</td>
                    <td className="text-right font-mono tabular">{Number(trade.qty).toLocaleString(undefined, { maximumFractionDigits: 8 })}</td>
                    <td className={`text-right font-mono tabular font-semibold ${trade.pnl > 0 ? 'text-up' : trade.pnl < 0 ? 'text-down' : ''}`}>
                      {money(trade.pnl)}
                    </td>
                    <td className={`text-right font-mono tabular ${trade.pnl_pct > 0 ? 'text-up' : trade.pnl_pct < 0 ? 'text-down' : ''}`}>
                      {percent(trade.pnl_pct)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </>
  )
}
