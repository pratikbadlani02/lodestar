import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { Boxes, RefreshCw, Plus, RotateCcw, Star, X, Loader2, Download, Link2, HelpCircle } from 'lucide-react'
import { api } from '../lib/api'
import { toast } from '../lib/toast'
import {
  PageShell, PageHeader, Card, SectionHeader, Button, IconButton, Input, Select,
  Pill, TabStrip, DataTable, DataCell, Alert, SkeletonRows, Sparkline,
} from '../components/ui/primitives'
import EmptyState from '../components/ui/EmptyState'
import StockLookup from '../components/StockLookup'
import { StockHover } from '../components/StockCard'
import SubsectorAiSummary from '../components/SubsectorAiSummary'
import { SubsectorInfoProvider, SubsectorHover, SectorHover, SubsectorAbout } from '../components/SubsectorInfo'
import { useSymbolContextMenu } from '../components/ui/ContextMenu'
import { useSymbol } from '../lib/SymbolContext'
import { TTL_OPTIONS, getTtl, setTtl, cacheGet, cacheSet, cacheDelete } from '../lib/subsectorCache'
import { fmtBig, fmtSignedPct, signClass } from '../components/ui/format'

const PERIODS = [
  ['1d', '1D'], ['1w', '1W'], ['1m', '1M'], ['3m', '3M'], ['ytd', 'YTD'],
]

// Valuation / growth columns (better: which direction is "good" for the best/worst tint).
const METRICS = [
  { key: 'pe',           label: 'P/E',        kind: 'x',   better: 'low', term: 'pe'  },
  { key: 'fwd_pe',       label: 'Fwd P/E',    kind: 'x',   better: 'low', term: 'fwdpe'  },
  { key: 'ps',           label: 'P/S',        kind: 'x',   better: 'low', term: 'ps'  },
  { key: 'ev_ebitda',    label: 'EV/EBITDA',  kind: 'x',   better: 'low', term: 'evebitda'  },
  { key: 'rev_growth',   label: 'Rev growth', kind: 'pct', better: 'high', term: 'revgrowth' },
  { key: 'eps_growth',   label: 'EPS growth', kind: 'pct', better: 'high', term: 'epsgrowth' },
  { key: 'gross_margin', label: 'Gross mgn',  kind: 'pct', better: 'high', term: 'grossmargin' },
  { key: 'op_margin',    label: 'Op mgn',     kind: 'pct', better: 'high', term: 'opmargin' },
]
const METRIC_BY_KEY = Object.fromEntries(METRICS.map((m) => [m.key, m]))

const BREADTH = [
  { key: 'up_1d',     label: 'Up today' },
  { key: 'up_1m',     label: 'Up 1M' },
  { key: 'above_50',  label: '> 50d avg', term: 'ma50200' },
  { key: 'above_200', label: '> 200d avg', term: 'ma50200' },
  { key: 'near_high', label: 'Near 52w high', term: 'high52' },
]

const fmtX = (v) => (v == null ? '—' : `${Number(v).toFixed(1)}x`)
const fmtFrac = (v) => (v == null ? '—' : `${(Number(v) * 100).toFixed(1)}%`)
// Dollar amounts from SEC filings (last 12 months): $12.34B, -$1.20B.
const fmtUsd = (v) => (v == null ? '—' : `${v < 0 ? '-' : ''}$${fmtBig(Math.abs(v))}`)
const FIN_COLS = [
  { key: 'revenue', label: 'Revenue', term: 'revenue' },
  { key: 'net_income', label: 'Net income', term: 'earnings' },
  { key: 'op_cf', label: 'Op cash flow', term: 'opcf' },
  { key: 'fcf', label: 'Free cash flow', term: 'fcf' },
]
const fmtMetric = (m, v) => (m.kind === 'x' ? fmtX(v) : fmtFrac(v))
const fmtShare = (v) => (v == null ? '—' : `${Math.round(v)}%`)
const fmtPts = (v, d = 1) => (v == null ? '—' : `${v >= 0 ? '+' : ''}${v.toFixed(d)} pts`)

function Chg({ v, d = 2 }) {
  return <DataCell value={v} signed percent decimals={d} />
}

function ageText(ts) {
  if (!ts) return null
  const sec = Math.max(0, Date.now() / 1000 - ts)
  if (sec < 90) return 'just now'
  if (sec < 5400) return `${Math.round(sec / 60)} min ago`
  if (sec < 172800) return `${Math.round(sec / 3600)} h ago`
  return `${Math.round(sec / 86400)} d ago`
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

// ── "How to read this page" (shown the first time, then on demand) ─────────
const GUIDE_KEY = 'lodestar_sub_guide_seen_v1'
function HowToRead({ onClose }) {
  const items = [
    ['Sector → subsector', 'A sector (e.g. Technology) is split into subsectors (e.g. Semiconductors, Cybersecurity) so you compare like with like. Hover a sector tab or a tile to read what it is.'],
    ['Tiles', 'Big % is today’s average move; the small row is 1W / 1M / 3M / YTD. Every stock counts equally, so it shows the typical company, not just the giants.'],
    ['vs SPY', 'Points ahead (+) or behind (−) the S&P 500 index fund. Green means the group is beating the market.'],
    ['Valuation vs growth', 'Cheap isn’t always good and expensive isn’t always bad: the chart shows what you pay (x-axis) against how fast the group grows (y-axis). Top-left = growing fast for a lower price.'],
    ['Breadth', 'How many names are rising or in an uptrend. A strong group moves broadly, not on one stock.'],
    ['Dotted column titles', 'Hover any dotted-underline heading (P/E, EV/EBITDA, …) for a plain-English definition.'],
  ]
  return (
    <Card className="p-4 mb-4">
      <div className="flex items-start justify-between gap-3">
        <div className="text-2xs font-semibold text-ink-2 uppercase tracking-[0.14em] mb-2">How to read this page</div>
        <button onClick={onClose} className="text-ink-4 hover:text-ink-1" aria-label="Hide guide"><X size={14} /></button>
      </div>
      <div className="grid md:grid-cols-2 gap-x-6 gap-y-2.5">
        {items.map(([t, d]) => (
          <div key={t}><div className="text-xs font-semibold text-ink-1">{t}</div><div className="text-xs text-ink-3 leading-relaxed">{d}</div></div>
        ))}
      </div>
    </Card>
  )
}

// ── Performance tile ────────────────────────────────────────────
function Tile({ s, win, active, onClick }) {
  const d1 = s.performance['1d']
  const rel = s.relative?.[win]
  const tint = d1 == null ? '' : d1 >= 0 ? 'border-up/30' : 'border-down/30'
  return (
    <button
      onClick={onClick}
      className={`text-left w-full h-full card-surface card-surface-hover transition p-3.5 border ${
        active ? 'border-accent/60 ring-1 ring-accent/40' : tint || 'border-white/[0.06]'
      }`}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="text-sm font-semibold text-ink-1 leading-snug">{s.name}</div>
          {s.adjacent && <div className="text-2xs text-ink-4 mt-0.5">GICS: {s.gics_sector}</div>}
          {s.thematic && <div className="text-2xs text-accent mt-0.5">Thematic</div>}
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
      <div className="flex items-end justify-between gap-2 mt-3">
        <div className="min-w-0">
          <div className="text-2xs text-ink-4">vs SPY · {win.toUpperCase()}</div>
          <div className={`text-xs font-mono tabular font-semibold ${signClass(rel)}`}>{fmtPts(rel)}</div>
        </div>
        <span title="Equal-weight index, last ~6 months">
          <Sparkline values={s.spark} width={96} height={26} />
        </span>
      </div>
      <div className="flex items-center justify-between mt-2.5 text-2xs text-ink-4">
        <span>
          {s.names} names
          {s.breadth?.above_200 != null && <> · {fmtShare(s.breadth.above_200)} &gt; 200d</>}
        </span>
        <span className="font-mono tabular">{fmtBig(s.market_cap.total)}</span>
      </div>
    </button>
  )
}

// ── Valuation vs growth bubble chart ────────────────────────────
const CHART_X = ['fwd_pe', 'pe', 'ps', 'ev_ebitda']
const CHART_Y = ['rev_growth', 'eps_growth', 'op_margin', 'gross_margin']
const LOG_TICKS = [1, 2, 3, 5, 8, 10, 15, 20, 30, 50, 80, 100, 150, 200, 300, 500]

function ValueGrowthChart({ rows, selected, onSelect }) {
  const [xk, setXk] = useState('fwd_pe')
  const [yk, setYk] = useState('rev_growth')
  const [logX, setLogX] = useState(true)
  const [show, setShow] = useState('all')            // all | core | themes
  const [hover, setHover] = useState(null)
  const W = 900, H = 440, L = 58, R = 26, T = 18, B = 46

  const pts = useMemo(() => rows
    .filter((r) => r.median[xk] != null && r.median[xk] > 0 && r.median[yk] != null)
    .filter((r) => show === 'all' || (show === 'themes') === !!r.thematic)
    .map((r) => ({ slug: r.slug, name: r.name, x: r.median[xk], y: r.median[yk] * 100, cap: r.market_cap.total || 0, thematic: !!r.thematic })),
  [rows, xk, yk, show])

  const geo = useMemo(() => {
    if (pts.length < 2) return null
    const xs = pts.map((p) => p.x).sort((a, b) => a - b)
    const ys = pts.map((p) => p.y).sort((a, b) => a - b)
    const med = (a) => a[Math.floor((a.length - 1) / 2)]
    // Extreme multiples (loss-makers, tiny caps) would squash everything: clamp the axis and flag them.
    const xCap = Math.max(xs[Math.floor(0.85 * (xs.length - 1))] * 1.5, med(xs) * 2.2, 8)
    const xHi = Math.min(xs[xs.length - 1], xCap) * 1.12
    const xLo = logX ? Math.max(Math.min(xs[0], xHi / 4) * 0.8, 0.5) : 0
    const yLo = Math.min(0, ys[0]) * 1.08
    const yHi = Math.max(1, ys[ys.length - 1]) * 1.1
    const fx = (v) => {
      const c = Math.min(Math.max(v, xLo || 0.0001), xHi)
      return L + (logX ? (Math.log(c) - Math.log(xLo)) / (Math.log(xHi) - Math.log(xLo)) : c / xHi) * (W - L - R)
    }
    const fy = (v) => T + (1 - (v - yLo) / (yHi - yLo)) * (H - T - B)
    const maxCap = Math.max(1, ...pts.map((p) => p.cap))
    const items = pts.map((p) => ({ ...p, cx: fx(p.x), cy: fy(p.y), r: 4 + 13 * Math.sqrt(p.cap / maxCap), clipped: p.x > xHi }))

    // Greedy label placement: biggest first, try 8 spots around the bubble, skip if it would
    // touch another label or bubble. Skipped labels appear on hover instead.
    const boxes = items.map((p) => ({ x: p.cx - p.r, y: p.cy - p.r, w: p.r * 2, h: p.r * 2 }))
    const placed = []
    const hit = (a, b) => a.x < b.x + b.w && a.x + a.w > b.x && a.y < b.y + b.h && a.y + a.h > b.y
    const labels = {}
    const order = [...items].sort((a, b) => (b.slug === selected) - (a.slug === selected) || b.cap - a.cap)
    for (const p of order) {
      const text = (p.name.length > 24 ? `${p.name.slice(0, 23)}…` : p.name) + (p.clipped ? ` (${p.x.toFixed(0)}x ▸)` : '')
      const w = text.length * 5.6 + 4, h = 13, g = p.r + 4
      const spots = [
        { x: p.cx + g, y: p.cy - h / 2, a: 'start' }, { x: p.cx - g - w, y: p.cy - h / 2, a: 'end' },
        { x: p.cx - w / 2, y: p.cy - g - h, a: 'middle' }, { x: p.cx - w / 2, y: p.cy + g, a: 'middle' },
        { x: p.cx + g * 0.7, y: p.cy - g - h * 0.6, a: 'start' }, { x: p.cx + g * 0.7, y: p.cy + g * 0.7, a: 'start' },
        { x: p.cx - g * 0.7 - w, y: p.cy - g - h * 0.6, a: 'end' }, { x: p.cx - g * 0.7 - w, y: p.cy + g * 0.7, a: 'end' },
      ]
      for (const s of spots) {
        const box = { x: s.x, y: s.y, w, h }
        if (box.x < 2 || box.x + w > W - 2 || box.y < T - 6 || box.y + h > H - B + 4) continue
        if (placed.some((q) => hit(box, q))) continue
        if (boxes.some((q, i) => items[i] !== p && hit(box, q))) continue
        placed.push(box)
        labels[p.slug] = { text, x: s.a === 'start' ? s.x : s.a === 'end' ? s.x + w : s.x + w / 2, y: s.y + 10, anchor: s.a }
        break
      }
    }

    // Axis ticks
    const xTicks = logX
      ? LOG_TICKS.filter((t) => t >= xLo * 1.02 && t <= xHi)
      : Array.from({ length: 6 }, (_, i) => (xHi / 5) * i)
    const yTicks = Array.from({ length: 5 }, (_, i) => yLo + ((yHi - yLo) / 4) * i)
    return { items, labels, xTicks, yTicks, fx, fy, xMed: med(xs), yMed: med(ys), clipped: items.filter((p) => p.clipped), hidden: items.length - Object.keys(labels).length }
  }, [pts, logX, selected])

  const focus = geo?.items.find((p) => p.slug === (hover || selected))
  const xLabel = METRIC_BY_KEY[xk].label, yLabel = METRIC_BY_KEY[yk].label

  return (
    <Card className="overflow-hidden">
      <SectionHeader icon={Boxes} title="Valuation vs growth"
        action={
          <div className="flex items-center gap-2 flex-wrap justify-end">
            <Select value={show} onChange={(e) => setShow(e.target.value)} className="!py-1 !text-xs">
              <option value="all">All subsectors</option>
              <option value="core">Core only</option>
              <option value="themes">Emerging themes only</option>
            </Select>
            <Select value={yk} onChange={(e) => setYk(e.target.value)} className="!py-1 !text-xs">
              {CHART_Y.map((k) => <option key={k} value={k}>↑ {METRIC_BY_KEY[k].label}</option>)}
            </Select>
            <Select value={xk} onChange={(e) => setXk(e.target.value)} className="!py-1 !text-xs">
              {CHART_X.map((k) => <option key={k} value={k}>→ {METRIC_BY_KEY[k].label}</option>)}
            </Select>
            <label className="flex items-center gap-1 text-xs text-ink-3 cursor-pointer select-none">
              <input type="checkbox" checked={logX} onChange={(e) => setLogX(e.target.checked)} /> Log x
            </label>
          </div>
        } />
      {!geo ? (
        <div className="p-6 text-xs text-ink-4">Not enough data yet — fundamentals are still loading.</div>
      ) : (
        <div className="p-2">
          <div className="px-3 pb-1 min-h-[20px] text-xs text-ink-3">
            {focus ? (
              <>
                <span className="font-semibold text-ink-1">{focus.name}</span>
                {' · '}{xLabel} <span className="font-mono text-ink-1">{focus.x.toFixed(1)}x</span>
                {' · '}{yLabel} <span className="font-mono text-ink-1">{focus.y.toFixed(1)}%</span>
                {' · '}total cap <span className="font-mono text-ink-1">{fmtBig(focus.cap)}</span>
              </>
            ) : 'Hover a bubble for details · click to select it below'}
          </div>
          <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto" role="img"
            aria-label="Median valuation against median growth per subsector"
            onMouseLeave={() => setHover(null)}>
            {/* "Cheaper and growing faster" corner */}
            <rect x={L} y={T} width={Math.max(0, geo.fx(geo.xMed) - L)} height={Math.max(0, geo.fy(geo.yMed) - T)}
              fill="rgb(var(--c-up) / 0.05)" />
            <text x={L + 8} y={T + 14} fontSize="10" fill="rgb(var(--c-up) / 0.8)">cheaper &amp; faster-growing</text>
            {geo.yTicks.map((t) => (
              <g key={`y${t}`}>
                <line x1={L} x2={W - R} y1={geo.fy(t)} y2={geo.fy(t)} stroke="rgb(var(--c-overlay) / 0.07)" />
                <text x={L - 8} y={geo.fy(t) + 3} textAnchor="end" fontSize="10" fill="rgb(var(--c-ink-4))">{t.toFixed(0)}%</text>
              </g>
            ))}
            {geo.xTicks.map((t) => (
              <g key={`x${t}`}>
                <line y1={T} y2={H - B} x1={geo.fx(t)} x2={geo.fx(t)} stroke="rgb(var(--c-overlay) / 0.05)" />
                <text x={geo.fx(t)} y={H - B + 16} textAnchor="middle" fontSize="10" fill="rgb(var(--c-ink-4))">{t.toFixed(0)}x</text>
              </g>
            ))}
            {/* medians of what is shown */}
            <line x1={geo.fx(geo.xMed)} x2={geo.fx(geo.xMed)} y1={T} y2={H - B} stroke="rgb(var(--c-ink-4) / 0.6)" strokeDasharray="4 4" />
            <line x1={L} x2={W - R} y1={geo.fy(geo.yMed)} y2={geo.fy(geo.yMed)} stroke="rgb(var(--c-ink-4) / 0.6)" strokeDasharray="4 4" />
            <text x={(L + W - R) / 2} y={H - 8} textAnchor="middle" fontSize="10" fill="rgb(var(--c-ink-3))">
              median {xLabel}{logX ? ' (log scale)' : ''}  ·  cheaper ←
            </text>
            <text transform={`translate(13 ${(T + H - B) / 2}) rotate(-90)`} textAnchor="middle" fontSize="10" fill="rgb(var(--c-ink-3))">
              median {yLabel}
            </text>

            {[...geo.items].sort((a, b) => b.cap - a.cap).map((p) => {
              const on = p.slug === selected
              const hot = p.slug === hover
              const dim = hover && !hot
              const hue = p.thematic ? '--c-warn' : '--c-accent'
              return (
                <g key={p.slug} onClick={() => onSelect(p.slug)} onMouseEnter={() => setHover(p.slug)}
                  className="cursor-pointer" opacity={dim ? 0.25 : 1}>
                  <circle cx={p.cx} cy={p.cy} r={p.r}
                    fill={`rgb(var(${hue}) / ${on || hot ? 0.6 : 0.3})`}
                    stroke={`rgb(var(${hue}))`} strokeWidth={on || hot ? 2 : 1} />
                </g>
              )
            })}
            {geo.items.filter((p) => geo.labels[p.slug] && !hover).map((p) => {
              const l = geo.labels[p.slug]
              return (
                <text key={p.slug} x={l.x} y={l.y} textAnchor={l.anchor} fontSize="10.5" pointerEvents="none"
                  fill={p.slug === selected || p.slug === hover ? 'rgb(var(--c-ink-1))' : 'rgb(var(--c-ink-3))'}
                  fontWeight={p.slug === selected ? 600 : 400}>{l.text}</text>
              )
            })}
            {/* hovered bubble always gets a label, with a backing pill so it stays legible */}
            {focus && hover && (() => {
              const t = focus.name; const w = t.length * 5.9 + 10
              const x = Math.min(Math.max(focus.cx + focus.r + 6, 4), W - w - 4)
              const y = Math.max(focus.cy - 9, 2)
              return (
                <g pointerEvents="none">
                  <rect x={x} y={y} width={w} height={18} rx={4} fill="rgb(var(--c-surf-3))" stroke="rgb(var(--c-ink-5))" />
                  <text x={x + 5} y={y + 12.5} fontSize="10.5" fill="rgb(var(--c-ink-1))">{t}</text>
                </g>
              )
            })()}
          </svg>
          <div className="px-3 pb-2 text-2xs text-ink-4 space-y-0.5">
            <div>
              Bubble size = total market cap · <span className="text-accent">blue</span> = core subsectors, <span className="text-warn">amber</span> = emerging-tech themes ·
              dashed lines = medians of what is shown · green corner = cheaper than median and growing faster.
            </div>
            {(geo.hidden > 0 || geo.clipped.length > 0) && (
              <div>
                {geo.hidden > 0 && <>{geo.hidden} label{geo.hidden === 1 ? '' : 's'} hidden to avoid overlap — hover a bubble to see it. </>}
                {geo.clipped.length > 0 && <>Beyond the axis (drawn at the edge): {geo.clipped.map((p) => `${p.name} ${p.x.toFixed(0)}x`).join(', ')}.</>}
              </div>
            )}
          </div>
        </div>
      )}
    </Card>
  )
}

// ── Comparison table (valuation & growth | breadth & trend) ─────
function Comparison({ rows, selected, onSelect, win }) {
  const [view, setView] = useState('valuation')
  const [sort, setSort] = useState({ key: 'name', dir: 'asc' })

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
    if (key === 'rel') return r.relative?.[win]
    if (key.startsWith('perf_')) return r.performance[key.slice(5)]
    if (key.startsWith('br_')) return r.breadth?.[key.slice(3)]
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
  }, [rows, sort, win])

  const cover = (r, key) => `${r.coverage[key]}/${r.names} names reporting`
  const nameCol = {
    key: 'name', label: 'Subsector', sortable: true,
    render: (r) => (
      <SubsectorHover slug={r.slug}>
        <span className={selected === r.slug ? 'text-accent font-semibold' : 'text-ink-1'}>{r.name}</span>
      </SubsectorHover>
    ),
  }

  const valuationCols = [
    nameCol,
    { key: 'names', label: 'Names', align: 'right', mono: true, sortable: true, render: (r) => r.names },
    { key: 'cap_total', label: 'Total cap', term: 'marketcap', align: 'right', mono: true, sortable: true, render: (r) => fmtBig(r.market_cap.total) },
    { key: 'cap_median', label: 'Median cap', align: 'right', mono: true, sortable: true, render: (r) => fmtBig(r.market_cap.median) },
    ...METRICS.map((m) => ({
      key: m.key, label: m.label, term: m.term, align: 'right', mono: true, sortable: true,
      render: (r) => (
        <span title={cover(r, m.key)} className={tint(m, r.median[m.key])}>{fmtMetric(m, r.median[m.key])}</span>
      ),
    })),
  ]
  const breadthCols = [
    nameCol,
    ...PERIODS.map(([k, label]) => ({
      key: `perf_${k}`, label, align: 'right', mono: true, sortable: true,
      render: (r) => <Chg v={r.performance[k]} d={1} />,
    })),
    { key: 'rel', label: `vs SPY ${win.toUpperCase()}`, term: 'vsspy', align: 'right', mono: true, sortable: true,
      render: (r) => <span className={signClass(r.relative?.[win])}>{fmtPts(r.relative?.[win])}</span> },
    ...BREADTH.map((b) => ({
      key: `br_${b.key}`, label: b.label, term: b.term, align: 'right', mono: true, sortable: true,
      render: (r) => fmtShare(r.breadth?.[b.key]),
    })),
    { key: 'best', label: 'Best today', align: 'right', mono: true,
      render: (r) => r.best ? <span>{r.best.symbol} <span className="text-up">{fmtSignedPct(r.best.change, 1)}</span></span> : '—' },
    { key: 'worst', label: 'Worst today', align: 'right', mono: true,
      render: (r) => r.worst ? <span>{r.worst.symbol} <span className="text-down">{fmtSignedPct(r.worst.change, 1)}</span></span> : '—' },
    { key: 'spark', label: 'Trend (6M)', align: 'right', render: (r) => <Sparkline values={r.spark} width={80} height={22} /> },
  ]
  const columns = view === 'valuation' ? valuationCols : breadthCols

  function exportCsv() {
    const heads = ['Subsector', 'Sector', 'Names', 'Total mkt cap', 'Median mkt cap',
      ...PERIODS.map(([, l]) => `${l} %`), `vs SPY ${win} (pts)`,
      ...METRICS.map((m) => m.label), ...BREADTH.map((b) => `${b.label} %`)]
    const data = sorted.map((r) => [
      r.name, r.sector_name, r.names, r.market_cap.total, r.market_cap.median,
      ...PERIODS.map(([k]) => r.performance[k]?.toFixed(2)), r.relative?.[win]?.toFixed(2),
      ...METRICS.map((m) => r.median[m.key]),
      ...BREADTH.map((b) => r.breadth?.[b.key]?.toFixed(0)),
    ])
    downloadCsv('subsector-comparison.csv', heads, data)
  }

  return (
    <Card className="overflow-hidden">
      <SectionHeader icon={Boxes}
        title={view === 'valuation' ? 'Valuation & growth — median per subsector' : 'Breadth & momentum'}
        action={
          <div className="flex items-center gap-2">
            <span className="hidden md:inline text-2xs text-ink-4">
              {view === 'valuation' ? 'green = best, red = worst in column · multiples ex-negatives' : 'breadth = share of names'}
            </span>
            <IconButton icon={Download} label="Export CSV" size="sm" onClick={exportCsv} />
          </div>
        } />
      <div className="px-3 pt-1">
        <TabStrip tabs={[['valuation', 'Valuation & growth'], ['breadth', 'Breadth & trend']]} active={view} onChange={setView} />
      </div>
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
  const [sp, setSp] = useSearchParams()

  // Shareable state lives in the URL.
  const sectorSlug = sp.get('sector') || 'technology'
  const selected = sp.get('sub') || null
  const sort = { key: sp.get('sort') || 'market_cap', dir: sp.get('dir') || 'desc' }
  const win = sp.get('win') || '1m'
  const patchSp = useCallback((patch) => {
    setSp((prev) => {
      const next = new URLSearchParams(prev)
      for (const [k, v] of Object.entries(patch)) (v == null ? next.delete(k) : next.set(k, v))
      return next
    }, { replace: true })
  }, [setSp])
  const setSectorSlug = (v) => patchSp({ sector: v, sub: null })
  const setSelected = (v) => patchSp({ sub: v })
  const setSort = (fn) => { const n = fn(sort); patchSp({ sort: n.key, dir: n.dir }) }

  // Which column groups the constituents table shows (all of them are wider than the card).
  const [cols, setColsState] = useState(() => { try { return localStorage.getItem('quant_sub_cols') || 'valuation' } catch { return 'valuation' } })
  const setCols = (v) => { setColsState(v); try { localStorage.setItem('quant_sub_cols', v) } catch { /* private mode */ } }
  const [ttl, setTtlState] = useState(getTtl)       // how long loaded data is reused (seconds)
  const changeTtl = (v) => { setTtl(v); setTtlState(v) }
  const [isAdmin, setIsAdmin] = useState(false)
  const [taxonomy, setTaxonomy] = useState(null)
  const [guide, setGuide] = useState(() => { try { return localStorage.getItem(GUIDE_KEY) !== '1' } catch { return true } })
  const closeGuide = () => { setGuide(false); try { localStorage.setItem(GUIDE_KEY, '1') } catch { /* ignore */ } }
  const [summary, setSummary] = useState(null)
  const [summaryErr, setSummaryErr] = useState(null)
  const [tileSort, setTileSort] = useState('default')
  const [detail, setDetail] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [earnings, setEarnings] = useState({})        // slug -> {symbol: date}
  const [earnEpoch, setEarnEpoch] = useState(0)        // bump to re-fetch earnings after a refresh
  const [newSym, setNewSym] = useState('')
  const [autoPlace, setAutoPlace] = useState(() => localStorage.getItem('quant_sub_autoplace') !== '0')
  const changeAutoPlace = (v) => { setAutoPlace(v); try { localStorage.setItem('quant_sub_autoplace', v ? '1' : '0') } catch { /* ignore */ } }
  const [busy, setBusy] = useState(false)
  const summaryReq = useRef(0)
  const detailReq = useRef(0)

  useEffect(() => {
    api.getMe().then((m) => setIsAdmin(m?.role === 'admin')).catch(() => {})
    api.getSubsectorTaxonomy().then(setTaxonomy).catch((e) => setSummaryErr(e.message))
  }, [])

  // Every load goes through the cache first; `force` (the Refresh button) skips it and asks the
  // server to refetch too. Payloads still loading or with a price error are not cached.
  const loadSummary = useCallback(async (force = false) => {
    const key = `sum:${sectorSlug}`
    const id = ++summaryReq.current
    if (!force) {
      const hit = cacheGet(key, ttl)
      if (hit) { setSummary(hit.data); setSummaryErr(null); return }
    }
    try {
      const d = await api.getSubsectorSummary({ ...(sectorSlug === 'all' ? {} : { sector: sectorSlug }), maxAge: ttl, refresh: force })
      if (id === summaryReq.current) { setSummary(d); setSummaryErr(null) }
      if (!d.fundamentals_pending && !d.price_error) cacheSet(key, d)
    } catch (e) {
      if (id === summaryReq.current) setSummaryErr(e.message)
    }
  }, [sectorSlug, ttl])

  useEffect(() => { setSummary(null) }, [sectorSlug])
  useEffect(() => { loadSummary() }, [loadSummary])

  const loadDetail = useCallback(async (slug = selected, force = false) => {
    if (!slug) return
    const key = `det:${slug}`
    const id = ++detailReq.current
    if (!force) {
      const hit = cacheGet(key, ttl)
      if (hit) { setDetail(hit.data); setDetailLoading(false); return }
    }
    setDetailLoading(true)
    try {
      const d = await api.getSubsector(slug, { maxAge: ttl, refresh: force })
      if (id === detailReq.current) setDetail(d)
      if (!d.fundamentals_pending && !d.price_error) cacheSet(key, d)
    } catch (e) {
      if (id === detailReq.current) toast.error('Could not load subsector', { description: e.message })
    } finally {
      if (id === detailReq.current) setDetailLoading(false)
    }
  }, [selected, ttl])

  // Pick the first subsector when none (or an unknown one) is selected.
  useEffect(() => {
    if (!summary?.subsectors?.length) return
    if (!summary.subsectors.some((s) => s.slug === selected)) setSelected(summary.subsectors[0].slug)
  }, [summary])

  useEffect(() => { setDetail(null) }, [selected])
  useEffect(() => { loadDetail() }, [loadDetail])

  // Once a sector has fully loaded, quietly fetch the rest of its subsectors so switching between
  // them is instant. One at a time; the server already holds the prices and fundamentals by now.
  const summaryPending = summary?.fundamentals_pending || 0
  useEffect(() => {
    if (!summary?.subsectors?.length || summaryPending) return
    let live = true
    ;(async () => {
      for (const sub of summary.subsectors) {
        if (!live) return
        const key = `det:${sub.slug}`
        if (cacheGet(key, ttl)) continue
        try {
          const d = await api.getSubsector(sub.slug, { maxAge: ttl })
          if (!d.fundamentals_pending && !d.price_error) cacheSet(key, d)
        } catch { /* best effort */ }
        await new Promise((r) => setTimeout(r, 120))
      }
    })()
    return () => { live = false }
  }, [summary, ttl])

  // Earnings dates are slow to look up, so they load after the table, once per subsector.
  useEffect(() => {
    if (!selected || earnings[selected]) return
    const key = `earn:${selected}`
    const hit = cacheGet(key, ttl)
    if (hit) { setEarnings((e) => ({ ...e, [selected]: hit.data })); return }
    let live = true
    api.getSubsectorEarnings(selected)
      .then((r) => {
        const map = Object.fromEntries(r.earnings.map((x) => [x.symbol, x.date]))
        cacheSet(key, map)
        if (live) setEarnings((e) => ({ ...e, [selected]: map }))
      })
      .catch(() => { if (live) setEarnings((e) => ({ ...e, [selected]: {} })) })
    return () => { live = false }
  }, [selected, earnEpoch])

  // Fundamentals fill in on the server in the background; keep asking until done.
  const pending = Math.max(summary?.fundamentals_pending || 0, detail?.fundamentals_pending || 0)
  useEffect(() => {
    if (!pending) return
    const t = setTimeout(() => { loadSummary(); loadDetail() }, 5000)
    return () => clearTimeout(t)
  }, [pending, summary, detail])

  // Refresh = ignore every cached copy and refetch prices from the source.
  function refreshAll() {
    cacheDelete('sum:'); cacheDelete('det:'); cacheDelete('earn:')
    setEarnings({}); setEarnEpoch((n) => n + 1)
    loadSummary(true); loadDetail(selected, true)
  }
  // After editing a list only that list's cached data is stale; the server still has prices.
  async function reloadAfterEdit() {
    cacheDelete('sum:'); cacheDelete(`det:${selected}`)
    await Promise.all([loadDetail(selected), loadSummary()])
  }

  // Sorting is done here (not on the server) so changing the sort never needs a fetch.
  const sortedRows = useMemo(() => {
    if (!detail) return []
    const { key, dir } = sort
    const have = detail.constituents.filter((r) => r[key] != null)
    const lack = detail.constituents.filter((r) => r[key] == null)
    have.sort((a, b) => (typeof a[key] === 'string' ? a[key].localeCompare(b[key]) : a[key] - b[key]))
    if (dir === 'desc') have.reverse()
    return [...have, ...lack]
  }, [detail, sort.key, sort.dir])

  async function addSymbol(e) {
    e.preventDefault()
    const symbols = newSym.split(/[\s,]+/).map((x) => x.trim().toUpperCase()).filter(Boolean)
    if (!symbols.length) return
    setBusy(true)
    try {
      // The server works out each stock's correct subsector (when "auto-place" is on) and
      // tells us where it went.
      const r = await api.placeStocks({ symbols, target: selected, auto: autoPlace })
      for (const p of r.placed) {
        toast.success(`${p.symbol} → ${p.subsector}`, { description: p.moved ? `Moved to its correct subsector (${p.reason})` : undefined })
      }
      for (const k of r.skipped) toast.info(`${k.symbol}: ${k.reason}`)
      for (const n of r.needs_choice) {
        toast.warn(`${n.symbol} is a ${n.sector_name || 'different-sector'} stock`, { description: 'Use Search a stock above to pick its subsector.' })
      }
      setNewSym('')
      afterPlacement(r.placed)
    } catch (err) {
      toast.error('Could not add', { description: err.message })
    } finally { setBusy(false) }
  }

  // Refresh taxonomy + caches after stocks were added, and jump to where a stock landed.
  async function afterPlacement(placed) {
    cacheDelete('sum:'); cacheDelete('det:')
    api.getSubsectorTaxonomy().then(setTaxonomy).catch(() => {})
    const moved = placed.find((p) => p.slug !== selected)
    if (moved) patchSp({ sector: sectorSlug === 'all' ? 'all' : moved.sector, sub: moved.slug })
    else await Promise.all([loadDetail(selected), loadSummary()])
  }

  async function removeSymbol(sym) {
    setBusy(true)
    try {
      await api.removeSubsectorSymbol(selected, sym)
      await reloadAfterEdit()
    } catch (err) {
      toast.error('Could not remove', { description: err.message })
    } finally { setBusy(false) }
  }

  async function restoreDefaults() {
    setBusy(true)
    try {
      const r = await api.restoreSubsectorDefaults(selected)
      toast.success(`Restored ${r.restored.length} default${r.restored.length === 1 ? '' : 's'}`)
      await reloadAfterEdit()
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

  function copyLink() {
    navigator.clipboard?.writeText(window.location.href)
      .then(() => toast.success('Link copied'))
      .catch(() => toast.info(window.location.href))
  }

  function exportDetail() {
    const heads = ['Symbol', 'Name', 'Price', ...PERIODS.map(([, l]) => `${l} %`), '% vs 52w high', 'Market cap',
      ...METRICS.map((m) => m.label), ...FIN_COLS.map((m) => `${m.label} (USD)`), 'Next earnings']
    const data = detail.constituents.map((r) => [
      r.symbol, r.name, r.price, ...PERIODS.map(([k]) => r[`change_${k}`]?.toFixed(2)), r.from_high?.toFixed(1),
      r.market_cap, ...METRICS.map((m) => r[m.key]), ...FIN_COLS.map((m) => r[m.key]), earnings[selected]?.[r.symbol],
    ])
    downloadCsv(`${detail.slug}.csv`, heads, data)
  }

  const openSymbol = (sym) => { setSymbol(sym); navigate(`/stocks?symbol=${sym}`) }

  // Tiles: group by industry group / sector, or rank by a window.
  const tiles = useMemo(() => {
    const list = [...(summary?.subsectors || [])]
    if (tileSort !== 'default') {
      const val = (s) => (tileSort === 'cap' ? s.market_cap.total
        : tileSort === 'rel' ? s.relative?.[win] : s.performance[tileSort])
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
  }, [summary, tileSort, sectorSlug, win])

  const soon = (date) => {
    if (!date) return null
    const days = Math.ceil((new Date(date) - new Date(new Date().toDateString())) / 86400000)
    return days >= 0 ? days : null
  }

  const detailCols = [
    { key: 'symbol', label: 'Symbol', sortable: true,
      render: (r) => (
        <div className="flex items-center gap-2" onContextMenu={(e) => ctx.onContextMenu(e, r.symbol)}>
          <StockHover symbol={r.symbol} className="inline-flex items-center gap-2">
            <button onClick={() => openSymbol(r.symbol)}
              className="font-mono font-semibold text-ink-1 hover:text-accent transition">{r.symbol}</button>
            <span className="text-2xs text-ink-4 truncate max-w-[150px]">{r.name}</span>
          </StockHover>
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
    { key: 'spark', label: 'Trend', align: 'right', render: (r) => <Sparkline values={r.spark} width={70} height={20} /> },
    { key: 'from_high', label: 'vs 52w high', term: 'high52', align: 'right', mono: true, sortable: true,
      render: (r) => (r.from_high == null ? '—' : <span className={r.from_high >= -5 ? 'text-up' : 'text-ink-2'}>{r.from_high.toFixed(1)}%</span>) },
    { key: 'market_cap', label: 'Mkt cap', term: 'marketcap', align: 'right', mono: true, sortable: true,
      render: (r) => fmtBig(r.market_cap) },
    ...(cols === 'financials' ? [] : METRICS.slice(0, 6).map((m) => ({
      key: m.key, label: m.label, term: m.term, align: 'right', mono: true, sortable: true,
      render: (r) => fmtMetric(m, r[m.key]),
    }))),
    ...(cols === 'valuation' ? [] : FIN_COLS).map((m) => ({
      key: m.key, label: m.label, term: m.term, align: 'right', mono: true, sortable: true,
      render: (r) => (r[m.key] == null ? '—'
        : <span className={r[m.key] < 0 ? 'text-down' : ''} title={r.fin_basis === 'fy' ? 'Last fiscal year (fewer than four quarters filed)' : 'Last 12 months, from SEC filings'}>{fmtUsd(r[m.key])}</span>),
    })),
    { key: 'earn', label: 'Earnings', align: 'right', mono: true,
      render: (r) => {
        const e = earnings[selected]
        if (!e) return <span className="text-ink-5">…</span>
        const d = e[r.symbol]
        const days = soon(d)
        if (!d) return '—'
        return days != null && days <= 7
          ? <Pill variant="warn">{days === 0 ? 'today' : `in ${days}d`}</Pill>
          : <span className="text-ink-3">{d.slice(5)}</span>
      } },
    ...(isAdmin ? [{
      key: '_rm', label: '', align: 'right',
      render: (r) => (
        <IconButton icon={X} label={`Remove ${r.symbol}`} size="sm" disabled={busy}
          onClick={(e) => { e.stopPropagation(); removeSymbol(r.symbol) }} />
      ),
    }] : []),
  ]

  const sectors = taxonomy?.sectors || []
  const stamps = [detail?.data_ts, summary?.data_ts].filter(stamp => stamp > 0)
  const oldest = stamps.length ? Math.min(...stamps) : null
  const tabs = [...sectors.map((s) => [s.slug, <SectorHover key={s.slug} slug={s.slug}>{s.name}</SectorHover>]), ['all', 'All sectors']]
  const soonCount = detail
    ? detail.constituents.filter((r) => { const d = soon(earnings[selected]?.[r.symbol]); return d != null && d <= 7 }).length
    : 0

  return (
    <SubsectorInfoProvider taxonomy={taxonomy}>
    <PageShell padded fluid={false}>
      <PageHeader
        icon={Boxes}
        title="Subsectors"
        subtitle="Subsector watchlists per sector — compare performance, size, valuation, breadth and growth"
        actions={
          <>
            <Select value={ttl} onChange={(e) => changeTtl(Number(e.target.value))} className="!py-1.5 !text-xs max-w-[150px]"
              title="How long loaded prices and fundamentals are reused before being fetched again. Refresh always refetches.">
              {TTL_OPTIONS.map(([sec, label]) => <option key={sec} value={sec}>Cache: {label}</option>)}
            </Select>
            <IconButton icon={HelpCircle} label="How to read this page" onClick={() => (guide ? closeGuide() : setGuide(true))} />
            <IconButton icon={Link2} label="Copy link to this view" onClick={copyLink} />
            <Button icon={RefreshCw} onClick={refreshAll}>Refresh</Button>
          </>
        }
      />

      {(summary || detail) && <p className="mb-2 text-xs text-ink-4">
        Oldest cached data: {oldest ? ageText(oldest) : 'unknown'}
        {oldest && Date.now() / 1000 - oldest > ttl && <span className="text-warn"> · Older than selected cache window</span>}
      </p>}
      {guide && <HowToRead onClose={closeGuide} />}

      <StockLookup taxonomy={taxonomy} isAdmin={isAdmin} current={selected}
        onOpen={(sec, sub) => patchSp({ sector: sec, sub })}
        onAdded={afterPlacement} />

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
      <div className="flex items-center justify-between gap-2 flex-wrap mb-2">
        <h2 className="text-2xs font-semibold text-ink-2 uppercase tracking-[0.14em]">
          Subsector performance <span className="normal-case tracking-normal text-ink-4 font-normal">· equal-weight average</span>
        </h2>
        <div className="flex items-center gap-2">
          <Select value={win} onChange={(e) => patchSp({ win: e.target.value })} className="!py-1 !text-xs max-w-[130px]"
            title="Window used for the vs-SPY figures">
            {PERIODS.map(([k, l]) => <option key={k} value={k}>vs SPY · {l}</option>)}
          </Select>
          <Select value={tileSort} onChange={(e) => setTileSort(e.target.value)} className="!py-1 !text-xs max-w-[190px]">
            <option value="default">Group by industry</option>
            {PERIODS.map(([k, l]) => <option key={k} value={k}>Rank by {l}</option>)}
            <option value="rel">Rank by vs SPY</option>
            <option value="cap">Rank by total market cap</option>
          </Select>
        </div>
      </div>

      {!summary ? (
        <Card className="p-5 mb-5"><SkeletonRows count={4} cols={4} /></Card>
      ) : (
        <div className="space-y-4 mb-5">
          {tiles.map((g) => (
            <div key={g.group || 'all'}>
              {g.group && <div className="text-2xs text-ink-4 uppercase tracking-wider mb-1.5">{g.group}</div>}
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3">
                {g.items.map((s) => (
                  <SubsectorHover key={s.slug} slug={s.slug} legend as="div" className="h-full">
                    <Tile s={s} win={win} active={selected === s.slug} onClick={() => setSelected(s.slug)} />
                  </SubsectorHover>
                ))}
              </div>
            </div>
          ))}
        </div>
      )}

      {summary && summary.subsectors.length > 0 && (
        <div className="space-y-5 mb-5">
          <ValueGrowthChart rows={summary.subsectors} selected={selected} onSelect={setSelected} />
          <Comparison rows={summary.subsectors} selected={selected} onSelect={setSelected} win={win} />
          <div className="text-2xs text-ink-4">
            Prices: Alpaca daily bars{summary.as_of ? ` as of ${summary.as_of}` : ''} · benchmark SPY
            {summary.benchmark?.performance?.[win] != null && ` (${win.toUpperCase()} ${fmtSignedPct(summary.benchmark.performance[win])})`}
            {' '}· fundamentals: Yahoo Finance, Finnhub fallback · EV/EBITDA falls back to SEC filings (TTM operating income + D&A; approximate, blank for banks and filers without standard tags) · medians skip missing and negative multiples.
          </div>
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
                  {soonCount > 0 && <span className="text-warn"> · {soonCount} reporting within 7 days</span>}
                </div>
              </div>
              {detailLoading && <Loader2 size={14} className="animate-spin text-ink-4" />}
              <IconButton icon={Download} label="Export CSV" size="sm" onClick={exportDetail} />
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
                  <label className="flex items-center gap-1 text-2xs text-ink-3 cursor-pointer select-none"
                    title="Put each stock in the subsector it really belongs to (judged from its industry), even if you are viewing a different one">
                    <input type="checkbox" checked={autoPlace} onChange={(e) => changeAutoPlace(e.target.checked)} /> Auto-place
                  </label>
                  <Button size="sm" variant="primary" icon={Plus} type="submit" disabled={busy || !newSym.trim()}>Add</Button>
                </form>
              )}
            </div>
            <SubsectorAbout slug={selected} />
            <SubsectorAiSummary slug={selected} name={detail?.name} members={detail?.constituents} canRefresh={isAdmin} />
            <div className="px-3 pt-1 flex items-center justify-between gap-3">
              <TabStrip tabs={[['valuation', 'Valuation & growth'], ['financials', 'Revenue, profit & cash flow'], ['all', 'All columns']]}
                active={cols} onChange={setCols} />
              {cols === 'all' && <span className="hidden md:inline text-2xs text-ink-4">Wide: scroll the table sideways</span>}
            </div>
            <DataTable
              columns={detailCols}
              rows={sortedRows}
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
    </SubsectorInfoProvider>
  )
}
