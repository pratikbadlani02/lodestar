import { useEffect, useState } from 'react'
import { useParams, Link } from 'react-router-dom'
import { ArrowLeft, BarChart3, Download, GitCompare, RefreshCw } from 'lucide-react'
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid, ReferenceLine } from 'recharts'
import { api } from '../lib/api'
import { chartColors, tooltipStyle } from '../lib/themeColors'
import {
  PageShell, PageHeader, Card, SectionHeader, Button,
  Stat, StatGrid, Alert, StatusBadge, SkeletonRows,
} from '../components/ui/primitives'
import { currencySymbolOf, marketOf } from '../lib/MarketContext'
import { costAssumptions, equityHistory, summarizeRun } from '../lib/backtestComparison'
import { startPolling } from '../lib/polling'
import { exchangeDay } from '../lib/researchDates'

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
  const loss = bt?.equity_curve?.at(-1)?.drawdown_window
  const earnings = bt?.equity_curve?.at(-1)?.earnings_coverage
  const session = stamp => exchangeDay(stamp, bt.symbols[0])
  const timeZone = marketOf(bt?.symbols?.[0]) === 'in' ? 'Asia/Kolkata' : 'America/New_York'
  const { points: curve, warning } = completed ? equityHistory(bt, timeZone) : { points: [] }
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
            <span>Simulation: {bt.start_date.slice(0, 10)} to {bt.end_date.slice(0, 10)}</span>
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

          {summary.drawdown != null && summary.drawdown !== 0 && <p className="text-xs text-ink-3">
            {loss ? `Maximum drawdown: peak at ${loss.peak ? session(loss.peak) : 'starting capital'}, trough on ${session(loss.trough)}.` : 'Peak and trough dates were not recorded for this simulation.'}
          </p>}
          <div className="text-xs text-ink-3">{costAssumptions(summary, ccy)}</div>
          {bt.strategy_type === 'pead' && <Alert variant="warn" title="Estimated earnings dates">
            {earnings ? `${earnings.quarters} reporting quarter(s) evaluated using quarter-end plus ${earnings.report_lag_days} calendar days.` : 'Report coverage was not recorded.'}
            {' '}History may be partial. The estimated date can precede publication and introduce look-ahead bias.
          </Alert>}
          {summary.legacy ? <Alert variant="warn" title="Earlier simulation version">
            Rerun before comparing. Earlier calculations may omit partial sales, exclude fees from trade returns, or settle options early.
          </Alert> : <p className="text-xs text-ink-3">
            {summary.options
              ? 'Trade P/L % uses equity at the start of each cycle. Unexpired contracts close at model value. Cycles without enough collateral are skipped.'
              : 'Trade P/L % uses net profit after costs divided by entry value. Each partial exit counts as a separate trade.'}
          </p>}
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

          {!warning && curve.length >= 2 && <Benchmark id={id} symbols={bt.symbols} />}
          {summary.trades !== 0 && <TradeHistory id={id} count={summary.trades} ccy={ccy} money={money} />}
        </div>
      )}
    </PageShell>
  )
}

function Benchmark({ id, symbols }) {
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const markets = new Set(symbols.map(symbol => marketOf(symbol.trim())))
  if (markets.size !== 1) return <Alert variant="warn">Benchmark comparison requires a single market.</Alert>
  const label = markets.has('in') ? 'Nifty 50' : 'SPY (S&P 500 ETF)'

  async function load() {
    if (loading) return
    setLoading(true)
    setError(null)
    try {
      const data = await api.getBacktestBenchmark(id)
      if (data.points.length < 2 || data.excess_pp == null) {
        setError('Not enough matching closes to calculate both returns.')
      } else {
        setResult(data)
      }
    } catch (failure) {
      setError(failure.status === 422 ? failure.message : 'Benchmark prices are temporarily unavailable.')
    } finally {
      setLoading(false)
    }
  }

  if (!result) return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="text-xs text-ink-3">{label} · Yahoo Finance daily closes</div>
        <Button icon={error ? RefreshCw : GitCompare} onClick={load} disabled={loading}>
          {loading ? 'Loading prices...' : error ? 'Retry benchmark' : 'Compare with market'}
        </Button>
      </div>
      {error && <Alert variant="warn" title="Benchmark unavailable">{error}</Alert>}
    </div>
  )

  return <BenchmarkResults result={result} label={label} />
}

export function BenchmarkResults({ result, label, portfolio = false }) {
  const { points, observations, excess_pp: gap } = result
  const series = portfolio ? 'Portfolio' : 'Strategy'
  const last = points.at(-1)
  const curve = points.map(point => ({ ...point, time: Date.parse(point.date) }))
  return (
    <Card>
      <SectionHeader icon={GitCompare} title="Market benchmark" />
      <div className="p-4 space-y-3">
        <div className="flex flex-wrap justify-between gap-1 text-xs text-ink-3">
          <span>{points[0].date} to {last.date}</span>
          <span className={points.length < observations ? 'text-warn' : ''}>{points.length} of {observations} {portfolio ? 'observed' : 'saved'} sessions matched</span>
        </div>
        <dl className="flex flex-wrap gap-x-8 gap-y-2 text-xs text-ink-3">
          <div><dt style={{ color: chartColors.accent() }}>{series}</dt><dd className="font-mono text-base text-ink-1">{percent(last.strategy)}</dd></div>
          <div><dt style={{ color: chartColors.accent2() }}>{label}</dt><dd className="font-mono text-base text-ink-1">{percent(last.benchmark)}</dd></div>
          <div><dt>Difference</dt><dd className={`font-mono text-base ${gap > 0 ? 'text-up' : gap < 0 ? 'text-down' : 'text-ink-1'}`}>{gap > 0 ? '+' : ''}{gap.toFixed(2)} pp</dd></div>
        </dl>
        <ResponsiveContainer width="100%" height={240}>
          <LineChart data={curve} margin={{ right: 8 }}>
            <CartesianGrid stroke={chartColors.grid()} vertical={false} />
            <XAxis type="number" dataKey="time" domain={['dataMin', 'dataMax']} ticks={curve.map(point => point.time)} tickFormatter={dateLabel} interval="preserveStartEnd" minTickGap={24} stroke={chartColors.axis()} fontSize={10} />
            <YAxis width={48} tickFormatter={value => `${value}%`} stroke={chartColors.axis()} fontSize={10} />
            <ReferenceLine y={0} stroke={chartColors.axis()} strokeDasharray="3 4" />
            <Tooltip contentStyle={tooltipStyle()} labelFormatter={dateLabel} formatter={percent} />
            <Line type="linear" dataKey="strategy" name={series} stroke={chartColors.accent()} strokeWidth={2} dot={curve.length <= 12} isAnimationActive={false} />
            <Line type="linear" dataKey="benchmark" name={label} stroke={chartColors.accent2()} strokeWidth={2} strokeDasharray="6 3" dot={curve.length <= 12} isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer>
        <p className="text-xs text-ink-3">{portfolio ? 'The portfolio pays entry and exit costs. Only dates shared by all holdings and the benchmark are included.' : 'Both returns start at the first shared close, which can differ from the full backtest.'} The gap is in percentage points. Yahoo Finance benchmark prices exclude reinvested dividends and trading costs.</p>
      </div>
    </Card>
  )
}

function TradeHistory({ id, count, ccy, money }) {
  const [trades, setTrades] = useState(null)
  const [exporting, setExporting] = useState(false)
  const [exportFailed, setExportFailed] = useState(false)

  async function download() {
    setExporting(true)
    setExportFailed(false)
    try { await api.exportBacktestCsv(id) }
    catch { setExportFailed(true) }
    finally { setExporting(false) }
  }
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
          <SectionHeader title={`Trades (${trades.length})`} action={
            <Button size="sm" icon={Download} disabled={exporting} onClick={download}>{exporting ? 'Exporting' : 'Export CSV'}</Button>
          } />
          {exportFailed && <Alert variant="error" title="Could not download trades">Try exporting again.</Alert>}
          <div className="overflow-auto max-h-96">
            <table className="w-full text-xs t-dense whitespace-nowrap">
              <thead className="sticky top-0 bg-surf-1/95 backdrop-blur z-10">
                <tr>
                  <th className="text-left">Symbol</th>
                  <th className="text-left">Side</th>
                  <th className="text-left">Entry</th>
                  <th className="text-left">Exit</th>
                  <th className="text-right">Entry {ccy}</th>
                  <th className="text-right">Exit {ccy}</th>
                  <th className="text-right">Qty</th>
                  <th className="text-right">P/L</th>
                  <th className="text-right">P/L %</th>
                  <th className="text-left">Reason</th>
                </tr>
              </thead>
              <tbody>
                {trades.map((trade, index) => (
                  <tr key={trade.id ?? index}>
                    <td className="font-mono font-semibold">{trade.symbol}</td>
                    <td className="uppercase">{trade.side ?? 'N/A'}</td>
                    <td className="font-mono text-ink-3">{exchangeDay(trade.entry_time, trade.symbol) ?? 'N/A'}</td>
                    <td className="font-mono text-ink-3">{exchangeDay(trade.exit_time, trade.symbol) ?? 'N/A'}</td>
                    <td className="text-right font-mono tabular">{money(trade.entry_price)}</td>
                    <td className="text-right font-mono tabular">{money(trade.exit_price)}</td>
                    <td className="text-right font-mono tabular">{Number(trade.qty).toLocaleString(undefined, { maximumFractionDigits: 8 })}</td>
                    <td className={`text-right font-mono tabular font-semibold ${trade.pnl > 0 ? 'text-up' : trade.pnl < 0 ? 'text-down' : ''}`}>
                      {money(trade.pnl)}
                    </td>
                    <td className={`text-right font-mono tabular ${trade.pnl_pct > 0 ? 'text-up' : trade.pnl_pct < 0 ? 'text-down' : ''}`}>
                      {percent(trade.pnl_pct)}
                    </td>
                    <td className="text-ink-3">{trade.reason ?? 'N/A'}</td>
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
