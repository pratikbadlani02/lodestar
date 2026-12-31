import { useEffect, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  Plus, BarChart3, CheckCircle2, AlertCircle, Clock, Loader, Activity, Target,
  Trash2, Copy, GitCompare, Filter, RefreshCw,
} from 'lucide-react'
import { api } from '../lib/api'
import { summarizeHistory, summarizeRun } from '../lib/backtestComparison'
import { currencySymbolOf } from '../lib/MarketContext'
import { startPolling } from '../lib/polling'
import { toast } from '../lib/toast'
import { useStore, selectBacktests, selectBacktestsLoaded } from '../lib/store'
import EmptyState from '../components/ui/EmptyState'
import {
  PageShell, PageHeader, Card, SectionHeader, Button, IconButton, Modal,
  Input, Select, Textarea, FormField, Alert, Pill, StatusBadge, Stat, StatGrid, SkeletonRows,
} from '../components/ui/primitives'
import { PerfScatter, PnlCell, MagBar } from '../components/ui/charts'
import Term from '../components/Term'

const STATUS_FILTERS = [
  { id: 'all',       label: 'All' },
  { id: 'running',   label: 'Running' },
  { id: 'completed', label: 'Completed' },
  { id: 'failed',    label: 'Failed' },
  { id: 'pending',   label: 'Pending' },
]

function fmtPct(n) {
  if (n == null) return '—'
  return `${Number(n) >= 0 ? '+' : ''}${Number(n).toFixed(2)}%`
}

function metricTone(value) {
  return value > 0 ? 'up' : value < 0 ? 'down' : undefined
}

function fmtDuration(start, end) {
  if (!start) return '—'
  const s = new Date(start).getTime()
  const e = end ? new Date(end).getTime() : Date.now()
  const sec = Math.max(0, Math.floor((e - s) / 1000))
  if (sec < 60)   return `${sec}s`
  if (sec < 3600) return `${Math.floor(sec / 60)}m ${sec % 60}s`
  return `${Math.floor(sec / 3600)}h ${Math.floor((sec % 3600) / 60)}m`
}

export default function Backtests() {
  const navigate = useNavigate()
  const rows = useStore(selectBacktests)
  const hasBoot = useStore(selectBacktestsLoaded)
  const loadFailed = useStore(state => state.backtestsError)
  const [admin, setAdmin] = useState(false)

  useEffect(() => {
    let active = true
    api.getMe().then(user => { if (active) setAdmin(user.role === 'admin') })
      .catch(() => { if (active) setAdmin(false) })
    return () => { active = false }
  }, [])

  const [showCreate, setShowCreate] = useState(false)
  const [createSeed, setCreateSeed] = useState(null)      // pre-fill from duplicate
  const [filter, setFilter]   = useState('all')
  const [picked, setPicked]   = useState([])              // for compare action
  const [pendingDelete, setPendingDelete] = useState(null)

  // Initial load + light refresh in case the WS misses an event
  useEffect(() => startPolling(() => useStore.getState().loadBacktests(), 15000), [])

  const filtered = useMemo(() => {
    if (filter === 'all') return rows
    return rows.filter((r) => r.status === filter)
  }, [rows, filter])

  const summary = summarizeHistory(rows)
  const maxReturnAbs = Math.max(1, ...rows.map(run => Math.abs(summarizeRun(run).returnPct ?? 0)))
  useEffect(() => {
    setPicked(previous => previous.filter(id => rows.some(run => run.id === id && run.status === 'completed')))
  }, [rows])

  function togglePick(id) {
    setPicked((p) => p.includes(id) ? p.filter((x) => x !== id) : [...p, id].slice(-2))
  }

  function compareSelected() {
    if (picked.length !== 2) return
    navigate(`/backtest-compare?a=${picked[0]}&b=${picked[1]}`)
  }

  async function doDelete(id) {
    try {
      await api.deleteBacktest(id)
      toast.success('Backtest deleted')
      useStore.getState().loadBacktests()
    } catch (e) { toast.apiError(e, 'Delete failed') }
    finally { setPendingDelete(null) }
  }

  function duplicate(bt) {
    setCreateSeed({
      name: `${bt.name.slice(0, 193)} (copy)`,
      strategy_type: bt.strategy_type,
      symbols: (bt.symbols || []).join(', '),
      params: bt.params || {},
      initial_capital: bt.initial_capital || '100000',
      start_date: bt.start_date?.slice(0, 10) || '',
      end_date:   bt.end_date?.slice(0, 10) || '',
    })
    setShowCreate(true)
  }

  return (
    <PageShell>
      <PageHeader
        icon={BarChart3}
        title="Backtests"
        subtitle="Simulate strategies on historical data"
        actions={
          <div className="flex items-center gap-2">
            {picked.length === 2 && (
              <Button variant="ghost" icon={GitCompare} onClick={compareSelected}>
                Compare ({picked.length})
              </Button>
            )}
            {admin && <Button variant="primary" icon={Plus} onClick={() => { setCreateSeed(null); setShowCreate(true) }}>
              New Backtest
            </Button>}
          </div>
        }
      />

      {loadFailed && (
        <Alert variant={rows.length ? 'warn' : 'error'} title={rows.length ? 'Refresh failed. Showing previous results.' : 'Backtests unavailable'}>
          <Button variant="ghost" icon={RefreshCw} onClick={() => useStore.getState().loadBacktests()}>Retry</Button>
        </Alert>
      )}
      {!hasBoot ? (
        <Card className="p-5"><SkeletonRows count={4} cols={6} /></Card>
      ) : rows.length === 0 ? !loadFailed && (
        <Card>
          <EmptyState
            icon={BarChart3}
            title="No backtests yet"
            body="No historical simulations have been recorded."
            action={admin ? () => setShowCreate(true) : undefined}
            actionLabel="Run first backtest"
          />
        </Card>
      ) : (
        <div className="space-y-3">
          {/* Summary strip */}
          {summary.count > 0 && (
            <StatGrid cols={5}>
              <Stat label="Completed" value={summary.count} sub={`Of ${rows.length} recent runs`} big />
              <Stat label="Profitable runs" value={summary.positivePct === null ? 'N/A' : `${summary.positivePct.toFixed(1)}%`} sub={`${summary.returnCount} with returns`} big />
              <Stat label="Avg Return" value={fmtPct(summary.avgReturn)} variant={metricTone(summary.avgReturn)} big />
              <Stat label="Best Return" value={fmtPct(summary.bestReturn)} variant={metricTone(summary.bestReturn)} big />
              <Stat label="Best Sharpe" term="sharpe" value={summary.bestSharpe?.toFixed(2) ?? 'N/A'} variant={metricTone(summary.bestSharpe)} big />
            </StatGrid>
          )}

          {/* Risk/return scatter */}
          {summary.scatter.length > 1 && (
            <Card>
              <SectionHeader
                icon={Target}
                title="Risk-Adjusted Return"
                action={<span className="text-2xs text-ink-4">{summary.scatter.length} of {summary.count} completed</span>}
              />
              <div className="p-3">
                <PerfScatter
                  data={summary.scatter}
                  xKey="x" yKey="y"
                  xLabel="Sharpe Ratio" yLabel="Return %"
                  height={240}
                  onPointClick={(p) => p?.payload?.id && navigate(`/backtests/${p.payload.id}`)}
                />
              </div>
            </Card>
          )}

          {/* Status filter chips */}
          <div className="flex items-center gap-1.5 flex-wrap">
            <Filter size={11} className="text-ink-5" />
            {STATUS_FILTERS.map((s) => {
              const n = s.id === 'all' ? rows.length : rows.filter((r) => r.status === s.id).length
              return (
                <button
                  key={s.id}
                  onClick={() => setFilter(s.id)}
                  className={`text-2xs px-2.5 py-1 rounded-md transition border ${
                    filter === s.id
                      ? 'bg-accent/15 border-accent/40 text-accent'
                      : 'bg-white/[0.04] border-white/[0.06] text-ink-3 hover:text-ink-1 hover:bg-white/[0.08]'
                  }`}
                >
                  {s.label} <span className="font-mono tabular text-2xs ml-0.5 opacity-80">{n}</span>
                </button>
              )
            })}
            {picked.length > 0 && (
              <button
                onClick={() => setPicked([])}
                className="ml-auto text-2xs text-ink-4 hover:text-ink-1 underline"
              >
                Clear selection
              </button>
            )}
          </div>

          {/* Table */}
          <Card className="overflow-hidden">
            <SectionHeader
              icon={Activity}
              title="Recent Backtests"
              action={<span className="text-2xs text-ink-4">{filtered.length} of {rows.length} runs</span>}
            />
            <div className="overflow-x-auto">
              <table className="w-full text-sm t-dense">
                <thead>
                  <tr>
                    <th className="w-8 text-center"></th>
                    <th className="text-left">Name</th>
                    <th className="text-left">Strategy</th>
                    <th className="text-left">Symbols</th>
                    <th className="text-right">Return %</th>
                    <th className="text-left w-32">Magnitude</th>
                    <th className="text-right"><Term id="sharpe">Sharpe</Term></th>
                    <th className="text-right"><Term id="maxdrawdown">Max DD</Term></th>
                    <th className="text-right">Trades</th>
                    <th className="text-right">Duration</th>
                    <th className="text-left">Status</th>
                    {admin && <th aria-label="Actions"></th>}
                  </tr>
                </thead>
                <tbody>
                  {filtered.length === 0 && (
                    <tr><td colSpan={admin ? 12 : 11} className="px-3 py-10 text-center text-ink-4 text-xs">
                      No backtests match this filter.
                    </td></tr>
                  )}
                  {filtered.map((bt) => {
                    const { returnPct: ret, sharpe, drawdown, trades } = summarizeRun(bt)
                    const checked = picked.includes(bt.id)
                    return (
                      <tr key={bt.id} className="group">
                        <td className="text-center" onClick={(e) => e.stopPropagation()}>
                          <input
                            type="checkbox"
                            checked={checked}
                            disabled={bt.status !== 'completed' || (!checked && picked.length >= 2)}
                            aria-label={`Compare ${bt.name}`}
                            onChange={() => togglePick(bt.id)}
                            className="accent-accent w-3.5 h-3.5"
                            title="Select to compare"
                          />
                        </td>
                        <td>
                          <Link to={`/backtests/${bt.id}`} className="text-accent hover:underline font-medium">
                            {bt.name}
                          </Link>
                        </td>
                        <td className="font-mono text-2xs text-ink-3">{bt.strategy_type}</td>
                        <td className="text-2xs font-mono text-ink-2">{(bt.symbols || []).join(', ')}</td>
                        <td className="text-right">
                          {ret !== null
                            ? <PnlCell value={ret} scale={maxReturnAbs * 0.8} />
                            : <span className="num-flat">—</span>}
                        </td>
                        <td className="pr-3">
                          {ret !== null && <MagBar value={ret} scale={maxReturnAbs} height={5} />}
                        </td>
                        <td className="text-right font-mono tabular text-ink-1 font-semibold">
                          {sharpe?.toFixed(2) ?? '—'}
                        </td>
                        <td className="text-right font-mono tabular text-down">
                          {drawdown !== null ? `${drawdown.toFixed(2)}%` : '—'}
                        </td>
                        <td className="text-right font-mono tabular text-ink-2">{trades ?? '—'}</td>
                        <td className="text-right text-2xs font-mono text-ink-4">
                          {fmtDuration(bt.created_at, bt.completed_at)}
                        </td>
                        <td><BacktestStatusPill status={bt.status} /></td>
                        {admin && <td className="text-right">
                          <div className="inline-flex gap-1">
                            <IconButton icon={Copy} label="Duplicate" size="sm" onClick={() => duplicate(bt)} />
                            <IconButton icon={Trash2} label="Delete" size="sm" variant="danger" onClick={() => setPendingDelete(bt)} />
                          </div>
                        </td>}
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          </Card>
        </div>
      )}

      {showCreate && (
        <CreateBacktestModal
          seed={createSeed}
          onClose={() => { setShowCreate(false); setCreateSeed(null) }}
          onCreated={() => {
            setShowCreate(false); setCreateSeed(null)
            useStore.getState().loadBacktests()
            toast.success('Backtest queued', { description: 'Status will update when it finishes.' })
          }}
        />
      )}

      {pendingDelete && (
        <Modal
          icon={Trash2}
          title="Delete backtest?"
          onClose={() => setPendingDelete(null)}
          size="sm"
          footer={
            <>
              <Button variant="ghost" onClick={() => setPendingDelete(null)}>Cancel</Button>
              <Button variant="down" onClick={() => doDelete(pendingDelete.id)}>Delete</Button>
            </>
          }
        >
          <p className="text-sm text-ink-2">
            Delete <span className="font-mono font-semibold text-ink-1">{pendingDelete.name}</span> and all its trade records?
            This cannot be undone.
          </p>
        </Modal>
      )}
    </PageShell>
  )
}

function BacktestStatusPill({ status }) {
  const cfg = {
    pending:   { Icon: Clock,         variant: 'warn' },
    running:   { Icon: Loader,        variant: 'info', spin: true },
    completed: { Icon: CheckCircle2,  variant: 'up' },
    failed:    { Icon: AlertCircle,   variant: 'down' },
  }[status] || { Icon: Clock, variant: 'neutral' }
  return (
    <Pill variant={cfg.variant} className="uppercase tracking-wider">
      <cfg.Icon size={10} className={cfg.spin ? 'animate-spin' : ''} /> {status}
    </Pill>
  )
}

const COST_KEYS = ['slippage_bps', 'commission_per_trade', 'commission_pct']

function CreateBacktestModal({ seed, onClose, onCreated }) {
  const [name, setName] = useState(seed?.name || '')
  const [strategyType, setStrategyType] = useState(seed?.strategy_type || '')
  const [symbols, setSymbols] = useState(seed?.symbols || 'SPY,QQQ')
  const [capital, setCapital] = useState(seed?.initial_capital || '100000')
  const [startDate, setStartDate] = useState(seed?.start_date || new Date(Date.now() - 365*24*3600*1000).toISOString().slice(0, 10))
  const [endDate, setEndDate] = useState(seed?.end_date || new Date().toISOString().slice(0, 10))
  // Cost settings live in their own fields; a duplicated backtest's values are pulled out of its params.
  const seedParams = seed?.params && typeof seed.params === 'object' ? { ...seed.params } : null
  const seedCosts = {}
  for (const k of COST_KEYS) { if (seedParams && seedParams[k] != null) seedCosts[k] = String(seedParams[k]); if (seedParams) delete seedParams[k] }
  const [params, setParams] = useState(seedParams ? JSON.stringify(seedParams, null, 2) : '{}')
  const [slippage, setSlippage] = useState(seedCosts.slippage_bps ?? '')
  const [commFlat, setCommFlat] = useState(seedCosts.commission_per_trade ?? '')
  const [commPct, setCommPct]   = useState(seedCosts.commission_pct ?? '')
  const [types, setTypes] = useState([])
  const [typesFailed, setTypesFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [err, setErr] = useState(null)
  const [paramsErr, setParamsErr] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const strategy = types.find(item => item.name === strategyType)
  const singleSymbol = strategy?.options || strategy?.event
  const tickers = symbols.split(',').map(symbol => symbol.trim().toUpperCase()).filter(Boolean)
  const currency = currencySymbolOf(tickers[0])
  const mixedCurrency = tickers.some(symbol => currencySymbolOf(symbol) !== currency)

  useEffect(() => {
    let active = true
    api.listStrategyTypes().then(available => {
      if (!active) return
      if (!available.length) {
        setTypesFailed(true)
        return
      }
      setTypes(available)
      if (!seed) {
        const initial = available.find(item => item.name === 'sma_crossover') ?? available[0]
        setStrategyType(initial.name)
        setParams(JSON.stringify(initial.default_params ?? {}, null, 2))
      }
    }).catch(() => { if (active) setTypesFailed(true) })
    return () => { active = false }
  }, [seed, attempt])

  function chooseStrategy(event) {
    const next = types.find(item => item.name === event.target.value)
    setStrategyType(next.name)
    const defaults = next.name === seed?.strategy_type ? seedParams : next.default_params
    setParams(JSON.stringify(defaults ?? {}, null, 2))
    setParamsErr(null)
    setErr(null)
  }

  async function submit(event) {
    event.preventDefault()
    if (!strategy || submitting) return
    setErr(null); setParamsErr(null)
    if (!name.trim()) return setErr('Enter a backtest name.')
    if (!tickers.length) return setErr('Enter at least one symbol.')
    if (new Set(tickers).size !== tickers.length) return setErr('Each backtest symbol must be unique.')
    if (singleSymbol && tickers.length !== 1) return setErr('This strategy requires exactly one symbol.')
    if (strategy.portfolio && tickers.length < 2) return setErr('Portfolio ranking requires at least two symbols.')
    if (mixedCurrency) return setErr('Use separate simulations for US and Indian symbols. Currency conversion is not modeled.')
    if (endDate <= startDate) return setErr('End date must be after the start date.')
    let parsedParams
    try { parsedParams = JSON.parse(params) }
    catch { setParamsErr('Invalid JSON'); return }
    if (parsedParams === null || typeof parsedParams !== 'object' || Array.isArray(parsedParams)) { setParamsErr('Must be a JSON object'); return }
    if (COST_KEYS.some(key => Object.hasOwn(parsedParams, key))) {
      return setParamsErr(strategy.options ? 'Options simulations do not model trading costs.' : 'Enter slippage and commissions in the cost fields only.')
    }
    if (!strategy.options) {
      for (const [key, val] of [['slippage_bps', slippage], ['commission_per_trade', commFlat], ['commission_pct', commPct]]) {
        if (String(val).trim() !== '') parsedParams[key] = Number(val)
      }
    }
    setSubmitting(true)
    try {
      await api.createBacktest({
        name: name.trim(), strategy_type: strategy.name,
        symbols: tickers,
        params: parsedParams,
        start_date: new Date(startDate).toISOString(),
        end_date: new Date(endDate).toISOString(),
        initial_capital: capital,
      })
      onCreated()
    } catch (e2) {
      setErr(e2.message)
      toast.apiError(e2, 'Failed to create backtest')
    } finally { setSubmitting(false) }
  }

  return (
    <Modal
      icon={BarChart3}
      title={seed ? 'Duplicate Backtest' : 'New Backtest'}
      subtitle="Historical simulation"
      size="lg"
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button variant="primary" type="submit" form="backtest-form" disabled={submitting || !strategy}>
            {submitting ? 'Queueing…' : 'Run Backtest'}
          </Button>
        </>
      }
    >
      <form id="backtest-form" onSubmit={submit} className="space-y-3">
        <FormField label="Name" htmlFor="backtest-name">
          <Input id="backtest-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={200} required autoFocus placeholder="e.g. SMA 20/50 SPY" />
        </FormField>
        <FormField label="Strategy" htmlFor="backtest-strategy">
          <Select id="backtest-strategy" value={strategyType} onChange={chooseStrategy} disabled={!types.length} required>
            {!strategy && <option value={strategyType} disabled>{types.length ? `${strategyType} (unavailable)` : typesFailed ? 'Unavailable' : 'Loading...'}</option>}
            {types.map((t) => <option key={t.name} value={t.name}>{t.name}</option>)}
          </Select>
        </FormField>
        {typesFailed && <Alert variant="error" title="Strategies unavailable">
          <Button type="button" icon={RefreshCw} onClick={() => { setTypesFailed(false); setAttempt(value => value + 1) }}>Retry</Button>
        </Alert>}
        <FormField label={singleSymbol ? 'Symbol' : 'Symbols'} htmlFor="backtest-symbols" hint={singleSymbol ? 'One underlying only' : strategy?.portfolio ? 'Two or more distinct tickers' : 'Comma-separated tickers'}>
          <Input id="backtest-symbols" mono className="uppercase" value={symbols} onChange={(e) => setSymbols(e.target.value)} required />
        </FormField>
        <div className="grid grid-cols-2 gap-3">
          <FormField label="Start" htmlFor="backtest-start"><Input id="backtest-start" mono type="date" required value={startDate} onChange={(e) => setStartDate(e.target.value)} /></FormField>
          <FormField label="End" htmlFor="backtest-end"><Input id="backtest-end" mono type="date" required value={endDate} onChange={(e) => setEndDate(e.target.value)} /></FormField>
        </div>
        {strategy?.event && <Alert variant="warn">Earnings dates are estimates based on quarter-end plus a fixed lag. A surprise may not have been public on the modeled date.</Alert>}
        <FormField label={`Initial Capital (${currency})`} htmlFor="backtest-capital">
          <Input id="backtest-capital" mono type="number" required min="0.01" step="0.01" value={capital} onChange={(e) => setCapital(e.target.value)} />
        </FormField>
        {strategy?.options ? <Alert>Black-Scholes model prices, not historical option quotes. Each contract requires cash for 100 shares or the full put strike obligation. No slippage or commissions.</Alert> : (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <FormField label="Slippage (bps)" htmlFor="backtest-slippage">
            <Input id="backtest-slippage" mono type="number" min="0" max="500" step="any" placeholder="Server default" value={slippage} onChange={(e) => setSlippage(e.target.value)} />
          </FormField>
          <FormField label={`Commission (${currency})`} htmlFor="backtest-flat" hint="Flat, per fill">
            <Input id="backtest-flat" mono type="number" min="0" max="1000" step="any" placeholder="Server default" value={commFlat} onChange={(e) => setCommFlat(e.target.value)} />
          </FormField>
          <FormField label="Commission (%)" htmlFor="backtest-percent" hint="Of trade value, per fill">
            <Input id="backtest-percent" mono type="number" min="0" max="5" step="any" placeholder="Server default" value={commPct} onChange={(e) => setCommPct(e.target.value)} />
          </FormField>
        </div>)}
        <FormField label="Parameters (JSON)" htmlFor="backtest-params" error={paramsErr}>
          <Textarea id="backtest-params" mono rows={5} disabled={!strategy} value={params} onChange={(e) => setParams(e.target.value)} />
        </FormField>
        {err && <Alert variant="error">{err}</Alert>}
      </form>
    </Modal>
  )
}
