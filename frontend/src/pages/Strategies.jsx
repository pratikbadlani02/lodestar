import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Plus, Play, Pause, Trash2, Bot, Copy, Filter, BarChart3, Search,
} from 'lucide-react'
import { api } from '../lib/api'
import { toast } from '../lib/toast'
import { useStore, selectControl, selectHealth, selectStrategies, selectStrategiesLoaded } from '../lib/store'
import {
  PageShell, PageHeader, Card, Button, IconButton, Modal,
  Input, Select, Textarea, FormField, Alert, StatusBadge, SkeletonRows, Pill,
} from '../components/ui/primitives'
import EmptyState from '../components/ui/EmptyState'
import ListLoadError from '../components/ui/ListLoadError'

const STATUS_FILTERS = [
  { id: 'all',      label: 'All' },
  { id: 'active',   label: 'Active' },
  { id: 'paused',   label: 'Paused' },
  { id: 'disabled', label: 'Disabled' },
]

function MonitorStatus() {
  const health = useStore(selectHealth)
  const coverage = useStore(selectControl)?.monitor_coverage
  const monitor = health?.checks?.position_monitor
  const [expired, setExpired] = useState(false)
  const last = Date.parse(monitor?.last_run_at)
  useEffect(() => {
    const remaining = last + 90000 - Date.now()
    setExpired(!(remaining > 0))
    if (remaining > 0) {
      const timer = setTimeout(() => setExpired(true), remaining)
      return () => clearTimeout(timer)
    }
  }, [last])
  const status = !monitor ? 'unavailable' : expired && monitor.status === 'ok' ? 'stale' : monitor.status
  const label = { ok: 'Check completed', unknown: 'Awaiting first check', stale: 'Check overdue', fail: 'Check failed' }[status]
  const matched = status === 'ok' && coverage && coverage.last_run_at === monitor.last_run_at
  const uncovered = matched && coverage.checked < coverage.positions
  return (
    <div role="status" className="mb-3 flex flex-wrap gap-x-3 gap-y-1 text-xs">
      <span className="text-ink-3">US exit monitor</span>
      <span className={matched && !uncovered ? 'text-up' : 'text-warn'}>{label || 'Status unavailable'}</span>
      {status === 'ok' && <span className={uncovered ? 'text-warn' : 'text-ink-3'}>
        {!matched ? 'Coverage unavailable' : coverage.positions === 0 ? 'No open positions' :
          `Exit rules checked for ${coverage.checked} of ${coverage.positions} positions`}
      </span>}
      {Number.isFinite(last) && <time className="text-ink-4" dateTime={monitor.last_run_at}>{new Date(last).toLocaleString()}</time>}
    </div>
  )
}

export default function Strategies() {
  const navigate = useNavigate()
  const strategies = useStore(selectStrategies)
  const hasBoot = useStore(selectStrategiesLoaded)
  const loadFailed = useStore(state => state.strategiesError)
  const [available, setAvailable] = useState([])
  const [showCreate, setShowCreate] = useState(false)
  const [createSeed, setCreateSeed] = useState(null)
  const [filter, setFilter] = useState('all')
  const [query, setQuery] = useState('')
  const [pendingDelete, setPendingDelete] = useState(null)
  const [admin, setAdmin] = useState(false)
  const [pendingActivation, setPendingActivation] = useState(null)
  const [reviewed, setReviewed] = useState(false)
  const [busyIds, setBusyIds] = useState(new Set())

  useEffect(() => {
    useStore.getState().loadStrategies()
    api.getMe().then(user => setAdmin(user.role === 'admin')).catch(() => setAdmin(false))
    api.listStrategyTypes().then(setAvailable).catch(() => {})
  }, [])

  function setBusy(id, on) {
    setBusyIds((s) => {
      const next = new Set(s)
      if (on) next.add(id); else next.delete(id)
      return next
    })
  }

  useEffect(() => {
    if (loadFailed) {
      setPendingActivation(null)
      setPendingDelete(null)
      setReviewed(false)
    }
  }, [loadFailed])

  async function changeStatus(s, nextStatus) {
    if (nextStatus === 'active' && (!reviewed || loadFailed)) return
    setBusy(s.id, true)
    try {
      await api.updateStrategy(s.id, nextStatus === 'active' ? { status: 'active', paper_reviewed: true } : { status: 'paused' })
      setPendingActivation(null)
      toast.success(`${s.name} ${nextStatus === 'active' ? 'activated' : 'paused'}`)
      useStore.getState().loadStrategies()
    } catch (e) { toast.apiError(e, 'Update failed') }
    finally { setBusy(s.id, false) }
  }

  async function doDelete(s) {
    setBusy(s.id, true)
    try {
      await api.deleteStrategy(s.id)
      toast.success(`Deleted "${s.name}"`)
      useStore.getState().loadStrategies()
    } catch (e) { toast.apiError(e, 'Delete failed') }
    finally { setBusy(s.id, false); setPendingDelete(null) }
  }

  function duplicate(s) {
    setCreateSeed({
      name: `${s.name} (copy)`,
      strategy_type: s.strategy_type,
      symbols: s.symbols.join(', '),
      position_size_pct: String(s.position_size_pct ?? '5.00'),
      params: JSON.stringify(s.params || {}, null, 2),
    })
    setShowCreate(true)
  }

  async function pauseAll() {
    const targets = strategies.filter(strategy => strategy.status === 'active')
    const results = await Promise.allSettled(
      targets.map(strategy => api.updateStrategy(strategy.id, { status: 'paused' }))
    )
    const ok = results.filter((r) => r.status === 'fulfilled').length
    if (ok === targets.length) toast.success(`${ok} paused`)
    else toast.error(`Only ${ok} of ${targets.length} confirmed paused`)
    useStore.getState().loadStrategies()
  }

  // Filter + search
  const filtered = useMemo(() => {
    return strategies.filter((s) => {
      if (filter !== 'all' && s.status !== filter) return false
      if (query) {
        const q = query.toLowerCase()
        if (!s.name.toLowerCase().includes(q) &&
            !s.strategy_type.toLowerCase().includes(q) &&
            !s.symbols.join(',').toLowerCase().includes(q)) return false
      }
      return true
    })
  }, [strategies, filter, query])

  return (
    <PageShell>
      <PageHeader
        icon={Bot}
        title="Strategies"
        subtitle="Strategy exits are monitored by Lodestar, not held at the broker. Checks pause when the service sleeps or is offline."
        actions={admin &&
          <div className="flex flex-wrap items-center gap-2">
            {strategies.some(strategy => strategy.status === 'active') && (
              <Button variant="ghost" icon={Pause} onClick={pauseAll}>{loadFailed ? 'Pause listed strategies' : 'Pause all'}</Button>
            )}
            <Button variant="primary" icon={Plus} onClick={() => { setCreateSeed(null); setShowCreate(true) }}>
              New Strategy
            </Button>
          </div>
        }
      />

      <MonitorStatus />
      {loadFailed && <ListLoadError name="Strategies" stale={strategies.length > 0} retry={useStore.getState().loadStrategies} />}

      {/* Filter + search */}
      {strategies.length > 0 && (
        <Card className="px-3 py-2.5 mb-3 flex items-center gap-2 flex-wrap">
          <Filter size={11} className="text-ink-5 shrink-0" />
          {STATUS_FILTERS.map((s) => {
            const n = s.id === 'all' ? strategies.length : strategies.filter((x) => x.status === s.id).length
            return (
              <button
                key={s.id}
                onClick={() => setFilter(s.id)}
                className={`text-2xs px-2.5 py-1 rounded-md border transition ${
                  filter === s.id
                    ? 'bg-accent/15 border-accent/40 text-accent'
                    : 'bg-white/[0.04] border-white/[0.06] text-ink-3 hover:text-ink-1 hover:bg-white/[0.08]'
                }`}
              >
                {s.label} <span className="font-mono tabular ml-0.5 opacity-80">{n}</span>
              </button>
            )
          })}
          <div className="ml-auto flex items-center gap-2 min-w-[200px]">
            <Search size={11} className="text-ink-5" />
            <Input
              className="!py-1 !text-xs"
              placeholder="Filter by name, type, symbol…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
        </Card>
      )}

      {!hasBoot ? (
        <Card className="p-6"><SkeletonRows count={4} cols={4} /></Card>
      ) : strategies.length === 0 ? !loadFailed && (
        <Card>
          <EmptyState
            icon={Bot}
            title="No strategies yet"
            body="Create a strategy to define entry/exit rules, symbols, and position sizing. Strategies always start paused so you can review them first."
            action={admin ? () => setShowCreate(true) : undefined}
            actionLabel={admin ? 'New Strategy' : undefined}
          />
        </Card>
      ) : filtered.length === 0 ? (
        <Card>
          <EmptyState
            icon={Filter}
            title="No strategies match"
            body={`No ${filter === 'all' ? '' : filter} strategies${query ? ` matching "${query}"` : ''}.`}
            action={() => { setFilter('all'); setQuery('') }}
            actionLabel="Clear filters"
          />
        </Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
          {filtered.map((s) => (
            <StrategyCard
              key={s.id}
              s={s}
              busy={busyIds.has(s.id)}
              stale={loadFailed}
              admin={admin}
              onToggle={() => {
                if (s.status === 'active') return changeStatus(s, 'paused')
                setReviewed(false)
                setPendingActivation(s)
              }}
              onDuplicate={() => duplicate(s)}
              onDelete={() => setPendingDelete(s)}
              onBacktest={() => navigate(`/backtests?seed=${s.id}`)}
            />
          ))}
        </div>
      )}

      {showCreate && (
        <CreateModal
          types={available}
          seed={createSeed}
          onClose={() => { setShowCreate(false); setCreateSeed(null) }}
          onCreated={() => {
            setShowCreate(false); setCreateSeed(null)
            useStore.getState().loadStrategies()
            toast.success('Strategy created (paused)')
          }}
        />
      )}

      {pendingActivation && <Modal icon={Play} title="Review paper activation" size="sm"
        onClose={() => setPendingActivation(null)}
        footer={<>
          <Button variant="ghost" onClick={() => setPendingActivation(null)}>Cancel</Button>
          <Button variant="primary" disabled={!reviewed || busyIds.has(pendingActivation.id)}
            onClick={() => changeStatus(pendingActivation, 'active')}>Activate paper strategy</Button>
        </>}>
        <div className="space-y-3 text-sm break-words">
          <strong>{pendingActivation.name}</strong>
          <p>{pendingActivation.symbols.join(', ')} · {pendingActivation.position_size_pct}% per position · {pendingActivation.timeframe}</p>
          <ParamsTable params={pendingActivation.params} />
          <Alert variant="warn">This pauses other active strategies. When controls permit, automated paper orders may start on the next check. Existing orders and holdings remain open.</Alert>
          <label className="flex items-start gap-2"><input type="checkbox" checked={reviewed} onChange={event => setReviewed(event.target.checked)} />
            I reviewed costs, holdout results, historical universe membership and possible look-ahead bias.</label>
        </div>
      </Modal>}

      {pendingDelete && (
        <Modal
          icon={Trash2}
          title="Delete strategy?"
          size="sm"
          onClose={() => setPendingDelete(null)}
          footer={
            <>
              <Button variant="ghost" onClick={() => setPendingDelete(null)}>Cancel</Button>
              <Button variant="down" onClick={() => doDelete(pendingDelete)} disabled={busyIds.has(pendingDelete.id)}>
                Delete
              </Button>
            </>
          }
        >
          <p className="text-sm text-ink-2">
            Delete <span className="font-mono font-semibold text-ink-1">{pendingDelete.name}</span>?
            Open positions are not affected, but the strategy will stop placing new orders.
          </p>
        </Modal>
      )}
    </PageShell>
  )
}

// ── Strategy card ────────────────────────────────────────────────────
function StrategyCard({ s, admin, busy, stale, onToggle, onDuplicate, onDelete, onBacktest }) {
  const active = s.status === 'active'
  return (
    <Card hover className="p-5 relative">
      <div className="flex items-start justify-between gap-2 mb-3">
        <div className="min-w-0">
          <h3 className="font-display font-semibold text-ink-1 truncate">{s.name}</h3>
          <p className="text-2xs font-mono uppercase tracking-wider text-ink-4 mt-1">{s.strategy_type}</p>
        </div>
        <StatusBadge status={s.status} />
      </div>

      <div className="text-xs space-y-2.5 mb-4">
        <div className="flex gap-1 flex-wrap">
          {s.symbols.map((sym) => (
            <Pill key={sym} variant="neutral" className="font-mono">{sym}</Pill>
          ))}
        </div>
        <div className="flex items-center justify-between text-ink-4">
          <span>Position size</span>
          <span className="text-ink-2 font-mono tabular">{s.position_size_pct}% of equity</span>
        </div>

        {/* Pretty params table — replaces raw JSON dump */}
        <ParamsTable params={s.params} />
      </div>

      {admin && <div className="flex gap-1.5 pt-3 border-t border-white/[0.06]">
        <Button
          variant={active ? 'ghost' : 'up'}
          size="sm"
          className="flex-1"
          icon={active ? Pause : Play}
          disabled={busy || (stale && !active)}
          onClick={onToggle}
        >
          {active ? 'Pause' : 'Review activation'}
        </Button>
        <IconButton icon={BarChart3} label="Backtest with these params" size="md" onClick={onBacktest} />
        <IconButton icon={Copy}      label="Duplicate" size="md" onClick={onDuplicate} />
        <IconButton icon={Trash2}    label="Delete"    size="md" variant="danger" disabled={stale || busy} onClick={onDelete} />
      </div>}
    </Card>
  )
}

// ── Params display — table when shallow, fallback to JSON ──────────
function ParamsTable({ params }) {
  if (!params || typeof params !== 'object' || Object.keys(params).length === 0) {
    return <div className="text-2xs text-ink-5 italic">No parameters</div>
  }

  const entries = Object.entries(params)
  const allScalar = entries.every(([_, v]) => typeof v !== 'object' || v == null)

  if (!allScalar) {
    return (
      <details className="text-ink-4">
        <summary className="cursor-pointer hover:text-ink-2 transition select-none text-2xs">Show params</summary>
        <pre className="mt-1 text-[10px] font-mono bg-white/[0.03] border border-white/[0.06] rounded p-2 overflow-x-auto leading-relaxed">
          {JSON.stringify(params, null, 2)}
        </pre>
      </details>
    )
  }

  return (
    <div className="bg-white/[0.02] border border-white/[0.06] rounded-md overflow-hidden">
      <table className="w-full text-2xs">
        <tbody className="divide-y divide-white/[0.04]">
          {entries.map(([k, v]) => (
            <tr key={k}>
              <td className="px-2.5 py-1 text-ink-4 font-medium">{k}</td>
              <td className="px-2.5 py-1 text-right font-mono tabular text-ink-1">
                {typeof v === 'boolean' ? (v ? 'true' : 'false') : String(v)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function CreateModal({ types, seed, onClose, onCreated }) {
  const [name, setName] = useState(seed?.name || '')
  const [type, setType] = useState(seed?.strategy_type || types[0]?.name || '')
  const [symbols, setSymbols] = useState(seed?.symbols || 'AAPL,MSFT')
  const [size, setSize] = useState(seed?.position_size_pct || '5.00')
  const [paramsText, setParamsText] = useState(seed?.params || '')
  const [paramsError, setParamsError] = useState(null)
  const [err, setErr] = useState(null)
  const [submitting, setSubmitting] = useState(false)
  const current = types.find((t) => t.name === type)

  // Only auto-fill default params if we don't have a seed
  useEffect(() => {
    if (seed) return
    const c = types.find((t) => t.name === type)
    setParamsText(JSON.stringify(c?.default_params || {}, null, 2))
    setParamsError(null)
  }, [type, types, seed])

  async function submit(e) {
    e?.preventDefault?.()
    setErr(null); setParamsError(null)
    let parsedParams
    try { parsedParams = JSON.parse(paramsText) }
    catch { setParamsError('Invalid JSON'); return }
    setSubmitting(true)
    try {
      await api.createStrategy({
        name,
        strategy_type: type,
        symbols: symbols.split(',').map((s) => s.trim().toUpperCase()).filter(Boolean),
        params: parsedParams,
        position_size_pct: size,
      })
      onCreated()
    } catch (e2) {
      setErr(e2.message || 'Failed to create strategy')
      toast.apiError(e2, 'Create failed')
    } finally { setSubmitting(false) }
  }

  return (
    <Modal
      icon={Bot}
      title={seed ? 'Duplicate Strategy' : 'New Strategy'}
      subtitle="Strategies always start paused — activate them once you've reviewed the parameters"
      size="lg"
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button variant="up" onClick={submit} disabled={submitting}>
            {submitting ? 'Creating…' : 'Create (paused)'}
          </Button>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-4">
        <FormField label="Name">
          <Input value={name} onChange={(e) => setName(e.target.value)} required autoFocus placeholder="e.g. Momentum 5d" />
        </FormField>
        <FormField label="Strategy Type">
          <Select value={type} onChange={(e) => setType(e.target.value)}>
            {types.map((t) => (
              <option key={t.name} value={t.name}>{t.name} — {t.description}</option>
            ))}
          </Select>
        </FormField>
        <FormField label="Symbols" hint="Comma-separated tickers">
          <Input mono className="uppercase" value={symbols} onChange={(e) => setSymbols(e.target.value)} required />
        </FormField>
        <FormField label="Position Size" hint="Percent of total equity per position">
          <Input mono type="number" step="0.1" min="0.1" max="100" value={size} onChange={(e) => setSize(e.target.value)} />
        </FormField>
        {current && (
          <FormField label="Parameters (JSON)" error={paramsError}>
            <Textarea mono rows={6} value={paramsText} onChange={(e) => setParamsText(e.target.value)} />
          </FormField>
        )}
        {err && <Alert variant="error">{err}</Alert>}
      </form>
    </Modal>
  )
}
