import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Boxes, RefreshCw, Plus, RotateCcw, Star, X, Loader2 } from 'lucide-react'
import { api } from '../lib/api'
import { toast } from '../lib/toast'
import {
  PageShell, PageHeader, Card, SectionHeader, Button, IconButton, Input, Select,
  Pill, TabStrip, DataTable, DataCell, Alert, SkeletonRows,
} from '../components/ui/primitives'
import EmptyState from '../components/ui/EmptyState'
import { useSymbolContextMenu } from '../components/ui/ContextMenu'
import { useSymbol } from '../lib/SymbolContext'
import { fmtBig, fmtSignedPct, signClass } from '../components/ui/format'

const PERIODS = [
  ['1d', '1D'], ['1w', '1W'], ['1m', '1M'], ['3m', '3M'], ['ytd', 'YTD'],
]

// Valuation / growth columns for the cross-subsector comparison.
// better: which direction is "good" for the best/worst tint (null = no tint).
const METRICS = [
  { key: 'pe',           label: 'P/E',        kind: 'x',   better: 'low'  },
  { key: 'fwd_pe',       label: 'Fwd P/E',    kind: 'x',   better: 'low'  },
  { key: 'ps',           label: 'P/S',        kind: 'x',   better: 'low'  },
  { key: 'ev_ebitda',    label: 'EV/EBITDA',  kind: 'x',   better: 'low'  },
  { key: 'rev_growth',   label: 'Rev growth', kind: 'pct', better: 'high' },
  { key: 'eps_growth',   label: 'EPS growth', kind: 'pct', better: 'high' },
  { key: 'gross_margin', label: 'Gross mgn',  kind: 'pct', better: 'high' },
  { key: 'op_margin',    label: 'Op mgn',     kind: 'pct', better: 'high' },
]

const fmtX = (v) => (v == null ? '—' : `${Number(v).toFixed(1)}x`)
const fmtFrac = (v) => (v == null ? '—' : `${(Number(v) * 100).toFixed(1)}%`)
const fmtMetric = (m, v) => (m.kind === 'x' ? fmtX(v) : fmtFrac(v))

function Chg({ v, d = 2 }) {
  return <DataCell value={v} signed percent decimals={d} />
}

// ── Performance tile ────────────────────────────────────────────
function Tile({ s, active, onClick }) {
  const d1 = s.performance['1d']
  const tint = d1 == null ? '' : d1 >= 0 ? 'border-up/30' : 'border-down/30'
  return (
    <button
      onClick={onClick}
      className={`text-left card-surface card-surface-hover transition p-3.5 border ${
        active ? 'border-accent/60 ring-1 ring-accent/40' : tint || 'border-white/[0.06]'
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="text-sm font-semibold text-ink-1 leading-snug">{s.name}</div>
          {s.adjacent && (
            <div className="text-2xs text-ink-4 mt-0.5">GICS: {s.gics_sector}</div>
          )}
        </div>
        <div className={`text-lg font-mono tabular font-semibold shrink-0 ${signClass(d1)}`}>
          {fmtSignedPct(d1)}
        </div>
      </div>
      <div className="grid grid-cols-4 gap-1 mt-3">
        {PERIODS.slice(1).map(([k, label]) => (
          <div key={k}>
            <div className="text-2xs uppercase tracking-wider text-ink-4">{label}</div>
            <div className={`text-xs font-mono tabular ${signClass(s.performance[k])}`}>
              {fmtSignedPct(s.performance[k], 1)}
            </div>
          </div>
        ))}
      </div>
      <div className="flex items-center justify-between mt-3 text-2xs text-ink-4">
        <span>{s.names} names</span>
        <span className="font-mono tabular">{fmtBig(s.market_cap.total)}</span>
      </div>
    </button>
  )
}

// ── Valuation / growth comparison ───────────────────────────────
function Comparison({ rows, selected, onSelect }) {
  const [sort, setSort] = useState({ key: 'name', dir: 'asc' })

  // Best / worst value per metric column, for the cell tint.
  const extremes = useMemo(() => {
    const out = {}
    for (const m of METRICS) {
      const vals = rows.map((r) => r.median[m.key]).filter((v) => v != null)
      if (vals.length > 1) out[m.key] = { min: Math.min(...vals), max: Math.max(...vals) }
    }
    return out
  }, [rows])

  function tint(m, v) {
    const e = extremes[m.key]
    if (!e || v == null || e.min === e.max) return ''
    const good = m.better === 'low' ? e.min : e.max
    const bad = m.better === 'low' ? e.max : e.min
    if (v === good) return 'text-up font-semibold'
    if (v === bad) return 'text-down'
    return ''
  }

  const getVal = (r, key) => {
    if (key === 'name') return r.name
    if (key === 'names') return r.names
    if (key === 'cap_total') return r.market_cap.total
    if (key === 'cap_median') return r.market_cap.median
    return r.median[key]
  }
  const sorted = useMemo(() => {
    const have = rows.filter((r) => getVal(r, sort.key) != null)
    const lack = rows.filter((r) => getVal(r, sort.key) == null)
    have.sort((a, b) => {
      const av = getVal(a, sort.key), bv = getVal(b, sort.key)
      const c = typeof av === 'string' ? av.localeCompare(bv) : av - bv
      return sort.dir === 'asc' ? c : -c
    })
    return [...have, ...lack]
  }, [rows, sort])

  const cover = (r, key) => `${r.coverage[key]}/${r.names} names reporting`

  const columns = [
    { key: 'name', label: 'Subsector', sortable: true,
      render: (r) => <span className={selected === r.slug ? 'text-accent font-semibold' : 'text-ink-1'}>{r.name}</span> },
    { key: 'names', label: 'Names', align: 'right', mono: true, sortable: true, render: (r) => r.names },
    { key: 'cap_total', label: 'Total cap', align: 'right', mono: true, sortable: true,
      render: (r) => fmtBig(r.market_cap.total) },
    { key: 'cap_median', label: 'Median cap', align: 'right', mono: true, sortable: true,
      render: (r) => fmtBig(r.market_cap.median) },
    ...METRICS.map((m) => ({
      key: m.key, label: m.label, align: 'right', mono: true, sortable: true,
      render: (r) => (
        <span title={cover(r, m.key)} className={tint(m, r.median[m.key])}>
          {fmtMetric(m, r.median[m.key])}
        </span>
      ),
    })),
  ]

  return (
    <Card className="overflow-hidden">
      <SectionHeader icon={Boxes} title="Valuation & growth — median per subsector"
        action={<span className="text-2xs text-ink-4">green = best, red = worst in column · multiples ex-negatives</span>} />
      <DataTable
        columns={columns}
        rows={sorted}
        sortField={sort.key}
        sortDir={sort.dir}
        onSort={(key) => setSort((s) => s.key === key
          ? { key, dir: s.dir === 'asc' ? 'desc' : 'asc' }
          : { key, dir: key === 'name' ? 'asc' : 'desc' })}
        getRowKey={(r) => r.slug}
        onRowClick={(r) => onSelect(r.slug)}
        selectable={false}
      />
    </Card>
  )
}

// ── Page ─────────────────────────────────────────────────────────
export default function Subsectors() {
  const navigate = useNavigate()
  const { setSymbol } = useSymbol()
  const ctx = useSymbolContextMenu()

  const [isAdmin, setIsAdmin] = useState(false)
  const [taxonomy, setTaxonomy] = useState(null)
  const [sectorSlug, setSectorSlug] = useState('technology')
  const [summary, setSummary] = useState(null)
  const [summaryErr, setSummaryErr] = useState(null)
  const [tileSort, setTileSort] = useState('default')
  const [selected, setSelected] = useState(null)
  const [detail, setDetail] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [sort, setSort] = useState({ key: 'market_cap', dir: 'desc' })
  const [newSym, setNewSym] = useState('')
  const [busy, setBusy] = useState(false)
  const summaryReq = useRef(0)
  const detailReq = useRef(0)

  useEffect(() => {
    api.getMe().then((m) => setIsAdmin(m?.role === 'admin')).catch(() => {})
    api.getSubsectorTaxonomy().then(setTaxonomy).catch((e) => setSummaryErr(e.message))
  }, [])

  const loadSummary = useCallback(async () => {
    const id = ++summaryReq.current
    try {
      const d = await api.getSubsectorSummary(sectorSlug === 'all' ? {} : { sector: sectorSlug })
      if (id === summaryReq.current) { setSummary(d); setSummaryErr(null) }
    } catch (e) {
      if (id === summaryReq.current) setSummaryErr(e.message)
    }
  }, [sectorSlug])

  useEffect(() => { setSummary(null); loadSummary() }, [loadSummary])

  const loadDetail = useCallback(async (slug = selected) => {
    if (!slug) return
    const id = ++detailReq.current
    setDetailLoading(true)
    try {
      const d = await api.getSubsector(slug, sort.key, sort.dir)
      if (id === detailReq.current) setDetail(d)
    } catch (e) {
      if (id === detailReq.current) toast.error('Could not load subsector', { description: e.message })
    } finally {
      if (id === detailReq.current) setDetailLoading(false)
    }
  }, [selected, sort.key, sort.dir])

  // Pick the first subsector when the sector (or the data) changes.
  useEffect(() => {
    if (!summary?.subsectors?.length) return
    if (!summary.subsectors.some((s) => s.slug === selected)) setSelected(summary.subsectors[0].slug)
  }, [summary])

  useEffect(() => { setDetail(null) }, [selected])
  useEffect(() => { loadDetail() }, [loadDetail])

  // Fundamentals fill in on the server in the background; keep asking until done.
  const pending = Math.max(summary?.fundamentals_pending || 0, detail?.fundamentals_pending || 0)
  useEffect(() => {
    if (!pending) return
    const t = setTimeout(() => { loadSummary(); loadDetail() }, 5000)
    return () => clearTimeout(t)
  }, [pending, summary, detail])

  function refreshAll() { loadSummary(); loadDetail() }

  async function addSymbol(e) {
    e.preventDefault()
    const symbols = newSym.split(/[\s,]+/).map((s) => s.trim().toUpperCase()).filter(Boolean)
    if (!symbols.length) return
    setBusy(true)
    try {
      const r = await api.addSubsectorSymbols(selected, symbols)
      if (r.skipped?.length) toast.info?.(`Already in list: ${r.skipped.join(', ')}`)
      setNewSym('')
      await Promise.all([loadDetail(), loadSummary()])
    } catch (err) {
      toast.error('Could not add', { description: err.message })
    } finally { setBusy(false) }
  }

  async function removeSymbol(sym) {
    setBusy(true)
    try {
      await api.removeSubsectorSymbol(selected, sym)
      await Promise.all([loadDetail(), loadSummary()])
    } catch (err) {
      toast.error('Could not remove', { description: err.message })
    } finally { setBusy(false) }
  }

  async function restoreDefaults() {
    setBusy(true)
    try {
      const r = await api.restoreSubsectorDefaults(selected)
      toast.success(`Restored ${r.restored.length} default${r.restored.length === 1 ? '' : 's'}`)
      await Promise.all([loadDetail(), loadSummary()])
    } catch (err) {
      toast.error('Could not restore', { description: err.message })
    } finally { setBusy(false) }
  }

  async function copyToWatchlist() {
    try {
      await api.createWatchlist({ name: detail.name, symbols: detail.constituents.map((c) => c.symbol) })
      toast.success('Copied to your watchlists', { description: detail.name })
    } catch (err) {
      toast.error('Could not copy', { description: err.message })
    }
  }

  const openSymbol = (sym) => { setSymbol(sym); navigate(`/stocks?symbol=${sym}`) }

  // Tiles: group by industry group (tech), optionally re-ordered by a window.
  const tiles = useMemo(() => {
    const list = [...(summary?.subsectors || [])]
    if (tileSort !== 'default') {
      const val = (s) => (tileSort === 'cap' ? s.market_cap.total : s.performance[tileSort])
      list.sort((a, b) => (val(b) ?? -Infinity) - (val(a) ?? -Infinity))
      return [{ group: null, items: list }]
    }
    const groups = []
    for (const s of list) {
      const g = (sectorSlug === 'all' ? s.sector_name : s.group) || null
      let bucket = groups.find((x) => x.group === g)
      if (!bucket) { bucket = { group: g, items: [] }; groups.push(bucket) }
      bucket.items.push(s)
    }
    return groups
  }, [summary, tileSort, sectorSlug])

  const detailCols = [
    { key: 'symbol', label: 'Symbol', sortable: true,
      render: (r) => (
        <div className="flex items-center gap-2" onContextMenu={(e) => ctx.onContextMenu(e, r.symbol)}>
          <button onClick={() => openSymbol(r.symbol)}
            className="font-mono font-semibold text-ink-1 hover:text-accent transition">{r.symbol}</button>
          <span className="text-2xs text-ink-4 truncate max-w-[150px]">{r.name}</span>
          {!r.is_default && <Pill variant="info">added</Pill>}
          {r.reporting_currency && (
            <span title={`Reports in ${r.reporting_currency}. Market cap, P/S and EV/EBITDA are hidden when the data source can't give them in USD.`}>
              <Pill variant="warn">{r.reporting_currency}</Pill>
            </span>
          )}
        </div>
      ) },
    { key: 'price', label: 'Price', align: 'right', mono: true, sortable: true,
      render: (r) => (r.price == null ? '—' : r.price.toFixed(2)) },
    ...PERIODS.map(([k, label]) => ({
      key: `change_${k}`, label, align: 'right', mono: true, sortable: true,
      render: (r) => <Chg v={r[`change_${k}`]} />,
    })),
    { key: 'market_cap', label: 'Mkt cap', align: 'right', mono: true, sortable: true,
      render: (r) => fmtBig(r.market_cap) },
    ...METRICS.slice(0, 6).map((m) => ({
      key: m.key, label: m.label, align: 'right', mono: true, sortable: true,
      render: (r) => fmtMetric(m, r[m.key]),
    })),
    ...(isAdmin ? [{
      key: '_rm', label: '', align: 'right',
      render: (r) => (
        <IconButton icon={X} label={`Remove ${r.symbol}`} size="sm" disabled={busy}
          onClick={(e) => { e.stopPropagation(); removeSymbol(r.symbol) }} />
      ),
    }] : []),
  ]

  const sectors = taxonomy?.sectors || []
  const tabs = [...sectors.map((s) => [s.slug, s.name]), ['all', 'All sectors']]

  return (
    <PageShell padded fluid={false}>
      <PageHeader
        icon={Boxes}
        title="Subsectors"
        subtitle="Subsector watchlists per sector — compare performance, size, valuation and growth"
        actions={
          <Button icon={RefreshCw} onClick={refreshAll}>Refresh</Button>
        }
      />

      <div className="overflow-x-auto mb-4 [&_button]:whitespace-nowrap">
        <TabStrip tabs={tabs} active={sectorSlug} onChange={setSectorSlug} />
      </div>

      {summaryErr && <Alert variant="error" className="mb-4">{summaryErr}</Alert>}
      {summary?.price_error && (
        <Alert variant="warn" className="mb-4" title="Price feed unavailable">
          Performance columns are blank until the broker's market-data feed responds.
        </Alert>
      )}
      {pending > 0 && (
        <div className="flex items-center gap-2 text-xs text-ink-3 mb-4">
          <Loader2 size={13} className="animate-spin text-accent" />
          Loading fundamentals for {pending} more name{pending === 1 ? '' : 's'} — valuation and market-cap figures fill in as they arrive.
        </div>
      )}

      {/* Performance tiles */}
      <div className="flex items-center justify-between mb-2">
        <h2 className="text-2xs font-semibold text-ink-2 uppercase tracking-[0.14em]">
          Subsector performance <span className="normal-case tracking-normal text-ink-4 font-normal">· equal-weight average</span>
        </h2>
        <Select value={tileSort} onChange={(e) => setTileSort(e.target.value)} className="!py-1 !text-xs max-w-[190px]">
          <option value="default">Group by industry</option>
          {PERIODS.map(([k, l]) => <option key={k} value={k}>Rank by {l}</option>)}
          <option value="cap">Rank by total market cap</option>
        </Select>
      </div>

      {!summary ? (
        <Card className="p-5 mb-5"><SkeletonRows count={4} cols={4} /></Card>
      ) : (
        <div className="space-y-4 mb-5">
          {tiles.map((g) => (
            <div key={g.group || 'all'}>
              {g.group && (
                <div className="text-2xs text-ink-4 uppercase tracking-wider mb-1.5">{g.group}</div>
              )}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3">
                {g.items.map((s) => (
                  <Tile key={s.slug} s={s} active={selected === s.slug} onClick={() => setSelected(s.slug)} />
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Valuation / growth comparison */}
      {summary && summary.subsectors.length > 0 && (
        <div className="mb-5">
          <Comparison rows={summary.subsectors} selected={selected} onSelect={setSelected} />
        </div>
      )}

      {/* Selected subsector watchlist */}
      <Card className="overflow-hidden">
        {!detail ? (
          selected ? <div className="p-5"><SkeletonRows count={6} cols={8} /></div>
            : <EmptyState icon={Boxes} title="Select a subsector" body="Pick a tile above to see its watchlist." />
        ) : (
          <>
            <div className="px-4 py-3 border-b border-white/[0.06] flex items-center gap-3 flex-wrap">
              <div className="min-w-0 flex-1">
                <h2 className="font-display font-semibold text-ink-1 truncate">{detail.name}</h2>
                <div className="text-2xs text-ink-4">
                  {detail.sector_name}{detail.group ? ` · ${detail.group}` : ''} · {detail.constituents.length} names
                  {detail.adjacent ? ` · official GICS sector: ${detail.gics_sector}` : ''}
                </div>
              </div>
              {detailLoading && <Loader2 size={14} className="animate-spin text-ink-4" />}
              <Button size="sm" icon={Star} onClick={copyToWatchlist}>Copy to my watchlists</Button>
              {isAdmin && detail.removed_defaults.length > 0 && (
                <Button size="sm" icon={RotateCcw} onClick={restoreDefaults} disabled={busy}>
                  Restore {detail.removed_defaults.length} default{detail.removed_defaults.length === 1 ? '' : 's'}
                </Button>
              )}
              {isAdmin && (
                <form onSubmit={addSymbol} className="flex items-center gap-1.5">
                  <Input mono placeholder="Add ticker(s)" value={newSym}
                    onChange={(e) => setNewSym(e.target.value)} className="!py-1.5 !text-xs w-36" />
                  <Button size="sm" variant="primary" icon={Plus} type="submit" disabled={busy || !newSym.trim()}>Add</Button>
                </form>
              )}
            </div>
            <DataTable
              columns={detailCols}
              rows={detail.constituents}
              sortField={sort.key}
              sortDir={sort.dir}
              onSort={(key) => setSort((s) => s.key === key
                ? { key, dir: s.dir === 'asc' ? 'desc' : 'asc' }
                : { key, dir: key === 'symbol' ? 'asc' : 'desc' })}
              getRowKey={(r) => r.symbol}
              emptyText="No symbols in this subsector"
              selectable={false}
            />
          </>
        )}
      </Card>
      {ctx.menu}
    </PageShell>
  )
}
