// Beginner-friendly explanations of sectors and subsectors: a hover card (tiles, comparison table,
// sector tabs) and an "About" strip above the selected subsector's table. The text comes from the API
// (taxonomy -> `about` per sector, `info` per subsector; written in app/services/subsector_blurbs.py).
import { createContext, useContext, useMemo, useState } from 'react'
import { Compass, Zap, BookOpen, ChevronDown, ChevronUp } from 'lucide-react'
import HoverCard from './HoverCard'
import { Pill } from './ui/primitives'

const Ctx = createContext({ subs: {}, sectors: {}, names: {} })

export function SubsectorInfoProvider({ taxonomy, children }) {
  const value = useMemo(() => {
    const subs = {}, sectors = {}
    for (const sec of taxonomy?.sectors || []) {
      sectors[sec.slug] = { name: sec.name, about: sec.about }
      for (const sub of sec.subsectors) subs[sub.slug] = { ...sub, sectorName: sec.name }
    }
    return { subs, sectors, names: taxonomy?.names || {} }
  }, [taxonomy])
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

export const useSubsectorInfo = () => useContext(Ctx)

const STYLE_VARIANT = {
  growth: 'accent', cyclical: 'warn', defensive: 'info', income: 'up', speculative: 'down', mixed: 'neutral',
}

function Block({ icon: Icon, title, children, tint }) {
  return (
    <div className={tint ? 'rounded-md bg-accent/[0.07] border border-accent/20 px-2.5 py-2' : ''}>
      <div className={`flex items-center gap-1.5 text-2xs uppercase tracking-wider font-medium mb-0.5 ${tint ? 'text-accent' : 'text-ink-4'}`}>
        {Icon && <Icon size={11} />} {title}
      </div>
      <div className="text-xs text-ink-2 leading-relaxed">{children}</div>
    </div>
  )
}

function Examples({ sub, names, n = 6 }) {
  const list = (sub.symbols || []).slice(0, n)
  if (!list.length) return null
  return (
    <div className="text-2xs text-ink-3 leading-relaxed">
      <span className="text-ink-4 uppercase tracking-wider font-medium">Examples </span>
      {list.map((s, i) => (
        <span key={s}>{i > 0 && ' · '}<span className="font-mono text-ink-2">{s}</span>{names[s] ? ` ${names[s]}` : ''}</span>
      ))}
    </div>
  )
}

const TILE_LEGEND =
  'Big % = today’s average move of the names in this group. 1W / 1M / 3M / YTD = longer moves. ' +
  '“vs SPY” = points ahead (+) or behind (−) the S&P 500 over the window you chose. ' +
  '“> 200d” = share of names trading above their 200-day average (a quick trend check). Click the tile to open its watchlist.'

function CardBody({ slug, legend }) {
  const { subs, names } = useSubsectorInfo()
  const sub = subs[slug]
  const info = sub?.info
  if (!sub || !info) return null
  return (
    <div className="space-y-2.5">
      <div>
        <div className="flex items-start justify-between gap-2">
          <div className="font-display font-semibold text-ink-1 text-sm leading-snug">{sub.name}</div>
          <Pill variant={STYLE_VARIANT[info.style] || 'neutral'}>{info.style_label}</Pill>
        </div>
        <div className="text-2xs text-ink-4 mt-0.5">{sub.sectorName}{sub.group ? ` · ${sub.group}` : ''}</div>
        <div className="text-2xs text-ink-3 mt-1 italic">{info.style_note}</div>
      </div>
      <Block icon={BookOpen} title="What it is">{info.what}</Block>
      <Block icon={Zap} title="What moves it">{info.drivers}</Block>
      <Block icon={Compass} title="How to read the numbers" tint>{info.tip}</Block>
      <Examples sub={sub} names={names} />
      {legend && <div className="text-2xs text-ink-4 leading-relaxed border-t border-white/[0.06] pt-2">{TILE_LEGEND}</div>}
    </div>
  )
}

/** Hover a subsector name or tile to read what it is. Renders children untouched when there is no text. */
export function SubsectorHover({ slug, children, legend = false, className = '', as, side }) {
  const { subs } = useSubsectorInfo()
  const has = !!subs[slug]?.info
  return (
    <HoverCard as={as} side={side} className={className} width={380} delay={500} disabled={!has}
      content={<CardBody slug={slug} legend={legend} />}>
      {children}
    </HoverCard>
  )
}

/** Hover a sector tab to read what the sector is. */
export function SectorHover({ slug, children }) {
  const { sectors } = useSubsectorInfo()
  const sec = sectors[slug]
  return (
    <HoverCard width={320} delay={500} disabled={!sec?.about} className="inline-flex"
      content={sec && (
        <div className="space-y-1.5">
          <div className="font-display font-semibold text-ink-1 text-sm">{sec.name}</div>
          <div className="text-xs text-ink-2 leading-relaxed">{sec.about}</div>
        </div>
      )}>
      {children}
    </HoverCard>
  )
}

const ABOUT_KEY = 'lodestar_sub_about_hidden'

/** Always-visible (collapsible) explanation above the selected subsector's table. */
export function SubsectorAbout({ slug }) {
  const { subs, names } = useSubsectorInfo()
  const [hidden, setHidden] = useState(() => { try { return localStorage.getItem(ABOUT_KEY) === '1' } catch { return false } })
  const sub = subs[slug], info = sub?.info
  if (!info) return null
  const toggle = () => {
    const v = !hidden
    setHidden(v)
    try { localStorage.setItem(ABOUT_KEY, v ? '1' : '0') } catch { /* private mode */ }
  }
  return (
    <div className="px-4 py-3 border-b border-white/[0.06] bg-white/[0.015]">
      <button onClick={toggle} className="flex items-center gap-2 text-2xs uppercase tracking-wider text-ink-3 hover:text-ink-1 transition w-full text-left">
        <BookOpen size={11} className="text-accent" /> New to this? About {sub.name}
        <Pill variant={STYLE_VARIANT[info.style] || 'neutral'}>{info.style_label}</Pill>
        <span className="ml-auto">{hidden ? <ChevronDown size={12} /> : <ChevronUp size={12} />}</span>
      </button>
      {!hidden && (
        <div className="grid md:grid-cols-3 gap-3 mt-2.5">
          <Block icon={BookOpen} title="What it is">{info.what}</Block>
          <Block icon={Zap} title="What moves it">{info.drivers}</Block>
          <Block icon={Compass} title="How to read the numbers" tint>{info.tip}</Block>
          <div className="md:col-span-3 flex flex-wrap items-center gap-x-4 gap-y-1">
            <Examples sub={sub} names={names} n={8} />
            <span className="text-2xs text-ink-4 italic">{info.style_note}</span>
          </div>
        </div>
      )}
    </div>
  )
}
