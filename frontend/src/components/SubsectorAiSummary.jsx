// AI company snapshot for the selected subsector: what each company does, what makes it different,
// strengths / risks and how it compares to its peers. Written on demand by the backend (Gemini grounded
// with Google Search, app/services/ai_summary.py) and stored, so reopening a subsector is instant.
import { useCallback, useEffect, useRef, useState } from 'react'
import { Sparkles, Loader2, RefreshCw, ChevronDown, ChevronUp, ExternalLink, Search } from 'lucide-react'
import { api } from '../lib/api'
import { Card, Button, Pill, Alert } from './ui/primitives'
import { StockHover } from './StockCard'

const SHOWN = 6          // company cards visible before "Show all"
const POLL_MS = 4000

function List({ items, tone }) {
  if (!items?.length) return null
  return (
    <ul className="space-y-0.5">
      {items.map((t, i) => (
        <li key={i} className="flex gap-1.5 text-xs text-ink-2 leading-relaxed">
          <span className={`mt-[7px] w-1 h-1 rounded-full shrink-0 ${tone === 'up' ? 'bg-up' : tone === 'down' ? 'bg-down' : 'bg-ink-5'}`} />
          <span>{t}</span>
        </li>
      ))}
    </ul>
  )
}

function CompanyCard({ c }) {
  return (
    <div className="rounded-lg border border-white/[0.07] bg-white/[0.02] p-3.5 flex flex-col gap-2.5">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <StockHover symbol={c.symbol}>
            <span className="font-mono font-bold text-ink-1">{c.symbol}</span>
          </StockHover>
          <div className="text-2xs text-ink-4 truncate">{c.name}</div>
        </div>
        {c.suits && <Pill variant="accent" className="shrink-0 max-w-[45%] truncate" >{c.suits}</Pill>}
      </div>
      {c.unique_proposition && <p className="text-xs text-ink-1 leading-relaxed">{c.unique_proposition}</p>}
      {c.strengths?.length > 0 && (
        <div><div className="text-2xs uppercase tracking-wider text-up mb-0.5">Strengths</div><List items={c.strengths} tone="up" /></div>
      )}
      {c.risks?.length > 0 && (
        <div><div className="text-2xs uppercase tracking-wider text-down mb-0.5">Risks</div><List items={c.risks} tone="down" /></div>
      )}
      {c.vs_peers && (
        <div><div className="text-2xs uppercase tracking-wider text-ink-4 mb-0.5">Vs peers</div>
          <p className="text-xs text-ink-2 leading-relaxed">{c.vs_peers}</p></div>
      )}
      {(c.bull_case || c.bear_case) && (
        <div className="grid grid-cols-1 gap-1.5 mt-auto pt-1 border-t border-white/[0.05]">
          {c.bull_case && <p className="text-xs text-ink-2 leading-relaxed"><span className="text-up font-medium">Bull: </span>{c.bull_case}</p>}
          {c.bear_case && <p className="text-xs text-ink-2 leading-relaxed"><span className="text-down font-medium">Bear: </span>{c.bear_case}</p>}
        </div>
      )}
    </div>
  )
}

function ago(iso) {
  if (!iso) return ''
  const mins = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000))
  if (mins < 2) return 'just now'
  if (mins < 120) return `${mins} min ago`
  if (mins < 2880) return `${Math.round(mins / 60)} hours ago`
  return `${Math.round(mins / 1440)} days ago`
}

export default function SubsectorAiSummary({ slug, name, members, canRefresh = false }) {
  const [st, setSt] = useState(null)       // {enabled, status, summary, error}
  const [err, setErr] = useState('')
  const [open, setOpen] = useState(true)
  const [all, setAll] = useState(false)
  const [busy, setBusy] = useState(false)
  const timer = useRef(null)
  const live = useRef(slug)

  const load = useCallback(async (s) => {
    try {
      const d = await api.getSubsectorAiSummary(s)
      if (live.current !== s) return
      setSt(d); setErr('')
      if (d.status === 'generating') timer.current = setTimeout(() => load(s), POLL_MS)
    } catch (e) {
      if (live.current === s) setErr(e.message || 'Could not load the snapshot')
    }
  }, [])

  useEffect(() => {
    live.current = slug
    setSt(null); setErr(''); setAll(false)
    if (timer.current) clearTimeout(timer.current)
    load(slug)
    return () => { live.current = null; if (timer.current) clearTimeout(timer.current) }
  }, [slug, load])

  async function generate(force = false) {
    if (force && !window.confirm('Replace the saved snapshot with a new one? Snapshots rarely go out of date, and a rewrite uses AI quota.')) return
    setBusy(true); setErr('')
    if (timer.current) clearTimeout(timer.current)
    try {
      const d = await api.generateSubsectorAiSummary(slug, force)
      setSt(d)
      if (d.status === 'generating') timer.current = setTimeout(() => load(slug), POLL_MS)
    } catch (e) {
      setErr(e.message || 'Could not start the snapshot')
    } finally { setBusy(false) }
  }

  const sum = st?.summary
  const generating = st?.status === 'generating'
  const companies = sum?.companies || []
  const covered = new Set(companies.map(company => company.symbol))
  const missing = members?.filter(member => !covered.has(member.symbol)).length ?? Math.max(0, (sum?.total || 0) - companies.length)
  const visible = all ? companies : companies.slice(0, SHOWN)

  return (
    <Card className="mb-3 overflow-hidden">
      <div className="flex items-center justify-between gap-3 px-4 py-2.5 border-b border-white/[0.06]">
        <button className="flex items-center gap-2 min-w-0 text-left" onClick={() => setOpen((o) => !o)}>
          <Sparkles size={15} className="text-accent shrink-0" />
          <span className="font-display font-semibold text-ink-1 text-sm truncate">AI company snapshot{name ? ` · ${name}` : ''}</span>
          {sum && <Pill variant={sum.grounded === true && !missing ? 'neutral' : 'warn'}>{sum.grounded === true ? 'Search enabled' : sum.grounded === false ? 'No live search' : 'Search unknown'}{missing ? ` · ${missing} missing` : ''}</Pill>}
          {open ? <ChevronUp size={14} className="text-ink-4" /> : <ChevronDown size={14} className="text-ink-4" />}
        </button>
        {sum && !generating && canRefresh && (
          <Button size="xs" variant="ghost" icon={RefreshCw} onClick={() => generate(true)} disabled={busy || !st?.enabled}
            title="Replace the saved snapshot (admin)">Rewrite</Button>
        )}
      </div>

      {open && (
        <div className="p-4">
          {err && <Alert variant="error" className="mb-3" onDismiss={() => setErr('')}>{err}</Alert>}

          {!st && !err && <div className="flex items-center gap-2 text-xs text-ink-4"><Loader2 size={14} className="animate-spin" /> Loading…</div>}

          {st && !sum && !generating && (
            <div className="flex flex-col sm:flex-row sm:items-center gap-3">
              <p className="text-xs text-ink-3 leading-relaxed flex-1">
                Get a plain-English briefing on the companies in this subsector: what each one does, what makes it
                different, its strengths and risks, and how it compares with its peers. Written by AI from our market
                data plus a live Google Search. It takes about a minute, and is saved for next time.
              </p>
              {st.enabled
                ? <Button variant="primary" icon={Sparkles} onClick={() => generate(false)} disabled={busy}>Generate snapshot</Button>
                : <Pill variant="warn">Not set up on this server (GEMINI_API_KEY)</Pill>}
            </div>
          )}

          {st?.status === 'error' && !sum && st.error && (
            <Alert variant="error" className="mt-3">Couldn’t write the snapshot: {st.error}</Alert>
          )}

          {generating && (
            <div className="flex items-center gap-3 text-sm text-ink-2">
              <Loader2 size={18} className="animate-spin text-accent" />
              <div>
                Researching {name || 'this subsector'}…
                <div className="text-xs text-ink-4">Searching Google and comparing the companies. This usually takes 30–90 seconds.</div>
              </div>
            </div>
          )}

          {sum && (
            <div className={generating ? 'opacity-50 mt-3' : ''}>
              {st?.error && st.status !== 'generating' && <Alert variant="error" className="mb-3">Refresh failed: {st.error}</Alert>}
              {sum.stale && <Alert variant="warn" className="mb-3">This snapshot is over a year old — an admin can rewrite it for current information.</Alert>}
              {sum.overview && <p className="text-sm text-ink-1 leading-relaxed mb-3">{sum.overview}</p>}

              {(sum.compare_tips?.length > 0 || sum.watch?.length > 0) && (
                <div className="grid md:grid-cols-2 gap-3 mb-4">
                  {sum.compare_tips?.length > 0 && (
                    <div className="rounded-lg bg-accent/[0.06] border border-accent/20 p-3">
                      <div className="text-2xs uppercase tracking-wider text-accent mb-1">How to compare these companies</div>
                      <List items={sum.compare_tips} />
                    </div>
                  )}
                  {sum.watch?.length > 0 && (
                    <div className="rounded-lg bg-white/[0.03] border border-white/[0.07] p-3">
                      <div className="text-2xs uppercase tracking-wider text-ink-4 mb-1">What to watch</div>
                      <List items={sum.watch} />
                    </div>
                  )}
                </div>
              )}

              <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
                {visible.map((c) => <CompanyCard key={c.symbol} c={c} />)}
              </div>
              {companies.length > SHOWN && (
                <div className="text-center mt-3">
                  <Button size="sm" variant="ghost" onClick={() => setAll((a) => !a)}>
                    {all ? 'Show fewer' : `Show all ${companies.length} companies`}
                  </Button>
                </div>
              )}

              {sum.searches?.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5 mt-4">
                  <span className="text-2xs text-ink-4 flex items-center gap-1"><Search size={11} /> Google searches used:</span>
                  {sum.searches.map((s, i) => (
                    <a key={i} href={s.url} target="_blank" rel="noreferrer"
                      className="text-2xs px-2 py-0.5 rounded-full ring-1 ring-white/10 text-ink-3 hover:text-ink-1 hover:ring-white/25">{s.q}</a>
                  ))}
                </div>
              )}
              {sum.sources?.length > 0 && (
                <details className="mt-2 text-2xs text-ink-4">
                  <summary className="cursor-pointer hover:text-ink-2">{sum.sources.length} web sources</summary>
                  <ul className="mt-1.5 space-y-0.5">
                    {sum.sources.map((s) => (
                      <li key={s.url}><a href={s.url} target="_blank" rel="noreferrer"
                        className="inline-flex items-center gap-1 hover:text-ink-1"><ExternalLink size={10} /> {s.title || s.url}</a></li>
                    ))}
                  </ul>
                </details>
              )}

              <p className="text-2xs text-ink-5 mt-3 leading-relaxed">
                AI-generated from our market data · {sum.grounded === true ? 'Google Search enabled' : sum.grounded === false ? 'No live search' : 'Search status unknown'}{sum.model ? ` (${sum.model})` : ''}
                {sum.generated_at ? `, ${ago(sum.generated_at)}` : ''}
                {missing ? ` · partial coverage: ${missing} names missing` : ''}.
                It can be wrong or out of date — check the sources. Educational, not investment advice.
              </p>
            </div>
          )}
        </div>
      )}
    </Card>
  )
}
