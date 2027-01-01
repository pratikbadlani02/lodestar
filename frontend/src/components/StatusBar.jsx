// Persistent status bar at the bottom of every page. Shows market session,
// connection state, account snapshot, API latency, and a ⌘K hint.

import { useEffect, useState } from 'react'
import { Wifi, WifiOff, Clock, Zap } from 'lucide-react'
import { api } from '../lib/api'
import { useStore, selectAccount } from '../lib/store'
import { useMarket, useMarketSession } from '../lib/MarketContext'
import { startPolling } from '../lib/polling'
import { fmt, fmtBig, fmtSignedPct, signClass } from './ui/format'

const sessionTone = { regular: 'text-up bg-up/10', pre: 'text-info bg-info/10', post: 'text-warn bg-warn/10', closed: 'text-ink-4 bg-white/[0.04]' }

// ── Component ──────────────────────────────────────────────────
function amount(value) {
  return value == null || value === '' || !Number.isFinite(Number(value)) ? null : Number(value)
}

export default function StatusBar({ control, authed = false }) {
  const session = useMarketSession()
  const { market, meta } = useMarket()
  const snapshot = useStore(selectAccount)
  const account = authed && snapshot?.market === market && snapshot.currency === meta.currency ? snapshot : null
  const connected = useStore(state => state.wsConnected)
  const [latency, setLatency] = useState(null)
  const [online, setOnline] = useState(typeof navigator !== 'undefined' ? navigator.onLine : true)
  const [lastSync, setLastSync] = useState(null)

  // Browser online/offline events
  useEffect(() => {
    function on() { setOnline(true) }
    function off() { setOnline(false) }
    window.addEventListener('online', on)
    window.addEventListener('offline', off)
    return () => { window.removeEventListener('online', on); window.removeEventListener('offline', off) }
  }, [])

  useEffect(() => {
    let cancelled = false
    async function tick() {
      const t0 = performance.now()
      try {
        await api.liveness()
        if (cancelled) return
        setLatency(Math.round(performance.now() - t0))
        setLastSync(Date.now())
      } catch {
        if (!cancelled) setLatency(null)
      }
    }
    const stop = startPolling(tick, 15000)
    return () => { cancelled = true; stop() }
  }, [])

  const equity = amount(account?.equity)
  const bp = amount(account?.buying_power)
  const dayPnl = amount(account?.day_pl)
  const lastEq = equity != null && dayPnl != null ? equity - dayPnl : null
  const dayPct = lastEq > 0 ? (dayPnl / lastEq) * 100 : null
  const wsHealthy = online && (authed ? connected : latency != null)
  const mode = market === 'in' ? 'paper' : control?.mode
  const verified = mode && account?.mode === mode

  function lastSyncLabel() {
    if (!lastSync) return '—'
    const s = Math.max(0, Math.round((Date.now() - lastSync) / 1000))
    if (s < 60) return `${s}s ago`
    return `${Math.round(s / 60)}m ago`
  }

  // Latency badge color
  const latTone =
    latency == null ? 'text-ink-5' :
    latency < 150   ? 'text-up' :
    latency < 400   ? 'text-warn' : 'text-down'

  return (
    <footer className="h-7 px-2 md:px-3 flex items-center gap-2 md:gap-3 text-2xs font-mono tabular border-t border-white/[0.06] bg-surf-1/85 backdrop-blur z-20 overflow-hidden">
      {/* Market session + clock */}
      <span title="Estimated weekday schedule. Excludes holidays, early closes and halts."
        className={`inline-flex items-center gap-1.5 px-1.5 py-px rounded shrink-0 ${sessionTone[session.state]}`}>
        <span className={`w-1.5 h-1.5 rounded-full ${session.state === 'regular' ? 'bg-up soft-pulse' : session.state === 'pre' ? 'bg-info' : session.state === 'post' ? 'bg-warn' : 'bg-ink-5'}`} />
        <span className="font-semibold uppercase">{session.label} (est.)</span>
      </span>
      <span className="text-ink-3 shrink-0">
        <Clock size={10} className="inline-block -mt-0.5 mr-1" />
        {session.time} <span className="text-ink-5">{session.zone}</span>
      </span>
      <span className="text-ink-5 hidden sm:inline">·</span>
      <span className="text-ink-4 hidden sm:inline shrink-0">→ {session.next}</span>

      {/* Connection */}
      <span className={`inline-flex items-center gap-1 ml-2 md:ml-3 shrink-0 ${wsHealthy ? 'text-up' : 'text-down'}`}>
        {wsHealthy ? <Wifi size={11} /> : <WifiOff size={11} />}
        <span className="hidden sm:inline">{wsHealthy ? 'connected' : !online ? 'offline' : authed ? 'reconnecting' : 'unavailable'}</span>
      </span>

      {/* Latency */}
      <span className={`hidden sm:inline-flex items-center gap-1 shrink-0 ${latTone}`}>
        <Zap size={11} />
        {latency != null ? `${latency}ms` : '—'}
      </span>

      {/* Center: account snapshot — hidden on small screens */}
      <div className="flex-1 hidden lg:flex items-center justify-center gap-4 text-ink-3 min-w-0">
        {equity != null && (
          <>
            <span><span className="text-ink-5 mr-1">EQ</span><span className="text-ink-1">{meta.symbol}{fmtBig(equity)}</span></span>
            {bp != null && <span><span className="text-ink-5 mr-1">BP</span>{meta.symbol}{fmtBig(bp)}</span>}
            {dayPnl != null && (
              <span className="inline-flex items-center gap-1">
                <span className="text-ink-5">PnL</span>
                <span className={signClass(dayPnl)}>
                  {dayPnl >= 0 ? '+' : '-'}{meta.symbol}{fmt(Math.abs(dayPnl))}{dayPct != null && ` (${fmtSignedPct(dayPct)})`}
                </span>
              </span>
            )}
            <span className={`text-2xs px-1.5 py-px rounded ${!verified ? 'text-warn' : mode === 'live' ? 'bg-down/15 text-down' : 'bg-up/15 text-up'}`}>
              {verified ? mode.toUpperCase() : 'UNKNOWN'}
            </span>
          </>
        )}
      </div>
      <div className="flex-1 lg:hidden" />

      {/* Right: last sync + ⌘K hint */}
      <span className="text-ink-5 hidden md:inline shrink-0">ping {lastSyncLabel()}</span>
      <button
        onClick={() => window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', metaKey: true, ctrlKey: true, bubbles: true }))}
        className="hidden sm:inline-flex items-center gap-1 text-ink-4 hover:text-accent transition shrink-0"
        title="Open command palette"
      >
        <kbd className="bg-white/[0.04] border border-white/[0.06] rounded px-1 py-px font-mono">⌘K</kbd>
      </button>
    </footer>
  )
}
