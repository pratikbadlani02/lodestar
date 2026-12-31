// Company snapshot in three tabs — Brief (what the company does + key stats), Financials
// (income statement, balance sheet, cash flow) and Analysts. Used as a hover card on tickers and
// as the body of the stock-lookup panel.
import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Loader2 } from 'lucide-react'
import { api } from '../lib/api'
import { cacheGet, cacheSet, getTtl } from '../lib/subsectorCache'
import { Pill } from './ui/primitives'
import { fmtBig, fmtSignedPct, signClass } from './ui/format'

const pendingLoads = new Map()

function cachedLoad(key, ttl, fetcher) {
  const hit = cacheGet(key, ttl)
  if (hit) return Promise.resolve(hit.data)
  if (!pendingLoads.has(key)) {
    pendingLoads.set(key, fetcher()
      .then((d) => { cacheSet(key, d); return d })
      .finally(() => { pendingLoads.delete(key) }))
  }
  return pendingLoads.get(key)
}

/** Brief + stats + analyst card (cached for the user's cache time, at most 6 h). */
export const loadStockCard = (symbol) =>
  cachedLoad(`card:${symbol}`, Math.min(getTtl(), 21600), () => api.getStockCard(symbol))

function useLoaded(loader, symbol) {
  const [state, setState] = useState({ data: null, error: null, loading: !!symbol })
  useEffect(() => {
    if (!symbol) { setState({ data: null, error: null, loading: false }); return undefined }
    let live = true
    setState({ data: null, error: null, loading: true })
    loader(symbol)
      .then((data) => { if (live) setState({ data, error: null, loading: false }) })
      .catch((e) => { if (live) setState({ data: null, error: e.message, loading: false }) })
    return () => { live = false }
  }, [symbol])
  return state
}

export function useStockCard(symbol) {
  const { data, error, loading } = useLoaded(loadStockCard, symbol)
  return { card: data, error, loading }
}

const loadFinancials = (symbol) =>
  cachedLoad(`fin:${symbol}`, Math.min(getTtl(), 86400), () => api.getStockFinancials(symbol))

const x1 = (v) => (v == null ? '—' : `${Number(v).toFixed(1)}x`)
const money = (v) => (v == null ? '—' : `$${Number(v).toFixed(2)}`)
const pct1 = (v) => (v == null ? '—' : `${(Number(v) * 100).toFixed(1)}%`)
const num = (v) => (v == null ? '—' : fmtBig(v).replace(/\.00$/, ''))

const CALL_STYLE = {
  'Strong buy': 'bg-up/15 text-up ring-up/40',
  Buy: 'bg-up/10 text-up ring-up/30',
  Hold: 'bg-warn/10 text-warn ring-warn/30',
  Underperform: 'bg-down/10 text-down ring-down/30',
  Sell: 'bg-down/10 text-down ring-down/30',
  'Strong sell': 'bg-down/15 text-down ring-down/40',
}

function Stat({ label, children }) {
  return (
    <div>
      <div className="text-2xs uppercase tracking-wider text-ink-4">{label}</div>
      <div className="text-xs font-mono tabular text-ink-1">{children}</div>
    </div>
  )
}

export function AnalystView({ a }) {
  if (!a) return <div className="text-xs text-ink-4">No analyst coverage data available from the current data source.</div>
  const total = (a.buy || 0) + (a.hold || 0) + (a.sell || 0)
  return (
    <div className="space-y-1.5">
      <div className="flex items-center gap-2 flex-wrap">
        {a.label && (
          <span className={`inline-flex items-center px-2 py-0.5 text-xs font-semibold rounded-full ring-1 ${CALL_STYLE[a.label] || 'bg-white/[0.05] text-ink-2 ring-white/[0.1]'}`}>
            {a.label}
          </span>
        )}
        <span className="text-2xs text-ink-4">{a.analysts != null ? `${a.analysts} analysts` : 'Analyst count unknown'} · As of {a.as_of || 'unknown'}</span>
        {a.mean != null && <span className="text-2xs text-ink-4" title="1 = strong buy, 5 = strong sell">score {Number(a.mean).toFixed(1)}/5</span>}
      </div>
      {total > 0 && (
        <>
          <div className="flex h-1.5 rounded-full overflow-hidden bg-white/[0.06]">
            <div className="bg-up" style={{ width: `${(a.buy / total) * 100}%` }} />
            <div className="bg-warn" style={{ width: `${(a.hold / total) * 100}%` }} />
            <div className="bg-down" style={{ width: `${(a.sell / total) * 100}%` }} />
          </div>
          <div className="flex justify-between text-2xs text-ink-4">
            <span className="text-up">{a.buy} buy</span><span className="text-warn">{a.hold} hold</span><span className="text-down">{a.sell} sell</span>
          </div>
        </>
      )}
      {a.target_mean != null && (
        <div className="text-xs text-ink-2">
          Avg target <span className="font-mono tabular text-ink-1">{money(a.target_mean)}</span>
          {a.upside != null && <span className={`font-mono tabular ml-1 ${signClass(a.upside)}`}>({fmtSignedPct(a.upside, 0)})</span>}
          {a.target_low != null && a.target_high != null && (
            <span className="text-2xs text-ink-4 ml-1">range {money(a.target_low)}–{money(a.target_high)}</span>
          )}
        </div>
      )}
      {a.sources && (a.sources.rating || a.sources.targets) && (
        <div className="text-2xs text-ink-5">Source: {[...new Set([a.sources.rating, a.sources.targets].filter(Boolean))].join(', ')}</div>
      )}
    </div>
  )
}

// ── Brief ────────────────────────────────────────────────────────
function Brief({ card, compact }) {
  const clamp = compact ? { display: '-webkit-box', WebkitLineClamp: 5, WebkitBoxOrient: 'vertical', overflow: 'hidden' } : undefined
  const b = card.brief || {}, s = card.stats || {}
  const facts = [
    ['Industry', card.industry], ['Sector', card.sector], ['HQ', b.headquarters],
    ['CEO', b.ceo], ['Employees', b.employees ? Number(b.employees).toLocaleString() : null], ['Exchange', b.exchange],
  ].filter(([, v]) => v)
  const stats = [
    ['Mkt cap', fmtBig(card.market_cap)], ['P/E (TTM)', x1(card.pe)], ['Fwd P/E', x1(card.fwd_pe)],
    ['EPS (TTM)', money(s.eps)], ['Dividend yield', card.dividend_yield != null ? `${Number(card.dividend_yield).toFixed(2)}%` : '—'], ['Beta', card.beta != null ? card.beta.toFixed(2) : '—'],
    ['52w range', card.low_52w != null && card.high_52w != null ? `${card.low_52w.toFixed(0)}–${card.high_52w.toFixed(0)}` : '—'],
    ['Day range', s.low != null && s.high != null ? `${s.low.toFixed(2)}–${s.high.toFixed(2)}` : '—'],
    ['Prev close', money(s.prev_close)],
    ...(compact ? [] : [
      ['Open', money(s.open)], ['Volume', num(s.volume)], ['Avg volume', num(s.avg_volume)],
      ['Shares out', num(s.shares)], ['Float', num(s.float)], ['P/B', x1(s.price_to_book)],
      ['Gross margin', pct1(s.gross_margin)], ['Net margin', pct1(s.net_margin)], ['ROE', pct1(s.roe)],
    ]),
  ]
  return (
    <div className="space-y-3">
      {card.summary
        ? <p className="text-xs text-ink-3 leading-relaxed" style={clamp}>{card.summary}</p>
        : <p className="text-xs text-ink-4">No company description is available from the current data source.</p>}
      {card.summary && b.source && (
        <div className="text-2xs text-ink-5 -mt-2">
          Description: {b.source_url ? <a href={b.source_url} target="_blank" rel="noreferrer" className="hover:underline">{b.source}</a> : b.source}
        </div>
      )}
      {facts.length > 0 && (
        <div className="grid grid-cols-2 gap-x-4 gap-y-1">
          {facts.map(([k, v]) => (
            <div key={k} className="flex gap-2 text-2xs min-w-0">
              <span className="text-ink-4 w-14 shrink-0">{k}</span><span className="text-ink-2 truncate" title={String(v)}>{v}</span>
            </div>
          ))}
          {b.website && (
            <div className="flex gap-2 text-2xs min-w-0">
              <span className="text-ink-4 w-14 shrink-0">Website</span>
              <a href={b.website} target="_blank" rel="noreferrer" className="text-accent truncate hover:underline">{b.website.replace(/^https?:\/\/(www\.)?/, '')}</a>
            </div>
          )}
        </div>
      )}
      <div className="grid grid-cols-3 gap-x-3 gap-y-2">
        {stats.map(([k, v]) => <Stat key={k} label={k}>{v}</Stat>)}
      </div>
    </div>
  )
}

// ── Financials ───────────────────────────────────────────────────
const ROWS = [
  { title: 'Income statement', rows: [
    ['revenue', 'Revenue', 'money'], ['revenue_yoy', '  growth YoY', 'pct'], ['gross_profit', 'Gross profit', 'money'],
    ['operating_income', 'Operating income', 'money'], ['net_income', 'Net income', 'money'],
    ['net_income_yoy', '  growth YoY', 'pct'], ['eps', 'EPS (diluted)', 'eps'],
  ] },
  { title: 'Balance sheet', rows: [
    ['cash', 'Cash', 'money'], ['assets', 'Total assets', 'money'], ['liabilities', 'Total liabilities', 'money'],
    ['debt', 'Long-term debt', 'money'], ['equity', "Shareholders' equity", 'money'],
  ] },
  { title: 'Cash flow', rows: [
    ['op_cf', 'Operating cash flow', 'money'], ['capex', 'Capital spending', 'money'], ['fcf', 'Free cash flow', 'money'],
  ] },
]

function periodLabel(end, annual) {
  const d = new Date(`${end}T00:00:00`)
  const m = d.toLocaleString('en-US', { month: 'short' })
  return annual ? `FY ${m} ${String(d.getFullYear()).slice(2)}` : `${m} ’${String(d.getFullYear()).slice(2)}`
}

function Financials({ symbol, compact }) {
  const { data, error, loading } = useLoaded(loadFinancials, symbol)
  const [view, setView] = useState('quarterly')
  if (loading) return <div className="flex items-center gap-2 text-xs text-ink-3 py-6 justify-center"><Loader2 size={14} className="animate-spin text-accent" /> Loading financials…</div>
  if (error) return <div className="text-xs text-ink-3 py-3">Financials unavailable: {error}</div>
  if (!data?.available) {
    return <div className="text-xs text-ink-4 py-3">No financial statements found for {symbol} (it may be a foreign filer, a fund, or the data source is unavailable).</div>
  }
  const periods = (data[view] || []).slice(0, compact ? 4 : view === 'annual' ? 4 : 5)
  const fmt = (v, kind) => (v == null ? '—' : kind === 'pct' ? fmtSignedPct(v, 0) : kind === 'eps' ? Number(v).toFixed(2) : fmtBig(v).replace(/\.00$/, ''))
  const ttm = data.ttm
  const cur = data.currency && data.currency !== 'USD' ? data.currency : null
  return (
    <div className="space-y-2.5">
      {ttm && (
        <div className="grid grid-cols-4 gap-2">
          <Stat label="Revenue TTM">{num(ttm.revenue)}</Stat>
          <Stat label="Net inc. TTM">{num(ttm.net_income)}</Stat>
          <Stat label="EBITDA TTM">{num(ttm.ebitda)}</Stat>
          <Stat label="FCF TTM">{num(ttm.fcf)}</Stat>
        </div>
      )}
      <div className="flex items-center justify-between">
        <div className="inline-flex rounded-md overflow-hidden border border-white/[0.08] text-2xs">
          {['quarterly', 'annual'].map((v) => (
            <button key={v} onClick={() => setView(v)}
              className={`px-2.5 py-1 capitalize transition ${view === v ? 'bg-accent/20 text-accent' : 'text-ink-3 hover:text-ink-1'}`}>{v}</button>
          ))}
        </div>
        <span className="text-2xs text-ink-5">Currency: {data.currency || 'unknown'} · {data.source || 'Source unknown'}</span>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-2xs">
          <thead>
            <tr className="text-ink-4">
              <th className="text-left font-normal pb-1" />
              {periods.map((p) => <th key={p.end} className="text-right font-normal pb-1 pl-2 whitespace-nowrap">{periodLabel(p.end, view === 'annual')}</th>)}
            </tr>
          </thead>
          <tbody>
            {ROWS.map((sec) => (
              <FinSection key={sec.title} sec={sec} periods={periods} fmt={fmt} />
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function FinSection({ sec, periods, fmt }) {
  return (
    <>
      <tr><td colSpan={periods.length + 1} className="pt-2 pb-0.5 text-ink-4 uppercase tracking-wider font-semibold">{sec.title}</td></tr>
      {sec.rows.map(([key, label, kind]) => (
        periods.some((p) => p[key] != null) && (
          <tr key={key} className="border-t border-white/[0.04]">
            <td className={`py-0.5 whitespace-pre ${kind === 'pct' ? 'text-ink-4' : 'text-ink-2'}`}>{label.trimEnd()}</td>
            {periods.map((p) => (
              <td key={p.end} className={`py-0.5 pl-2 text-right font-mono tabular whitespace-nowrap ${kind === 'pct' ? signClass(p[key]) : 'text-ink-1'}`}>
                {fmt(p[key], kind)}
              </td>
            ))}
          </tr>
        )
      ))}
    </>
  )
}

// ── Card ─────────────────────────────────────────────────────────
const TABS = [['brief', 'Brief'], ['financials', 'Financials'], ['analysts', 'Analysts']]

export function StockCardBody({ card, compact = false, defaultTab = 'brief' }) {
  const [tab, setTab] = useState(defaultTab)
  return (
    <div className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="font-mono font-semibold text-ink-1 text-sm">{card.symbol}</span>
            {card.reporting_currency && <Pill variant="warn">{card.reporting_currency}</Pill>}
          </div>
          <div className="text-xs text-ink-2 truncate">{card.name || '—'}</div>
          <div className="text-2xs text-ink-4">{[card.sector, card.industry].filter(Boolean).join(' · ') || 'Sector not available'}</div>
        </div>
        <div className="text-right shrink-0">
          <div className="font-mono tabular text-sm font-semibold text-ink-1">{money(card.price)}</div>
          <div className={`font-mono tabular text-xs ${signClass(card.change_1d)}`}>{fmtSignedPct(card.change_1d)}</div>
          <div className="text-2xs text-ink-4 font-mono tabular">
            1M <span className={signClass(card.change_1m)}>{fmtSignedPct(card.change_1m, 0)}</span>
            {' · '}YTD <span className={signClass(card.change_ytd)}>{fmtSignedPct(card.change_ytd, 0)}</span>
          </div>
        </div>
      </div>

      <div className="flex gap-4 border-b border-white/[0.08]">
        {TABS.map(([k, label]) => (
          <button key={k} onClick={() => setTab(k)}
            className={`relative pb-1.5 text-xs transition ${tab === k ? 'text-ink-1 font-semibold' : 'text-ink-4 hover:text-ink-2'}`}>
            {label}
            {tab === k && <span className="absolute inset-x-0 -bottom-px h-0.5 bg-accent rounded-full" />}
          </button>
        ))}
      </div>

      {tab === 'brief' && <Brief card={card} compact={compact} />}
      {tab === 'financials' && <Financials symbol={card.symbol} compact={compact} />}
      {tab === 'analysts' && <AnalystView a={card.analyst} />}

      {card.memberships?.length > 0 && (
        <div className="flex flex-wrap gap-1 pt-1">
          {card.memberships.map((m) => <Pill key={m.slug} variant="neutral">{m.name}</Pill>)}
        </div>
      )}
    </div>
  )
}

/** Wrap a ticker (or any element): hovering it shows the company card after a short delay. */
export function StockHover({ symbol, children, className = '' }) {
  const [open, setOpen] = useState(false)
  const [pos, setPos] = useState({ left: 0, top: 0, height: null, maxHeight: 520 })
  const triggerRef = useRef(null)
  const timers = useRef({})
  const overCard = useRef(false)
  const graceUntil = useRef(0)   // after a click inside the card, ignore layout-shift mouseleaves briefly
  const { card, error, loading } = useStockCard(open ? symbol : null)

  const show = useCallback(() => {
    clearTimeout(timers.current.hide)
    timers.current.show = setTimeout(() => {
      const r = triggerRef.current?.getBoundingClientRect()
      if (!r) return
      const W = 440, margin = 8
      const left = Math.min(Math.max(margin, r.left), window.innerWidth - W - margin)
      const vh = window.innerHeight
      const below = vh - r.bottom - 6 - margin, over = r.top - 6 - margin
      if (below >= 440 || below >= over) {
        // Below the trigger: the top edge is fixed, so tabs stay under the pointer when the content changes size.
        setPos({ left, top: r.bottom + 6, height: null, maxHeight: Math.max(220, Math.min(vh * 0.8, below)) })
      } else {
        // Above the trigger: the card's top edge would move whenever a tab changes its height (the pointer
        // then ends up outside the card and it closed). Give it one fixed height instead; content scrolls.
        const h = Math.max(220, Math.min(480, over))
        setPos({ left, top: r.top - 6 - h, height: h, maxHeight: h })
      }
      setOpen(true)
    }, 350)
  }, [])
  const hide = useCallback(() => {
    clearTimeout(timers.current.show)
    // Never close while the pointer is on the card (a blur from clicking inside it must not hide it).
    const check = () => {
      if (overCard.current) return
      const wait = graceUntil.current - Date.now()
      if (wait > 0) { timers.current.hide = setTimeout(check, wait + 20); return }
      setOpen(false)
    }
    timers.current.hide = setTimeout(check, 160)
  }, [])
  useEffect(() => () => { clearTimeout(timers.current.show); clearTimeout(timers.current.hide) }, [])

  return (
    <>
      <span ref={triggerRef} onMouseEnter={show} onMouseLeave={hide} onFocus={show} onBlur={hide} className={className}>
        {children}
      </span>
      {open && createPortal(
        <div
          onMouseEnter={() => { overCard.current = true; clearTimeout(timers.current.hide) }}
          onMouseLeave={() => { overCard.current = false; hide() }}
          onMouseOver={() => clearTimeout(timers.current.hide)}
          // A portal's events still bubble through the React tree to the table row / link that
          // wraps the ticker, so a click on a tab used to trigger the row (navigate, select, blur).
          onClick={(e) => { e.stopPropagation(); graceUntil.current = Date.now() + 700 }} onMouseDown={(e) => e.stopPropagation()}
          onDoubleClick={(e) => e.stopPropagation()} onContextMenu={(e) => e.stopPropagation()}
          onFocus={(e) => { e.stopPropagation(); clearTimeout(timers.current.hide) }} onBlur={(e) => e.stopPropagation()}
          onDragStart={(e) => { e.preventDefault(); e.stopPropagation() }}
          style={{ position: 'fixed', left: pos.left, top: pos.top, width: 440, maxHeight: pos.maxHeight, height: pos.height ?? undefined, overflowY: 'auto', zIndex: 60,
            }}
          className="card-surface p-4 shadow-2xl border border-white/[0.12] bg-surf-2"
          role="tooltip"
        >
          {loading && (
            <div className="flex items-center gap-2 text-xs text-ink-3 py-6 justify-center">
              <Loader2 size={14} className="animate-spin text-accent" /> Loading {symbol}…
            </div>
          )}
          {error && <div className="text-xs text-ink-3 py-3">No details for {symbol}: {error}</div>}
          {card && <StockCardBody card={card} compact />}
        </div>,
        document.body,
      )}
    </>
  )
}
