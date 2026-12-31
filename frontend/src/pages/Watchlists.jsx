import { useEffect, useState, useCallback, useMemo, useRef } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import {
  Plus, X, RefreshCw, Star, Trash2, Pencil, Layers, Download, GripVertical, StickyNote,
  TrendingUp, TrendingDown, ChevronUp, ChevronDown, BarChart2, ShoppingCart, Loader2, PanelRight, Copy,
} from 'lucide-react'
import { api, DEFAULT_LIST_ID } from '../lib/api'
import { startPolling } from '../lib/polling'
import { WATCH_EVENT } from '../lib/marketDefaults'
import { toast } from '../lib/toast'
import { useOrderReview } from '../components/OrderReview'
import {
  PageShell, PageHeader, Card, Button, IconButton, Modal, Pill, TabStrip, Sparkline,
  Input, Textarea, Select, FormField, Alert, SkeletonRows,
} from '../components/ui/primitives'
import EmptyState from '../components/ui/EmptyState'
import { StockHover } from '../components/StockCard'
import Term from '../components/Term'
import { activeCurrency, fmtBig, fmtSignedPct, signClass } from '../components/ui/format'

function fmtPrice(n) {
  if (n === null || n === undefined) return '—'
  return `${activeCurrency()}${Number(n).toFixed(2)}`
}
function fmtVol(n) {
  if (!n) return '—'
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`
  if (n >= 1_000) return `${(n / 1_000).toFixed(0)}K`
  return String(n)
}


const VIEWS = [['quotes', 'Quotes'], ['performance', 'Performance'], ['valuation', 'Valuation & growth']]
const ALL_ID = 'all'
const TICKER_RE = /^[A-Z0-9][A-Z0-9.&-]{0,14}$/

const fmtX = (v) => (v == null ? '—' : `${Number(v).toFixed(1)}x`)
const fmtFrac = (v) => (v == null ? '—' : `${(Number(v) * 100).toFixed(1)}%`)

/** Split pasted text (commas, spaces, newlines, semicolons) into unique valid tickers. */
function parseTickers(text) {
  const tokens = text.toUpperCase().split(/[\s,;|]+/).filter(Boolean)
  const ok = [], bad = []
  for (const t of tokens) {
    if (!TICKER_RE.test(t)) bad.push(t)
    else if (!ok.includes(t)) ok.push(t)
  }
  return { ok, bad }
}

function downloadCsv(filename, headers, rows) {
  const esc = (v) => {
    if (v == null) return ''
    const t = String(v)
    return /[",\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t
  }
  const text = [headers, ...rows].map((r) => r.map(esc).join(',')).join('\n')
  const url = URL.createObjectURL(new Blob([text], { type: 'text/csv' }))
  const a = document.createElement('a')
  a.href = url; a.download = filename; a.click()
  URL.revokeObjectURL(url)
}

function SortIcon({ col, sort }) {
  if (sort.col !== col) return <ChevronUp size={10} className="text-ink-5 opacity-0 group-hover:opacity-100 transition" />
  return sort.dir === 'asc' ? <ChevronUp size={10} className="text-accent" /> : <ChevronDown size={10} className="text-accent" />
}

function Chg({ v, d = 2 }) {
  return <span className={`font-mono tabular ${signClass(v)}`}>{fmtSignedPct(v, d)}</span>
}

export default function Watchlists() {
  const navigate = useNavigate()
  const [lists, setLists] = useState([])
  const [selectedId, setSelectedId] = useState(null)
  const [quotes, setQuotes] = useState(null)
  const [quotesLoading, setQL] = useState(false)
  const [overview, setOverview] = useState(null)
  const [taxonomy, setTaxonomy] = useState(null)
  const [showCreate, setShowCreate] = useState(false)
  const [editItem, setEditItem] = useState(null)
  const [view, setView] = useState('quotes')
  const [sort, setSort] = useState({ col: null, dir: 'asc' })      // col null = your own order
  const [groupByTag, setGroupByTag] = useState(false)
  const [tradeSymbol, setTradeSymbol] = useState(null)
  const [loadingLists, setLoadingLists] = useState(true)
  const [addText, setAddText] = useState('')
  const [dragSym, setDragSym] = useState(null)
  const [overSym, setOverSym] = useState(null)
  const overviewReq = useRef(0)

  // "All lists" is a read-only roll-up of every list the user owns.
  const allList = useMemo(() => {
    const seen = new Set(); const symbols = []
    for (const l of lists) for (const s of l.symbols) if (!seen.has(s)) { seen.add(s); symbols.push(s) }
    return { id: ALL_ID, name: 'All lists', symbols, items: {}, readonly: true }
  }, [lists])
  const selected = selectedId === ALL_ID ? allList : lists.find((l) => l.id === selectedId) || null
  const readonly = !!selected?.readonly

  async function loadLists() {
    try {
      const data = await api.listWatchlists().catch(() => [])
      setLists(data)
      setSelectedId((cur) => cur ?? (data[0]?.id ?? null))
    } finally { setLoadingLists(false) }
  }

  const loadQuotes = useCallback(async () => {
    if (!selectedId) return
    setQL(true)
    try { setQuotes(await api.getWatchlistQuotes(selectedId)) }
    catch { setQuotes(null) }
    finally { setQL(false) }
  }, [selectedId, selected?.symbols?.length])

  const loadOverview = useCallback(async () => {
    if (!selectedId || !selected?.symbols?.length) { setOverview(null); return }
    const id = ++overviewReq.current
    try {
      const d = await api.getWatchlistOverview(selectedId)
      if (id === overviewReq.current) setOverview(d)
    } catch { if (id === overviewReq.current) setOverview(null) }
  }, [selectedId, selected?.symbols?.length])

  useEffect(() => { loadLists(); api.getSubsectorTaxonomy().then(setTaxonomy).catch(() => {}) }, [])
  // The side panel edits the default list in this browser; pick those changes up here.
  useEffect(() => {
    const sync = () => api.listWatchlists().then((data) => {
      const d = data.find((l) => l.id === DEFAULT_LIST_ID)
      if (d) setLists((ls) => (ls.some((l) => l.id === DEFAULT_LIST_ID)
        ? ls.map((l) => (l.id === DEFAULT_LIST_ID ? d : l)) : [d, ...ls]))
    }).catch(() => {})
    window.addEventListener(WATCH_EVENT, sync)
    return () => window.removeEventListener(WATCH_EVENT, sync)
  }, [])
  useEffect(() => {
    setQuotes(null)
    return startPolling(loadQuotes, 15000)       // pauses while the tab is hidden
  }, [loadQuotes])
  useEffect(() => {
    setOverview(null)
    return startPolling(loadOverview, 60000)
  }, [loadOverview])
  // Fundamentals fill in server-side; keep asking until they're all in.
  useEffect(() => {
    if (!overview?.fundamentals_pending) return
    const t = setTimeout(loadOverview, 5000)
    return () => clearTimeout(t)
  }, [overview])

  async function persist(patch) {
    try {
      const updated = await api.updateWatchlist(selected.id, patch)
      setLists((ls) => ls.map((l) => (l.id === updated.id ? updated : l)))
      return updated
    } catch (e) {
      toast.error('Could not save', { description: e.message })
      return null
    }
  }

  async function saveCopy() {
    try {
      const wl = await api.createWatchlist({ name: `${selected.name.replace(/ \(side panel\)$/, '')} (saved)`, symbols: selected.symbols, items: selected.items || {} })
      setLists((ls) => [...ls, wl]); setSelectedId(wl.id)
      toast.success('Saved a copy to your account', { description: 'It now syncs across devices; the side-panel list is unchanged.' })
    } catch (e) { toast.error('Could not save a copy', { description: e.message }) }
  }

  async function deleteList(id) {
    if (id === DEFAULT_LIST_ID) return
    if (!confirm('Delete this watchlist?')) return
    await api.deleteWatchlist(id)
    const next = lists.filter((l) => l.id !== id)
    setLists(next)
    if (selectedId === id) setSelectedId(next[0]?.id ?? null)
  }

  async function addSymbols(symbols, label) {
    const fresh = symbols.filter((s) => !selected.symbols.includes(s))
    if (!fresh.length) { toast.info(label ? `Nothing new in ${label}` : 'Already on this list'); return }
    const ok = await persist({ symbols: [...selected.symbols, ...fresh] })
    if (ok) toast.success(`Added ${fresh.length} symbol${fresh.length === 1 ? '' : 's'}`, label ? { description: label } : undefined)
  }

  function submitAdd(e) {
    e.preventDefault()
    const { ok, bad } = parseTickers(addText)
    if (bad.length) toast.warn(`Skipped invalid: ${bad.slice(0, 6).join(', ')}${bad.length > 6 ? '…' : ''}`)
    if (!ok.length) return
    setAddText('')
    addSymbols(ok)
  }

  async function addFromSubsector(slug) {
    if (!slug) return
    for (const sec of taxonomy?.sectors || []) {
      const sub = sec.subsectors.find((x) => x.slug === slug)
      if (sub) { await addSymbols(sub.symbols, sub.name); return }
    }
  }

  async function removeSymbol(sym) {
    await persist({ symbols: selected.symbols.filter((s) => s !== sym) })
  }

  async function saveItem(sym, data) {
    const items = { ...(selected.items || {}) }
    const clean = Object.fromEntries(Object.entries(data).filter(([, v]) => v !== '' && v != null))
    if (Object.keys(clean).length) items[sym] = clean; else delete items[sym]
    if (await persist({ items })) setEditItem(null)
  }

  function toggleSort(col) {
    // asc -> desc -> back to your own order
    setSort((s) => (s.col !== col ? { col, dir: 'asc' } : s.dir === 'asc' ? { col, dir: 'desc' } : { col: null, dir: 'asc' }))
  }

  // ── Rows: live quote + daily overview + the user's note/target/tag ──
  const ovBySym = useMemo(() => Object.fromEntries((overview?.rows || []).map((r) => [r.symbol, r])), [overview])
  const baseRows = useMemo(() => (selected?.symbols || []).map((sym) => {
    const q = quotes?.quotes?.[sym] || {}
    const ov = ovBySym[sym] || {}
    const item = selected.items?.[sym] || (readonly ? lists.map((l) => l.items?.[sym]).find(Boolean) : null) || {}
    const price = q.price ?? ov.price
    return {
      ...ov, ...q, symbol: sym, price,
      live_change: q.change_pct,
      name: ov.name, subsectors: ov.subsectors || [],
      tag: item.tag || '', note: item.note || '', target: item.target ?? null,
      target_gap: item.target && price ? (item.target / price - 1) * 100 : null,
      lists: quotes?.lists?.[sym] || [],
    }
  }), [selected, quotes, ovBySym, lists, readonly])

  const rows = useMemo(() => {
    if (!sort.col) return baseRows
    const d = sort.dir === 'asc' ? 1 : -1
    return [...baseRows].sort((a, b) => {
      const av = a[sort.col], bv = b[sort.col]
      if (av == null && bv == null) return 0
      if (av == null) return 1
      if (bv == null) return -1
      return typeof av === 'string' ? d * av.localeCompare(bv) : d * (av - bv)
    })
  }, [baseRows, sort])

  const groups = useMemo(() => {
    if (!groupByTag) return [{ tag: null, rows }]
    const m = new Map()
    for (const r of rows) { const k = r.tag || ''; if (!m.has(k)) m.set(k, []); m.get(k).push(r) }
    return [...m.entries()]
      .sort(([a], [b]) => (a === '' ? 1 : b === '' ? -1 : a.localeCompare(b)))
      .map(([tag, rs]) => ({ tag: tag || 'Untagged', rows: rs }))
  }, [rows, groupByTag])

  const canDrag = !sort.col && !groupByTag && !readonly
  async function dropOn(target) {
    if (!dragSym || dragSym === target) { setDragSym(null); setOverSym(null); return }
    const order = selected.symbols.filter((s) => s !== dragSym)
    order.splice(order.indexOf(target), 0, dragSym)
    setDragSym(null); setOverSym(null)
    await persist({ symbols: order })
  }

  const allTags = useMemo(() => [...new Set(baseRows.map((r) => r.tag).filter(Boolean))].sort(), [baseRows])

  // ── Columns per view ────────────────────────────────────────────
  const symCol = {
    key: 'symbol', label: 'Symbol', align: 'left',
    render: (r) => (
      <div className="flex items-center gap-1.5">
        {canDrag && <GripVertical size={12} className="text-ink-5 cursor-grab shrink-0" />}
        <StockHover symbol={r.symbol}>
          <button onClick={() => navigate(`/analysis/${r.symbol}`)}
            className="font-mono font-semibold text-ink-1 hover:text-accent flex items-center gap-1 transition">
            {r.symbol} <BarChart2 size={11} className="opacity-40" />
          </button>
        </StockHover>
        {r.name && <span className="text-2xs text-ink-4 truncate max-w-[130px]">{r.name}</span>}
        {r.reporting_currency && (
          <span title={`Reports in ${r.reporting_currency}; market cap, P/S and EV/EBITDA are hidden when they can't be given in USD.`}>
            <Pill variant="warn">{r.reporting_currency}</Pill>
          </span>
        )}
      </div>
    ),
  }
  const priceCol = { key: 'price', label: 'Price', align: 'right', render: (r) => <span className="font-semibold">{fmtPrice(r.price)}</span>, mono: true }
  const liveCol = {
    key: 'live_change', label: 'Today', align: 'right', mono: true,
    render: (r) => (r.live_change != null ? (
      <span className={`inline-flex items-center gap-1 justify-end font-semibold ${r.live_change >= 0 ? 'text-up' : 'text-down'}`}>
        {r.live_change >= 0 ? <TrendingUp size={10} /> : <TrendingDown size={10} />}
        {r.live_change >= 0 ? '+' : ''}{Number(r.live_change).toFixed(2)}%
      </span>
    ) : '—'),
  }
  const tagCol = {
    key: 'tag', label: 'Tag', align: 'left',
    render: (r) => (r.tag ? <Pill variant="accent">{r.tag}</Pill> : <span className="text-ink-5">—</span>),
  }
  const targetCol = {
    key: 'target_gap', label: 'Target', align: 'right', mono: true,
    render: (r) => (r.target ? (
      <span title={`Target ${fmtPrice(r.target)}`}>
        {fmtPrice(r.target)} <span className={`text-2xs ${signClass(r.target_gap)}`}>{fmtSignedPct(r.target_gap, 0)}</span>
      </span>
    ) : <span className="text-ink-5">—</span>),
  }
  const noteCol = {
    key: 'note', label: '', align: 'center', sortable: false,
    render: (r) => (r.note ? <span title={r.note}><StickyNote size={13} className="text-warn inline" /></span> : null),
  }
  const subCol = {
    key: 'subsector_name', label: 'Subsector', align: 'left',
    render: (r) => (r.subsectors.length ? (
      <div className="flex items-center gap-1 flex-wrap max-w-[220px]">
        {r.subsectors.slice(0, 2).map((s) => (
          <Link key={s.slug} to={`/subsectors?sector=${s.sector}&sub=${s.slug}`}
            className="text-2xs text-ink-3 hover:text-accent underline-offset-2 hover:underline truncate max-w-[200px]">{s.name}</Link>
        ))}
        {r.subsectors.length > 2 && <span className="text-2xs text-ink-5" title={r.subsectors.slice(2).map((s) => s.name).join(', ')}>+{r.subsectors.length - 2}</span>}
      </div>
    ) : <span className="text-ink-5">—</span>),
  }
  const listsCol = {
    key: 'lists', label: 'Lists', align: 'left', sortable: false,
    render: (r) => <span className="text-2xs text-ink-3">{r.lists.join(', ')}</span>,
  }
  const VIEW_COLS = {
    quotes: [
      symCol, priceCol, liveCol,
      { key: 'open', label: 'Open', align: 'right', mono: true, render: (r) => <span className="text-ink-3">{fmtPrice(r.open)}</span> },
      { key: 'high', label: 'High', align: 'right', mono: true, render: (r) => <span className="text-ink-3">{fmtPrice(r.high)}</span> },
      { key: 'low', label: 'Low', align: 'right', mono: true, render: (r) => <span className="text-ink-3">{fmtPrice(r.low)}</span> },
      { key: 'volume', label: 'Volume', term: 'volume', align: 'right', mono: true, render: (r) => <span className="text-ink-3">{fmtVol(r.volume)}</span> },
      { key: 'bid', label: 'Bid', term: 'bidask', align: 'right', mono: true, render: (r) => <span className="text-up">{fmtPrice(r.bid)}</span> },
      { key: 'ask', label: 'Ask', term: 'bidask', align: 'right', mono: true, render: (r) => <span className="text-down">{fmtPrice(r.ask)}</span> },
      targetCol, tagCol, noteCol, subCol,
    ],
    performance: [
      symCol, priceCol, liveCol,
      ...[['change_1d', '1D'], ['change_1w', '1W'], ['change_1m', '1M'], ['change_3m', '3M'], ['change_ytd', 'YTD']]
        .map(([key, label]) => ({ key, label, align: 'right', mono: true, render: (r) => <Chg v={r[key]} /> })),
      { key: 'spark', label: 'Trend', align: 'right', sortable: false, render: (r) => <Sparkline values={r.spark} width={70} height={20} /> },
      { key: 'from_high', label: 'vs 52w high', term: 'high52', align: 'right', mono: true,
        render: (r) => (r.from_high == null ? '—' : <span className={r.from_high >= -5 ? 'text-up' : 'text-ink-2'}>{r.from_high.toFixed(1)}%</span>) },
      tagCol, noteCol, subCol,
    ],
    valuation: [
      symCol, priceCol,
      { key: 'market_cap', label: 'Mkt cap', term: 'marketcap', align: 'right', mono: true, render: (r) => fmtBig(r.market_cap) },
      { key: 'pe', label: 'P/E', term: 'pe', align: 'right', mono: true, render: (r) => fmtX(r.pe) },
      { key: 'fwd_pe', label: 'Fwd P/E', term: 'fwdpe', align: 'right', mono: true, render: (r) => fmtX(r.fwd_pe) },
      { key: 'ps', label: 'P/S', term: 'ps', align: 'right', mono: true, render: (r) => fmtX(r.ps) },
      { key: 'ev_ebitda', label: 'EV/EBITDA', term: 'evebitda', align: 'right', mono: true, render: (r) => fmtX(r.ev_ebitda) },
      { key: 'rev_growth', label: 'Rev growth', term: 'revgrowth', align: 'right', mono: true, render: (r) => fmtFrac(r.rev_growth) },
      { key: 'eps_growth', label: 'EPS growth', term: 'epsgrowth', align: 'right', mono: true, render: (r) => fmtFrac(r.eps_growth) },
      tagCol, noteCol, subCol,
    ],
  }
  const cols = [...VIEW_COLS[view], ...(readonly ? [listsCol] : [])]
  const colSpan = cols.length + 1

  function exportCsv() {
    const heads = ['Symbol', 'Name', 'Price', 'Today %', '1D %', '1W %', '1M %', '3M %', 'YTD %', 'Mkt cap', 'P/E', 'Fwd P/E',
      'P/S', 'EV/EBITDA', 'Rev growth', 'EPS growth', 'Tag', 'Target', 'Note', 'Subsectors']
    downloadCsv(`${selected.name.replace(/\W+/g, '-').toLowerCase()}.csv`, heads, rows.map((r) => [
      r.symbol, r.name, r.price, r.live_change, r.change_1d?.toFixed?.(2), r.change_1w?.toFixed?.(2), r.change_1m?.toFixed?.(2),
      r.change_3m?.toFixed?.(2), r.change_ytd?.toFixed?.(2), r.market_cap, r.pe, r.fwd_pe, r.ps, r.ev_ebitda,
      r.rev_growth, r.eps_growth, r.tag, r.target, r.note, r.subsectors.map((s) => s.name).join('; '),
    ]))
  }

  function renderRow(r) {
    const dragging = dragSym === r.symbol
    return (
      <tr key={r.symbol}
        draggable={canDrag}
        onDragStart={canDrag ? () => setDragSym(r.symbol) : undefined}
        onDragOver={canDrag ? (e) => { e.preventDefault(); setOverSym(r.symbol) } : undefined}
        onDrop={canDrag ? () => dropOn(r.symbol) : undefined}
        onDragEnd={() => { setDragSym(null); setOverSym(null) }}
        className={`${dragging ? 'opacity-40' : ''} ${overSym === r.symbol && dragSym && dragSym !== r.symbol ? 'outline outline-1 outline-accent/60' : ''}`}>
        {cols.map((c) => (
          <td key={c.key} className={`${c.align === 'right' ? 'text-right' : c.align === 'center' ? 'text-center' : 'text-left'} ${c.mono ? 'font-mono tabular' : ''}`}>
            {c.render(r)}
          </td>
        ))}
        <td className="text-right whitespace-nowrap">
          {!readonly && <IconButton icon={Pencil} label="Note, target, tag" size="sm" onClick={() => setEditItem(r.symbol)} />}
          <IconButton icon={ShoppingCart} label="Quick trade" variant="accent" size="sm" onClick={() => setTradeSymbol(r.symbol)} />
          {!readonly && <IconButton icon={X} label={`Remove ${r.symbol}`} size="sm" onClick={() => removeSymbol(r.symbol)} />}
        </td>
      </tr>
    )
  }

  return (
    <PageShell padded fluid={false}>
      <PageHeader
        icon={Star}
        title="Watchlists"
        subtitle="Live quotes, performance and valuation — with notes, targets, tags and subsector links"
        actions={
          <Button variant="primary" icon={Plus} onClick={() => setShowCreate(true)}>
            New Watchlist
          </Button>
        }
      />

      <div className="flex gap-3 min-h-[400px] flex-col lg:flex-row">
        {/* Watchlist sidebar */}
        <aside className="lg:w-56 shrink-0">
          <Card className="overflow-hidden flex flex-col lg:h-[calc(100vh-220px)]">
            <div className="px-3 py-2.5 border-b border-white/[0.06] text-2xs uppercase tracking-[0.14em] text-ink-4 font-semibold">
              Your Lists
            </div>
            <div className="flex-1 overflow-y-auto p-1.5 space-y-0.5">
              {loadingLists ? (
                <div className="p-3"><SkeletonRows count={3} cols={2} /></div>
              ) : lists.length === 0 ? (
                <div className="p-4 text-center text-xs text-ink-4">No watchlists yet</div>
              ) : (
                <>
                  <div onClick={() => setSelectedId(ALL_ID)}
                    className={`flex items-center gap-2 px-2.5 py-2 rounded-lg cursor-pointer transition ${
                      selectedId === ALL_ID ? 'bg-white/[0.06] text-ink-1' : 'text-ink-3 hover:bg-white/[0.03] hover:text-ink-1'}`}>
                    <Layers size={12} className={selectedId === ALL_ID ? 'text-accent' : 'text-ink-5'} />
                    <span className="flex-1 text-xs truncate">All lists</span>
                    <span className="text-2xs font-mono tabular text-ink-4">{allList.symbols.length}</span>
                  </div>
                  <div className="h-px bg-white/[0.06] my-1" />
                  {lists.map((l) => (
                    <div key={l.id} onClick={() => setSelectedId(l.id)}
                      className={`group flex items-center gap-2 px-2.5 py-2 rounded-lg cursor-pointer transition ${
                        selectedId === l.id ? 'bg-white/[0.06] text-ink-1' : 'text-ink-3 hover:bg-white/[0.03] hover:text-ink-1'}`}>
                      {l.virtual
                        ? <PanelRight size={12} className={selectedId === l.id ? 'text-accent' : 'text-ink-5'} />
                        : <Star size={12} className={selectedId === l.id ? 'text-warn' : 'text-ink-5'} />}
                      <span className="flex-1 text-xs truncate">{l.name}<span className="block text-2xs text-ink-4">{l.virtual ? 'This browser' : 'Account'}</span></span>
                      <span className="text-2xs font-mono tabular text-ink-4">{l.symbols.length}</span>
                      {!l.virtual && (
                        <button onClick={(e) => { e.stopPropagation(); deleteList(l.id) }}
                          className="opacity-0 group-hover:opacity-100 text-ink-4 hover:text-down transition">
                          <Trash2 size={11} />
                        </button>
                      )}
                    </div>
                  ))}
                </>
              )}
            </div>
          </Card>
        </aside>

        {/* Table */}
        <Card className="flex-1 overflow-hidden flex flex-col min-w-0">
          {!selected ? (
            <EmptyState
              icon={Star}
              title="Select a watchlist"
              body="Choose a list on the left or create a new one to see live quotes."
              action={() => setShowCreate(true)}
              actionLabel="New Watchlist"
            />
          ) : (
            <>
              <div className="px-5 py-3 border-b border-white/[0.06] flex items-center gap-3 flex-wrap">
                <h2 className="font-display font-semibold text-ink-1 truncate">{selected.name}</h2>
                <span className="text-2xs font-mono tabular text-ink-4">{selected.symbols.length} symbols</span>
                {selected.virtual && (
                  <span className="text-2xs text-ink-4" title="This is the list shown in the side panel and ticker. It is stored in this browser only; save a copy to keep it in your account and use it on other devices.">
                    <Pill variant="accent">This browser</Pill>
                  </span>
                )}
                {!selected.virtual && <Pill variant="neutral">{readonly ? 'Browser + account' : 'Account'}</Pill>}
                <div className="flex-1" />
                {selected.virtual && <Button size="sm" icon={Copy} onClick={saveCopy}>Save a copy to my account</Button>}
                <label className="flex items-center gap-1.5 text-xs text-ink-3 cursor-pointer select-none">
                  <input type="checkbox" checked={groupByTag} onChange={(e) => setGroupByTag(e.target.checked)} />
                  Group by tag
                </label>
                <IconButton icon={Download} label="Export CSV" size="sm" onClick={exportCsv} />
                <IconButton icon={RefreshCw} label="Refresh quotes" size="sm" onClick={() => { loadQuotes(); loadOverview() }}
                  className={quotesLoading ? 'animate-spin' : ''} />
              </div>

              <div className="px-3">
                <TabStrip tabs={VIEWS} active={view} onChange={setView} />
              </div>

              {!readonly && (
                <div className="px-4 py-2.5 border-b border-white/[0.06] flex items-center gap-2 flex-wrap">
                  <form onSubmit={submitAdd} className="flex items-center gap-1.5 flex-1 min-w-[220px]">
                    <Input mono className="uppercase !py-1.5 !text-xs" value={addText} onChange={(e) => setAddText(e.target.value)}
                      onPaste={(e) => {
                        const t = e.clipboardData.getData('text')
                        if (/[\s,;]/.test(t.trim())) { e.preventDefault(); setAddText((x) => `${x} ${t}`.trim()) }
                      }}
                      placeholder="Add tickers — type or paste a whole list (AAPL MSFT, NVDA…)" />
                    <Button size="sm" variant="primary" icon={Plus} type="submit" disabled={!addText.trim()}>Add</Button>
                  </form>
                  <Select value="" onChange={(e) => addFromSubsector(e.target.value)} className="!py-1.5 !text-xs max-w-[230px]"
                    title="Add every name of a subsector to this list">
                    <option value="">+ Add a whole subsector…</option>
                    {(taxonomy?.sectors || []).map((sec) => (
                      <optgroup key={sec.slug} label={sec.name}>
                        {sec.subsectors.map((s) => <option key={s.slug} value={s.slug}>{s.name} ({s.symbols.length})</option>)}
                      </optgroup>
                    ))}
                  </Select>
                  {canDrag && <span className="text-2xs text-ink-4">drag rows to reorder</span>}
                  {!canDrag && !readonly && !groupByTag && sort.col && (
                    <button className="text-2xs text-accent hover:underline" onClick={() => setSort({ col: null, dir: 'asc' })}>
                      reset to my order
                    </button>
                  )}
                </div>
              )}

              {overview?.price_error && view !== 'quotes' && (
                <Alert variant="warn" compact className="m-3">Daily price data is unavailable right now.</Alert>
              )}
              {overview?.fundamentals_pending > 0 && view === 'valuation' && (
                <div className="flex items-center gap-2 text-xs text-ink-3 px-4 py-2">
                  <Loader2 size={13} className="animate-spin text-accent" />
                  Loading fundamentals for {overview.fundamentals_pending} more name{overview.fundamentals_pending === 1 ? '' : 's'}…
                </div>
              )}

              <div className="flex-1 overflow-auto">
                {rows.length === 0 ? (
                  <EmptyState
                    icon={Star}
                    title="No symbols"
                    body="Paste tickers above, or add a whole subsector in one click."
                  />
                ) : (
                  <table className="w-full text-sm t-dense">
                    <thead className="sticky top-0 bg-surf-1/95 backdrop-blur z-10">
                      <tr>
                        {cols.map((c) => {
                          const sortable = c.sortable !== false && c.key !== 'subsector_name'
                          return (
                            <th key={c.key}
                              className={`${sortable ? 'group cursor-pointer hover:text-ink-2' : ''} ${c.align === 'right' ? 'text-right' : c.align === 'center' ? 'text-center' : 'text-left'}`}
                              onClick={sortable ? () => toggleSort(c.key) : undefined}>
                              <span className="inline-flex items-center gap-1">
                                {sortable && c.align === 'right' && <SortIcon col={c.key} sort={sort} />}
                                {c.term ? <Term id={c.term}>{c.label}</Term> : c.label}
                                {sortable && c.align !== 'right' && <SortIcon col={c.key} sort={sort} />}
                              </span>
                            </th>
                          )
                        })}
                        <th className="text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {groups.map((g) => (
                        g.tag == null ? g.rows.map(renderRow) : [
                          <tr key={`h-${g.tag}`}>
                            <td colSpan={colSpan} className="bg-white/[0.03] text-2xs uppercase tracking-wider text-ink-3 font-semibold">
                              {g.tag} <span className="text-ink-5 normal-case tracking-normal">· {g.rows.length}</span>
                            </td>
                          </tr>,
                          ...g.rows.map(renderRow),
                        ]
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </>
          )}
        </Card>
      </div>

      {showCreate && (
        <CreateModal onClose={() => setShowCreate(false)} onCreate={async (data) => {
          const wl = await api.createWatchlist(data)
          setLists([...lists, wl]); setSelectedId(wl.id); setShowCreate(false)
        }} />
      )}

      {editItem && (
        <ItemModal symbol={editItem} item={selected.items?.[editItem]} tags={allTags}
          onClose={() => setEditItem(null)} onSave={(data) => saveItem(editItem, data)} />
      )}

      {tradeSymbol && (
        <QuickTradeModal symbol={tradeSymbol} onClose={() => setTradeSymbol(null)} />
      )}
    </PageShell>
  )
}

function ItemModal({ symbol, item, tags, onClose, onSave }) {
  const [note, setNote] = useState(item?.note || '')
  const [target, setTarget] = useState(item?.target ?? '')
  const [tag, setTag] = useState(item?.tag || '')
  return (
    <Modal
      icon={Pencil}
      title={<>Notes for <span className="font-mono text-accent">{symbol}</span></>}
      onClose={onClose}
      size="sm"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button variant="primary" onClick={() => onSave({ note: note.trim(), target: target === '' ? null : Number(target), tag: tag.trim() })}>Save</Button>
        </>
      }
    >
      <div className="space-y-3">
        <FormField label="Tag" hint="Group symbols within this list, e.g. core, speculative, earnings-watch">
          <Input value={tag} maxLength={30} list="wl-tags" onChange={(e) => setTag(e.target.value)} placeholder="core" autoFocus />
          <datalist id="wl-tags">{tags.map((t) => <option key={t} value={t} />)}</datalist>
        </FormField>
        <FormField label="Target price">
          <Input mono type="number" step="0.01" min="0" value={target} onChange={(e) => setTarget(e.target.value)} placeholder="$" />
        </FormField>
        <FormField label="Note">
          <Textarea rows={3} maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Why is this on the list?" />
        </FormField>
      </div>
    </Modal>
  )
}

function CreateModal({ onClose, onCreate }) {
  const [name, setName] = useState('')
  const [symbols, setSymbols] = useState('')
  const [err, setErr] = useState(null)
  const [submitting, setSubmitting] = useState(false)

  async function submit(e) {
    e.preventDefault()
    setSubmitting(true); setErr(null)
    try {
      await onCreate({ name, symbols: parseTickers(symbols).ok })
    } catch (e2) { setErr(e2.message) }
    finally { setSubmitting(false) }
  }

  return (
    <Modal
      icon={Star}
      title="New Watchlist"
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button variant="primary" onClick={submit} disabled={submitting}>
            {submitting ? 'Creating…' : 'Create'}
          </Button>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-3">
        <FormField label="Name">
          <Input value={name} onChange={(e) => setName(e.target.value)} required placeholder="e.g. Tech Megacaps" autoFocus />
        </FormField>
        <FormField label="Symbols" hint="Paste any list — commas, spaces or new lines">
          <Input mono className="uppercase" value={symbols} onChange={(e) => setSymbols(e.target.value)}
            placeholder="AAPL, MSFT, GOOGL" />
        </FormField>
        {err && <Alert variant="error">{err}</Alert>}
      </form>
    </Modal>
  )
}

function QuickTradeModal({ symbol, onClose }) {
  const review = useOrderReview()
  const [side, setSide] = useState('buy')
  const [qty, setQty] = useState('1')
  const [orderType, setOrderType] = useState('market')
  const [limitPrice, setLimitPrice] = useState('')
  const [stopPrice, setStopPrice] = useState('')
  const needsLimit = ['limit', 'stop_limit'].includes(orderType)
  const needsStop = ['stop', 'stop_limit'].includes(orderType)
  const [tif, setTif] = useState('day')
  const [err, setErr] = useState(null)
  const [done, setDone] = useState(null)
  const [submitting, setSubmitting] = useState(false)

  async function submit(e) {
    e.preventDefault(); setErr(null); setSubmitting(true)
    try {
      const payload = { symbol, side, qty, order_type: orderType, time_in_force: tif }
      if (needsLimit) payload.limit_price = limitPrice
      if (needsStop) payload.stop_price = stopPrice
      const order = await review(payload)
      if (!order) return
      setDone(order.status)
    } catch (e2) {
      const detail = e2.detail?.detail || e2.message
      setErr(typeof detail === 'string' ? detail : JSON.stringify(detail))
    } finally { setSubmitting(false) }
  }

  return (
    <Modal
      title={<>Trade <span className="font-mono text-accent">{symbol}</span></>}
      onClose={onClose}
      size="sm"
      footer={!done && (
        <>
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button variant={side === 'buy' ? 'up' : 'down'} onClick={submit} disabled={submitting}>
            {submitting ? 'Reviewing...' : `Review ${side}`}
          </Button>
        </>
      )}
    >
      {done ? (
        <div className="text-center py-4 space-y-3">
          <div className={`text-base font-semibold ${done === 'submitted' || done === 'accepted' ? 'text-up' : 'text-warn'}`}>
            Order {done}
          </div>
          <Button variant="ghost" onClick={onClose}>Close</Button>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-3">
          <div className="grid grid-cols-2 gap-3">
            <FormField label="Side">
              <Select value={side} onChange={(e) => setSide(e.target.value)}>
                <option value="buy">BUY</option><option value="sell">SELL</option>
              </Select>
            </FormField>
            <FormField label="Quantity">
              <Input mono type="number" min="1" step="any" value={qty} onChange={(e) => setQty(e.target.value)} required />
            </FormField>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <FormField label="Type">
              <Select value={orderType} onChange={(e) => setOrderType(e.target.value)}>
                <option value="market">Market</option>
                <option value="limit">Limit</option>
                <option value="stop">Stop</option>
                <option value="stop_limit">Stop-Limit</option>
              </Select>
            </FormField>
            <FormField label="TIF">
              <Select value={tif} onChange={(e) => setTif(e.target.value)}>
                <option value="day">Day</option>
                <option value="gtc">GTC</option>
                <option value="ioc">IOC</option>
                <option value="fok">FOK</option>
              </Select>
            </FormField>
          </div>
          {needsStop && (
            <FormField label="Stop trigger">
              <Input mono type="number" step="0.01" min="0.01" value={stopPrice}
                onChange={(event) => setStopPrice(event.target.value)} required />
            </FormField>
          )}
          {needsLimit && (
            <FormField label="Limit Price">
              <Input mono type="number" step="0.01" placeholder="$" value={limitPrice}
                onChange={(e) => setLimitPrice(e.target.value)} />
            </FormField>
          )}
          {err && <Alert variant="error">{err}</Alert>}
        </form>
      )}
    </Modal>
  )
}
