// Company snapshot: what the business is, key numbers, the analyst call and which subsectors
// it is in. Used as a hover card on tickers and as the body of the stock-lookup panel.
import { useCallback, useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Loader2 } from 'lucide-react'
import { api } from '../lib/api'
import { cacheGet, cacheSet, getTtl } from '../lib/subsectorCache'
import { Pill } from './ui/primitives'
import { fmtBig, fmtSignedPct, signClass } from './ui/format'

const pendingLoads = new Map()

/** Load a card (cached for the user's cache time, at most 6 h — analyst views change). */
export function loadStockCard(symbol) {
  const key = `card:${symbol}`
  const hit = cacheGet(key, Math.min(getTtl(), 21600))
  if (hit) return Promise.resolve(hit.data)
  if (!pendingLoads.has(symbol)) {
    pendingLoads.set(symbol, api.getStockCard(symbol)
      .then((d) => { cacheSet(key, d); return d })
      .finally(() => { pendingLoads.delete(symbol) }))
  }
  return pendingLoads.get(symbol)
}

export function useStockCard(symbol) {
  const [state, setState] = useState({ card: null, error: null, loading: !!symbol })
  useEffect(() => {
    if (!symbol) { setState({ card: null, error: null, loading: false }); return undefined }
    let live = true
    setState({ card: null, error: null, loading: true })
    loadStockCard(symbol)
      .then((card) => { if (live) setState({ card, error: null, loading: false }) })
      .catch((e) => { if (live) setState({ card: null, error: e.message, loading: false }) })
    return () => { live = false }
  }, [symbol])
  return state
}

const x1 = (v) => (v == null ? '—' : `${Number(v).toFixed(1)}x`)
const money = (v) => (v == null ? '—' : `$${Number(v).toFixed(2)}`)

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
        {a.analysts ? <span className="text-2xs text-ink-4">{a.analysts} analysts</span> : null}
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

export function StockCardBody({ card, compact = false }) {
  const clamp = { display: '-webkit-box', WebkitLineClamp: compact ? 4 : 8, WebkitBoxOrient: 'vertical', overflow: 'hidden' }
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
        </div>
      </div>

      {card.summary && <p className="text-xs text-ink-3 leading-relaxed" style={clamp}>{card.summary}</p>}

      <div className="grid grid-cols-3 gap-x-3 gap-y-2">
        <Stat label="Mkt cap">{fmtBig(card.market_cap)}</Stat>
        <Stat label="P/E">{x1(card.pe)}</Stat>
        <Stat label="Fwd P/E">{x1(card.fwd_pe)}</Stat>
        <Stat label="52w range">{card.low_52w != null && card.high_52w != null ? `${card.low_52w.toFixed(0)}–${card.high_52w.toFixed(0)}` : '—'}</Stat>
        <Stat label="1M / YTD">
          <span className={signClass(card.change_1m)}>{fmtSignedPct(card.change_1m, 0)}</span>
          {' / '}<span className={signClass(card.change_ytd)}>{fmtSignedPct(card.change_ytd, 0)}</span>
        </Stat>
        <Stat label="Beta">{card.beta != null ? card.beta.toFixed(2) : '—'}</Stat>
      </div>

      <div>
        <div className="text-2xs uppercase tracking-wider text-ink-4 mb-1">Analyst view</div>
        <AnalystView a={card.analyst} />
      </div>

      {card.memberships?.length > 0 && (
        <div className="flex flex-wrap gap-1">
          {card.memberships.map((m) => <Pill key={m.slug} variant="neutral">{m.name}</Pill>)}
        </div>
      )}
    </div>
  )
}

/** Wrap a ticker (or any element): hovering it shows the company card after a short delay. */
export function StockHover({ symbol, children, className = '' }) {
  const [open, setOpen] = useState(false)
  const [pos, setPos] = useState({ left: 0, top: 0, above: false })
  const triggerRef = useRef(null)
  const timers = useRef({})
  const { card, error, loading } = useStockCard(open ? symbol : null)

  const show = useCallback(() => {
    clearTimeout(timers.current.hide)
    timers.current.show = setTimeout(() => {
      const r = triggerRef.current?.getBoundingClientRect()
      if (!r) return
      const W = 360, margin = 8
      const left = Math.min(Math.max(margin, r.left), window.innerWidth - W - margin)
      const above = r.bottom + 330 > window.innerHeight && r.top > 340
      setPos({ left, top: above ? r.top - 6 : r.bottom + 6, above })
      setOpen(true)
    }, 350)
  }, [])
  const hide = useCallback(() => {
    clearTimeout(timers.current.show)
    timers.current.hide = setTimeout(() => setOpen(false), 160)
  }, [])
  useEffect(() => () => { clearTimeout(timers.current.show); clearTimeout(timers.current.hide) }, [])

  return (
    <>
      <span ref={triggerRef} onMouseEnter={show} onMouseLeave={hide} onFocus={show} onBlur={hide} className={className}>
        {children}
      </span>
      {open && createPortal(
        <div
          onMouseEnter={() => clearTimeout(timers.current.hide)} onMouseLeave={hide}
          style={{ position: 'fixed', left: pos.left, top: pos.top, width: 360, zIndex: 60,
            transform: pos.above ? 'translateY(-100%)' : undefined }}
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
