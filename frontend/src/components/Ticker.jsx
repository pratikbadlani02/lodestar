// Auto-scrolling ticker strip — shows watchlist quotes cycling left-to-right.
// Pauses on hover. Clicking a quote activates that symbol globally.

import { useEffect, useRef, useState } from 'react'
import { startPolling } from '../lib/polling'
import { useSymbol } from '../lib/SymbolContext'
import { useMarket } from '../lib/MarketContext'
import { loadWatch, WATCH_EVENT } from '../lib/marketDefaults'
import { api } from '../lib/api'
import { fmt, fmtSignedPct } from './ui/format'
import { useSymbolContextMenu } from './ui/ContextMenu'

export default function Ticker() {
  const { setSymbol } = useSymbol()
  const { market } = useMarket()
  const [symbols, setSymbols] = useState(() => loadWatch(market))
  // Follow the US/IN selector, and pick up edits made in the watch rail.
  useEffect(() => {
    const sync = () => { const next = loadWatch(market); setSymbols((prev) => (JSON.stringify(prev) === JSON.stringify(next) ? prev : next)) }
    sync()
    window.addEventListener(WATCH_EVENT, sync)
    return () => window.removeEventListener(WATCH_EVENT, sync)
  }, [market])
  useEffect(() => { setQuotes({}) }, [market])
  const [quotes, setQuotes] = useState({})
  const ctx = useSymbolContextMenu()
  const stripRef = useRef(null)

  // Only while the strip is on screen and the tab is visible
  useEffect(() => {
    if (!symbols.length) return
    let cancelled = false
    async function poll() {
      try {
        const r = await api.getSnapshots(symbols.join(','))
        if (cancelled) return
        setQuotes(r?.snapshots || {})
      } catch {}
    }
    const stop = startPolling(poll, 10000, { el: stripRef.current })
    return () => { cancelled = true; stop() }
  }, [symbols])

  const items = symbols.map((s) => {
    const q = quotes[s]
    const last = q?.latestTrade?.p ?? q?.minuteBar?.c ?? q?.dailyBar?.c
    const prev = q?.prevDailyBar?.c
    const pct = last && prev ? ((last - prev) / prev) * 100 : null
    return { symbol: s, last, pct }
  })

  if (items.length === 0) return null

  // Duplicate the list to make the loop seamless
  const loop = [...items, ...items]

  return (
    <div ref={stripRef} className="relative h-7 bg-surf-2/60 border-b border-white/[0.06] overflow-hidden group">
      <div className="absolute inset-y-0 left-0 w-12 bg-gradient-to-r from-surf-0 to-transparent z-10 pointer-events-none" />
      <div className="absolute inset-y-0 right-0 w-12 bg-gradient-to-l from-surf-0 to-transparent z-10 pointer-events-none" />
      <div className="flex items-center gap-6 px-4 whitespace-nowrap ticker-track group-hover:[animation-play-state:paused]"
        style={{
          animation: 'ticker-scroll 60s linear infinite',
          width: 'max-content',
        }}>
        {loop.map((it, i) => {
          if (it.last == null) return null
          const up = (it.pct ?? 0) >= 0
          return (
            <button
              key={`${it.symbol}-${i}`}
              onClick={() => setSymbol(it.symbol)}
              onContextMenu={(e) => ctx.onContextMenu(e, it.symbol)}
              className="inline-flex items-baseline gap-2 text-xs font-mono tabular hover:bg-white/[0.05] px-1.5 py-0.5 rounded transition"
            >
              <span className="font-semibold text-ink-1">{it.symbol}</span>
              <span className="text-ink-2">{fmt(it.last)}</span>
              <span className={up ? 'text-up' : 'text-down'}>
                {it.pct != null ? fmtSignedPct(it.pct, 2) : ''}
              </span>
            </button>
          )
        })}
      </div>
      {/* keyframes injected inline so the component is self-contained */}
      <style>{`
        @keyframes ticker-scroll {
          from { transform: translateX(0); }
          to   { transform: translateX(-50%); }
        }
      `}</style>
      {ctx.menu}
    </div>
  )
}
