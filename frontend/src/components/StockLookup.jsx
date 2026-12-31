// Search any stock by ticker or company name, see its profile and analyst view, find which
// subsectors it is already in, and (admins) add it to the right one — the suggestion comes from
// the stock's industry, and can be overridden.
import { useEffect, useMemo, useRef, useState } from 'react'
import { Search, X, Plus, ArrowRight, Sparkles } from 'lucide-react'
import { api } from '../lib/api'
import { toast } from '../lib/toast'
import { cacheDelete } from '../lib/subsectorCache'
import { searchSymbols, exchangeLabel } from '../lib/symbolDirectory'
import { Card, Button, Input, Select, Pill } from './ui/primitives'
import { StockCardBody, useStockCard } from './StockCard'

const TICKER = /^[A-Za-z]{1,5}([.-][A-Za-z])?$/

export default function StockLookup({ taxonomy, isAdmin, current, onOpen, onAdded }) {
  const [query, setQuery] = useState('')
  const [focus, setFocus] = useState(false)
  const [active, setActive] = useState(null)
  const [target, setTarget] = useState('')
  const [busy, setBusy] = useState(false)
  const boxRef = useRef(null)
  const { card, error, loading } = useStockCard(active)

  // symbol -> subsectors it is in (from the taxonomy we already loaded)
  const memberOf = useMemo(() => {
    const m = {}
    for (const sec of taxonomy?.sectors || []) {
      for (const sub of sec.subsectors) {
        for (const s of sub.symbols) (m[s] ||= []).push({ slug: sub.slug, name: sub.name, sector: sec.slug })
      }
    }
    return m
  }, [taxonomy])

  const results = useMemo(() => {
    const q = query.trim()
    if (!q) return []
    const qu = q.toUpperCase(), ql = q.toLowerCase()
    const scored = new Map()
    const consider = (s, n, base) => {
      const nl = (n || '').toLowerCase()
      let score = 0
      if (s === qu) score = 1000
      else if (s.startsWith(qu)) score = 720 - s.length
      else if (nl.startsWith(ql)) score = 540
      else if (nl.includes(` ${ql}`)) score = 420
      else if (nl.includes(ql)) score = 240
      else return
      const prev = scored.get(s)
      if (!prev || prev.score < score + base) scored.set(s, { s, n: n || prev?.n, score: score + base })
    }
    for (const [s, n] of Object.entries(taxonomy?.names || {})) consider(s, n, 0)
    for (const it of searchSymbols(q, 12, [], 'us')) consider(it.s, it.n, -5)
    // A complete ticker you typed that we don't list can still be looked up (ranked just under a listed exact match).
    if (TICKER.test(q) && !scored.has(qu)) scored.set(qu, { s: qu, n: null, score: 950 })
    return [...scored.values()].sort((a, b) => b.score - a.score).slice(0, 8)
  }, [query, taxonomy])

  // Pre-select the destination: the suggested subsector, else the one being viewed.
  useEffect(() => {
    if (!card) return
    const sug = card.suggestion
    if (sug?.confidence === 'high') setTarget(sug.subsector)
    else if (sug?.sector && current) {
      const sec = taxonomy?.sectors.find((s) => s.slug === sug.sector)
      setTarget(sec?.subsectors.some((x) => x.slug === current) ? current : '')
    } else setTarget(current || '')
  }, [card?.symbol])

  useEffect(() => {
    const away = (e) => { if (boxRef.current && !boxRef.current.contains(e.target)) setFocus(false) }
    document.addEventListener('mousedown', away)
    return () => document.removeEventListener('mousedown', away)
  }, [])

  function pick(sym) {
    setActive(sym); setQuery(''); setFocus(false)
  }
  function onKey(e) {
    if (e.key === 'Enter') { e.preventDefault(); if (results[0]) pick(results[0].s) }
    if (e.key === 'Escape') { setFocus(false); setQuery('') }
  }

  async function add() {
    if (!target) return
    setBusy(true)
    try {
      const r = await api.placeStocks({ symbols: [card.symbol], target, auto: false })
      if (r.placed.length) {
        const p = r.placed[0]
        toast.success(`${card.symbol} added to ${p.subsector}`)
        cacheDelete(`card:${card.symbol}`)
        await onAdded([p])
        setActive(null)
      } else {
        toast.info(r.skipped[0]?.reason ? `${card.symbol}: ${r.skipped[0].reason}` : 'Nothing added')
      }
    } catch (e) {
      toast.error('Could not add', { description: e.message })
    } finally { setBusy(false) }
  }

  const sug = card?.suggestion

  return (
    <div className="mb-4" ref={boxRef}>
      <div className="relative max-w-xl">
        <Search size={14} className="absolute left-3 top-1/2 -translate-y-1/2 text-ink-4 pointer-events-none" />
        <Input value={query} onChange={(e) => { setQuery(e.target.value); setFocus(true) }} onFocus={() => setFocus(true)}
          onKeyDown={onKey} className="!pl-9" aria-label="Search a stock"
          placeholder="Search a stock by ticker or company name…" />
        {focus && results.length > 0 && (
          <div className="absolute z-30 left-0 right-0 mt-1 card-surface border border-white/[0.12] bg-surf-2 shadow-2xl overflow-hidden">
            {results.map((r) => (
              <button key={r.s} onClick={() => pick(r.s)}
                className="w-full text-left px-3 py-2 flex items-center gap-3 hover:bg-white/[0.05] transition">
                <span className="font-mono font-semibold text-sm text-ink-1 shrink-0">{r.s}<span className="block text-2xs font-normal text-ink-4">{exchangeLabel(r.s)}</span></span>
                <span className="text-xs text-ink-3 truncate flex-1">{r.n || 'Look up this ticker'}</span>
                <span className="text-2xs text-ink-4 truncate max-w-[180px]">
                  {memberOf[r.s]?.length ? memberOf[r.s].map((m) => m.name).slice(0, 2).join(', ') : 'not in any subsector'}
                </span>
              </button>
            ))}
          </div>
        )}
      </div>

      {active && (
        <Card className="mt-3 p-4 max-w-4xl">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-2xs font-semibold text-ink-2 uppercase tracking-[0.14em]">Stock lookup</h3>
            <button onClick={() => setActive(null)} className="text-ink-4 hover:text-ink-1" aria-label="Close"><X size={14} /></button>
          </div>
          {loading && <div className="text-xs text-ink-3 py-4">Loading {active}…</div>}
          {error && <div className="text-xs text-ink-3 py-2">No data found for {active} ({error}).</div>}
          {card && (
            <div className="grid md:grid-cols-[minmax(0,420px)_1fr] gap-6">
              <StockCardBody card={card} />
              <div className="space-y-4">
                <div>
                  <div className="text-2xs uppercase tracking-wider text-ink-4 mb-1.5">Already in</div>
                  {card.memberships.length ? (
                    <div className="space-y-1">
                      {card.memberships.map((m) => (
                        <button key={m.slug} onClick={() => onOpen(m.sector, m.slug)}
                          className="flex items-center gap-2 text-xs text-ink-2 hover:text-accent transition">
                          <ArrowRight size={11} /> {m.name} <span className="text-ink-5">· {m.sector_name}</span>
                        </button>
                      ))}
                    </div>
                  ) : <div className="text-xs text-ink-4">Not in any subsector yet.</div>}
                </div>

                <div>
                  <div className="text-2xs uppercase tracking-wider text-ink-4 mb-1.5">Where it belongs</div>
                  {sug?.subsector ? (
                    <div className="flex items-start gap-2 text-xs text-ink-2">
                      <Sparkles size={13} className="text-accent mt-0.5 shrink-0" />
                      <span><span className="font-semibold text-ink-1">{sug.subsector_name}</span> ({sug.sector_name}) — based on {sug.reason}.</span>
                    </div>
                  ) : (
                    <div className="text-xs text-ink-3">
                      {sug?.sector_name ? `${sug.sector_name} — ${sug.reason}. Pick the subsector below.` : `Couldn't tell (${sug?.reason || 'no data'}). Pick one below.`}
                    </div>
                  )}
                </div>

                {isAdmin ? (
                  <div className="flex items-center gap-2 flex-wrap">
                    <Select value={target} onChange={(e) => setTarget(e.target.value)} className="!py-1.5 !text-xs max-w-[280px]">
                      <option value="">Choose a subsector…</option>
                      {(taxonomy?.sectors || []).map((sec) => (
                        <optgroup key={sec.slug} label={sec.name}>
                          {sec.subsectors.map((s) => <option key={s.slug} value={s.slug}>{s.name}</option>)}
                        </optgroup>
                      ))}
                    </Select>
                    <Button size="sm" variant="primary" icon={Plus} onClick={add} disabled={busy || !target}>
                      {card.memberships.some((m) => m.slug === target) ? 'Already there' : 'Add'}
                    </Button>
                    {target && sug?.subsector && target !== sug.subsector && (
                      <Pill variant="warn">differs from suggestion</Pill>
                    )}
                  </div>
                ) : (
                  <div className="text-2xs text-ink-4">Only admins can add stocks to subsectors.</div>
                )}
              </div>
            </div>
          )}
        </Card>
      )}
    </div>
  )
}
