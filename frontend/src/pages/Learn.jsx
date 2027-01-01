import { useEffect, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { ResponsiveContainer, LineChart, Line } from 'recharts'
import {
  GraduationCap, Lock, Check, CheckCircle2, ArrowRight, RotateCcw,
  Smartphone, Map, Compass, Sparkles, ExternalLink, Wand2, BookOpen, Layers, ArrowLeft, CircleAlert,
} from 'lucide-react'
import { PageShell, PageHeader, Card, SectionHeader, Button, Pill, Alert, Modal } from '../components/ui/primitives'
import { RUNGS, RUNG_STEPS } from '../lib/learnContent'
import { TOPICS, TOPIC_STEPS } from '../lib/learnTopics'
import FieldGuide from '../components/FieldGuide'
import { readProgress, unlockedIndex } from '../lib/learnProgress'
import LearnLab from '../components/LearnLab'

// ─────────────────────────────────────────────────────────────────────────
// Learn — a self-paced ladder from "I've never bought a stock" to flying solo.
//
// Principles: start from everyday life, a no-numbers/no-charts ground floor,
// radical honesty about losing & fear, meet-you-where-you-are placement, and
// bite-sized steps. Every rung runs through one player (RungPlayer) over a list
// of typed steps authored in lib/learnContent.js. Progress is local-only.
// ─────────────────────────────────────────────────────────────────────────

const PROGRESS_KEY = 'quant_learn_progress_v2'

function loadProgress() {
  try { return readProgress(localStorage.getItem(PROGRESS_KEY)) } catch { return null }
}
function saveProgress(p) {
  try {
    if (p) localStorage.setItem(PROGRESS_KEY, JSON.stringify(p))
    else localStorage.removeItem(PROGRESS_KEY)
    return true
  } catch { return false }
}

const COLOR_HEX = { accent: '#3b82f6', up: '#22c55e', down: '#ef4444', warn: '#f59e0b', info: '#06b6d4' }

// Flat index of every quiz/chart step across rungs + topics, keyed by concept,
// so a stumbled concept can be pulled up for a quick review.
const ALL_QUIZ_BY_CONCEPT = (() => {
  const m = {}
  const add = (steps) => (steps || []).forEach((s) => {
    if ((s.type === 'quiz' || s.type === 'chart') && s.concept) m[s.concept] = s
  })
  Object.values(RUNG_STEPS).forEach(add)
  Object.values(TOPIC_STEPS).forEach(add)
  return m
})()

export default function Learn() {
  const navigate = useNavigate()
  const [progress, setProgress] = useState(() => loadProgress())
  const [view, setView] = useState(progress?.started ? 'ladder' : 'placement')
  const [confirmReset, setConfirmReset] = useState(false)
  const [storageFailed, setStorageFailed] = useState(false)
  const [activeRung, setActiveRung] = useState(null)
  const [activeTopic, setActiveTopic] = useState(null)
  const [reviewStep, setReviewStep] = useState(null)
  const [sp, setSearch] = useSearchParams()
  const tabs = [['journey', 'Journey', GraduationCap], ['topics', 'Topics', Layers], ['practice', 'Practice', Compass], ['guide', 'Field guide', BookOpen]]
  const tab = tabs.find(([key]) => key === sp.get('tab'))?.[0] || 'journey'
  const initialTermId = sp.get('term') || null

  useEffect(() => { setStorageFailed(!saveProgress(progress)) }, [progress])

  // Keep progress in sync across open tabs/windows (no backend needed).
  useEffect(() => {
    function onStorage(event) {
      if (event.key !== PROGRESS_KEY && event.key !== null) return
      const saved = loadProgress()
      setProgress(saved)
      if (!saved) {
        setView('placement'); setActiveTopic(null); setActiveRung(null); setReviewStep(null)
      }
    }
    window.addEventListener('storage', onStorage)
    return () => window.removeEventListener('storage', onStorage)
  }, [])

  const completed = progress?.completed || []
  const steps = progress?.steps || {}     // { rungId: furthest step index reached }

  const unlockedThrough = unlockedIndex(progress)

  function begin(level) {
    setProgress(previous => ({ ...previous, placement: level, started: true }))
    if (level === 'zero') { setActiveRung('ground'); setView('player') }
    else setView('ladder')
  }

  function openRung(rung, idx) {
    if (idx > unlockedThrough) return
    setActiveRung(rung.id); setView('player')
  }

  function setStep(rungId, stepIdx) {
    setProgress(previous => ({ ...previous, steps: { ...previous?.steps, [rungId]: stepIdx } }))
  }

  function completeRung(rungId, skip = false) {
    setProgress((p) => ({
      ...p, started: true,
      completed: skip ? p?.completed || [] : Array.from(new Set([...(p?.completed || []), rungId])),
      skipped: skip ? Array.from(new Set([...(p?.skipped || []), rungId])) : (p?.skipped || []).filter(id => id !== rungId),
    }))
    setView('ladder')
  }

  // Adaptive remediation: remember concepts the learner got wrong (picked a
  // non-intuitive answer) and clear them once they nail it on review.
  const reviewable = (progress?.stumbles || []).filter(concept => Object.hasOwn(ALL_QUIZ_BY_CONCEPT, concept))
  function recordAnswer(concept, correct) {
    if (!concept) return
    setProgress((p) => {
      const base = p || {}
      const set = new Set(base.stumbles || [])
      if (correct) set.delete(concept); else set.add(concept)
      return { ...base, stumbles: Array.from(set) }
    })
  }
  function openReview(concept) {
    const s = ALL_QUIZ_BY_CONCEPT[concept]
    if (s) setReviewStep(s)
  }

  function openTopic(id) {
    setSearch({ tab: 'topics' })
    setActiveTopic(id)
  }

  function completeTopic(topicId) {
    setProgress((p) => ({
      ...p,
      topics: Array.from(new Set([...(p?.topics || []), topicId])),
    }))
    setActiveTopic(null)
  }

  function resetAll() {
    setProgress(null); setView('placement'); setActiveRung(null); setActiveTopic(null)
    setReviewStep(null); setConfirmReset(false); setSearch({})
  }

  const headerBadge = progress
    ? <Pill variant="accent">{completed.length} / {RUNGS.length} lessons</Pill>
    : null

  return (
    <PageShell>
      <PageHeader
        icon={GraduationCap}
        title="Learn"
        subtitle="Understand investments, compare risks and put a research claim to the test."
        badge={headerBadge}
        actions={progress && !reviewStep
          ? <Button variant="ghost" size="sm" icon={RotateCcw} onClick={() => setConfirmReset(true)}>Start over</Button>
          : null}
      />

      {confirmReset && <Modal title="Reset Learn progress?" size="sm" onClose={() => setConfirmReset(false)}
        footer={<><Button onClick={() => setConfirmReset(false)}>Cancel</Button><Button variant="down" onClick={resetAll}>Reset progress</Button></>}>
        This clears lesson and topic progress and the review list in this browser. It cannot be undone.
      </Modal>}
      {storageFailed && <Alert variant="warn">Browser storage unavailable. Progress will only last until you leave Learn.</Alert>}

      {reviewStep ? (
        <ReviewPlayer step={reviewStep} onAnswered={recordAnswer} onDone={() => setReviewStep(null)} />
      ) : (
        <>
          <nav aria-label="Learn sections" className="max-w-3xl mx-auto mb-5 flex border-b border-white/10">
            {tabs.map(([key, label, Icon]) => <button key={key} aria-current={tab === key ? 'page' : undefined}
              className={`flex-1 flex items-center justify-center gap-1.5 text-xs font-medium py-3 border-b-2 ${tab === key ? 'border-accent text-ink-1' : 'border-transparent text-ink-3 hover:text-ink-1'}`}
              onClick={() => { setSearch(key === 'journey' ? {} : { tab: key }); setActiveTopic(null) }}>
              <Icon className="hidden sm:block" size={15} />{label}
            </button>)}
          </nav>

          {tab === 'guide' && <FieldGuide initialTermId={initialTermId} />}
          {tab === 'practice' && <LearnLab onPractice={openTopic} />}

          {tab === 'topics' && !activeTopic && (
            <>
              <div className="max-w-3xl mx-auto"><ReviewPanel concepts={reviewable} onPick={openReview} /></div>
              <TopicList topics={TOPICS} done={progress?.topics || []} steps={steps} onOpen={setActiveTopic} />
            </>
          )}

          {tab === 'topics' && activeTopic && (
            <RungPlayer
              rung={{ title: TOPICS.find((t) => t.id === activeTopic)?.title }}
              steps={TOPIC_STEPS[activeTopic] || []}
              startAt={progress?.topics?.includes(activeTopic) ? 0 : steps[`topic:${activeTopic}`] || 0}
              onStep={index => setStep(`topic:${activeTopic}`, index)}
              onAnswered={recordAnswer}
              onComplete={() => completeTopic(activeTopic)}
              onBack={() => setActiveTopic(null)}
              onGoPlatform={(to) => navigate(to)}
            />
          )}

          {tab === 'journey' && view === 'placement' && <Placement onPick={begin} onStocks={() => openTopic('stocks')} />}

          {tab === 'journey' && view === 'ladder' && (
            <>
              <div className="max-w-3xl mx-auto"><ReviewPanel concepts={reviewable} onPick={openReview} /></div>
              <Ladder completed={completed} skipped={progress?.skipped || []} steps={steps} unlockedThrough={unlockedThrough} onOpen={openRung} storageFailed={storageFailed} />
            </>
          )}

          {tab === 'journey' && view === 'player' && activeRung && (
            <RungPlayer
              rung={RUNGS.find((r) => r.id === activeRung)}
              steps={RUNG_STEPS[activeRung] || []}
              startAt={completed.includes(activeRung) ? 0 : (steps[activeRung] || 0)}
              onStep={(i) => setStep(activeRung, i)}
              onAnswered={recordAnswer}
              onComplete={() => completeRung(activeRung)}
              onSkip={completed.includes(activeRung) ? undefined : () => completeRung(activeRung, true)}
              journey
              onBack={() => setView('ladder')}
              onGoPlatform={(to) => navigate(to)}
            />
          )}
        </>
      )}
    </PageShell>
  )
}

// ── Placement ────────────────────────────────────────────────────────────
function Placement({ onPick, onStocks }) {
  const options = [
    { level: 'zero', icon: Smartphone, title: "I'm brand new", variant: 'primary', cta: 'Start from zero',
      body: "I've never bought a stock and the words are foreign. Start me at the very beginning." },
    { level: 'some', icon: Map, title: 'I know a little', variant: 'ghost', cta: 'Show me the map',
      body: 'I get the basics. Show me the whole map and let me skip anything I already know.' },
    { level: 'stocks', icon: Layers, title: 'Stock ownership', variant: 'ghost', cta: 'Explore shares',
      body: 'Compare share classes, calculate dilution and recognize unrealized losses in five questions.' },
  ]
  return (
    <div className="max-w-3xl mx-auto">
        <div className="mb-5">
          <h2 className="font-display text-lg md:text-xl text-ink-1 font-semibold">Where are you starting from?</h2>
          <p className="text-sm text-ink-3 mt-1.5 leading-relaxed">
            Eight lessons lead from your first share to evaluating a backtest. Individual topics are open in any order.
          </p>
        </div>
      <div className="grid gap-3 md:grid-cols-3">
        {options.map((o) => (
          <Card key={o.level} hover className="overflow-hidden flex flex-col">
            <div className="p-5 flex-1">
              <span className="inline-flex items-center justify-center w-10 h-10 rounded-lg bg-accent/10 text-accent mb-3">
                <o.icon size={18} />
              </span>
              <div className="font-display font-semibold text-ink-1">{o.title}</div>
              <p className="text-xs text-ink-3 mt-1.5 leading-relaxed">{o.body}</p>
            </div>
            <div className="px-5 pb-5">
              <Button variant={o.variant} size="sm" icon={ArrowRight} className="w-full" onClick={o.level === 'stocks' ? onStocks : () => onPick(o.level)}>{o.cta}</Button>
            </div>
          </Card>
        ))}
      </div>
    </div>
  )
}

// ── Ladder ───────────────────────────────────────────────────────────────
function Ladder({ completed, skipped, steps, unlockedThrough, onOpen, storageFailed }) {
  return (
    <div className="max-w-3xl mx-auto space-y-2.5">
      <div className="flex items-center justify-between text-xs text-ink-3">
        <span>{completed.length} complete · {skipped.length} skipped</span>{!storageFailed && <span>Saved in this browser</span>}
      </div>
      {RUNGS.map((r, idx) => {
        const done = completed.includes(r.id)
        const locked = idx > unlockedThrough
        const total = (RUNG_STEPS[r.id] || []).length
        const at = Math.min(steps[r.id] || 0, total)
        const inProgress = !done && at > 0
        const subtitle = inProgress ? `Resume at step ${at + 1} of ${total}` : r.blurb
        return (
          <button key={r.id} onClick={() => onOpen(r, idx)} disabled={locked}
            className={`w-full text-left group ${locked ? 'cursor-not-allowed' : 'cursor-pointer'}`}>
            <Card hover={!locked} className={`overflow-hidden transition ${locked ? 'opacity-45' : ''}`}>
              <div className="flex items-center gap-3.5 p-4">
                <span className={`shrink-0 inline-flex items-center justify-center w-11 h-11 rounded-xl border
                  ${done ? 'bg-up/10 border-up/30 text-up'
                    : locked ? 'bg-white/[0.03] border-white/[0.06] text-ink-5'
                    : 'bg-accent/10 border-accent/25 text-accent'}`}>
                  {done ? <CheckCircle2 size={19} /> : locked ? <Lock size={16} /> : <r.icon size={18} />}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="text-2xs font-mono text-ink-4">LESSON {r.n}</span>
                    {done && <Pill variant="up">Done</Pill>}
                    {skipped.includes(r.id) && <Pill variant="warn">Skipped</Pill>}
                    {!done && !skipped.includes(r.id) && idx === unlockedThrough && <Pill variant="accent">Up next</Pill>}
                  </div>
                  <div className="font-display font-semibold text-ink-1 leading-tight mt-0.5">{r.title}</div>
                  <div className="text-xs text-ink-3 mt-1 leading-relaxed line-clamp-2">{subtitle}</div>
                </div>
                {!locked && <ArrowRight size={16} className="shrink-0 text-ink-4 group-hover:text-accent transition" />}
              </div>
              {inProgress && total > 0 && (
                <div className="h-1 bg-white/[0.04]">
                  <div className="h-full bg-brand-grad" style={{ width: `${(at / total) * 100}%` }} />
                </div>
              )}
            </Card>
          </button>
        )
      })}
    </div>
  )
}

// ── Adaptive review (resurfaces concepts you stumbled on) ────────────────
function ReviewPanel({ concepts, onPick }) {
  if (!concepts || concepts.length === 0) return null
  return (
    <Card className="overflow-hidden mb-3 border border-warn/20">
      <div className="p-4">
        <div className="flex items-center gap-2">
          <RotateCcw size={14} className="text-warn" />
          <span className="font-display font-semibold text-ink-1 text-sm">Worth another look</span>
        </div>
        <p className="text-xs text-ink-3 mt-1 leading-relaxed">A few ideas you found tricky. Tap one for a quick, painless revisit — nail it and it drops off this list.</p>
        <div className="flex flex-wrap gap-2 mt-3">
          {concepts.map((c) => (
            <button key={c} onClick={() => onPick(c)}
              className="rounded-full border border-warn/30 bg-warn/[0.06] hover:bg-warn/[0.12] px-3 py-1.5 text-xs text-ink-1 transition">
              {c}
            </button>
          ))}
        </div>
      </div>
    </Card>
  )
}

function ReviewPlayer({ step, onAnswered, onDone }) {
  return (
    <div className="max-w-2xl mx-auto">
      <div className="flex items-center justify-between mb-3">
        <button onClick={onDone} className="text-2xs text-ink-4 hover:text-ink-2 transition">← Back</button>
        <Pill variant="warn"><RotateCcw size={10} /> Quick review</Pill>
      </div>
      <StepView step={step} idx={0} total={1} isLast={true} onNext={onDone} onAnswered={onAnswered} onGoPlatform={() => {}} />
    </div>
  )
}

// ── Topic list (breadth deep-dives) ──────────────────────────────────────
function TopicList({ topics, done, steps, onOpen }) {
  return (
    <div className="max-w-3xl mx-auto space-y-2.5">
      <Alert variant="info" className="mb-1">
        Bite-sized 2-minute deep-dives on the things you’ll meet most. Take them in any order — they pair with the
        <span className="text-ink-1 font-medium"> Field guide</span> for when you just need a quick definition.
      </Alert>
      <div className="grid sm:grid-cols-2 gap-2.5">
        {topics.map((t) => {
          const isDone = done.includes(t.id)
          const total = (TOPIC_STEPS[t.id] || []).length
          return (
            <button key={t.id} onClick={() => onOpen(t.id)} className="text-left group">
              <Card hover className="overflow-hidden h-full">
                <div className="flex items-start gap-3 p-4">
                  <span className={`shrink-0 inline-flex items-center justify-center w-10 h-10 rounded-xl border
                    ${isDone ? 'bg-up/10 border-up/30 text-up' : 'bg-accent/10 border-accent/25 text-accent'}`}>
                    {isDone ? <CheckCircle2 size={18} /> : <t.icon size={17} />}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <div className="font-display font-semibold text-ink-1 leading-tight">{t.title}</div>
                      {isDone && <Pill variant="up">Done</Pill>}
                    </div>
                    <div className="text-xs text-ink-3 mt-1 leading-relaxed">{t.blurb}</div>
                    <div className="text-xs text-ink-4 mt-1.5">{!isDone && steps[`topic:${t.id}`] ? `Resume at question ${steps[`topic:${t.id}`] + 1} of ${total}` : `${total} questions`}</div>
                  </div>
                </div>
              </Card>
            </button>
          )
        })}
      </div>
    </div>
  )
}

// ── RungPlayer — runs one rung's steps ───────────────────────────────────
function RungPlayer({ rung, steps, startAt, onStep, onComplete, onSkip, onBack, onGoPlatform, onAnswered, journey }) {
  const [idx, setIdx] = useState(Math.min(startAt, Math.max(steps.length - 1, 0)))
  const step = steps[idx]
  const isLast = idx === steps.length - 1

  function go(index) { setIdx(index); onStep(index) }

  function next() {
    if (!isLast) go(idx + 1)
    else onComplete()
  }

  if (!step) return null

  return (
    <div className="max-w-2xl mx-auto">
      <div className="flex items-center justify-between mb-2 gap-2 flex-wrap">
        <Button size="sm" icon={ArrowLeft} onClick={onBack}>{journey ? 'Journey' : 'Topics'}</Button>
        {idx > 0 && <Button size="sm" onClick={() => go(idx - 1)}>Previous</Button>}
        {onSkip && <Button size="sm" onClick={onSkip}>Skip lesson</Button>}
      </div>
      <h2 className="text-base font-semibold text-ink-1 mb-2" aria-live="polite">{rung.title}</h2>
      <div aria-hidden="true" className="flex gap-1 mb-4">{steps.map((_, index) => <span key={index} className={`flex-1 h-1 rounded-full ${index === idx ? 'bg-accent' : index < idx ? 'bg-up' : 'bg-white/10'}`} />)}</div>

      <StepView
        key={idx} step={step} idx={idx} total={steps.length} isLast={isLast}
        rungTitle={rung.title} onNext={next} onGoPlatform={onGoPlatform} onAnswered={onAnswered}
      />
    </div>
  )
}

// ── Step dispatcher ──────────────────────────────────────────────────────
function StepView(props) {
  switch (props.step.type) {
    case 'quiz':
    case 'chart':     return <QuizStep {...props} />
    case 'decision':  return <DecisionStep {...props} />
    case 'character': return <CharacterStep {...props} />
    case 'breakit':   return <BreakItStep {...props} />
    case 'builder':   return <BuilderStep {...props} />
    case 'recap':     return <RecapStep {...props} />
    default:          return null
  }
}

function NextBtn({ isLast, onNext, label }) {
  return (
    <div className="flex justify-end mt-4">
      <Button variant="primary" icon={ArrowRight} onClick={onNext}>
        {label || (isLast ? 'Finish' : 'Next')}
      </Button>
    </div>
  )
}

function MiniChart({ series, height = 140 }) {
  // Merge parallel numeric arrays into recharts rows; axes hidden on purpose.
  const len = Math.max(...series.map((s) => s.data.length))
  const rows = Array.from({ length: len }).map((_, i) => {
    const row = { i }
    series.forEach((s, k) => { row[`s${k}`] = s.data[i] })
    return row
  })
  return (
    <div className="rounded-lg border border-white/[0.06] bg-white/[0.02] p-3">
      <ResponsiveContainer width="100%" height={height}>
        <LineChart data={rows} margin={{ top: 8, right: 8, bottom: 8, left: 8 }}>
          {series.map((s, k) => (
            <Line key={k} type="monotone" dataKey={`s${k}`} stroke={COLOR_HEX[s.color] || COLOR_HEX.accent}
              strokeWidth={2.5} dot={false} isAnimationActive={true} />
          ))}
        </LineChart>
      </ResponsiveContainer>
      <div className="text-xs text-ink-3 text-center mt-1">Fictional prices · earliest to latest</div>
    </div>
  )
}

// ── Quiz / Chart step ────────────────────────────────────────────────────
function QuizStep({ step, idx, total, isLast, onNext, onAnswered }) {
  const [picked, setPicked] = useState(null)
  const [choices] = useState(() => {
    const shuffled = [...step.choices]
    for (let end = shuffled.length - 1; end > 0; end--) {
      const swap = Math.floor(Math.random() * (end + 1))
      ;[shuffled[end], shuffled[swap]] = [shuffled[swap], shuffled[end]]
    }
    return shuffled
  })
  const answered = picked != null
  function choose(c) { setPicked(c); onAnswered?.(step.concept, !!c.gut) }
  return (
    <Card className="overflow-hidden">
      <SectionHeader icon={step.icon} title={`Step ${idx + 1} of ${total}`} />
      <div className="p-5 md:p-6">
        <p className="text-sm text-ink-2 leading-relaxed">{step.scene}</p>
        {step.chart && <div className="mt-4"><MiniChart series={step.chart.series} /></div>}
        <h3 className="font-display text-base md:text-lg text-ink-1 font-semibold mt-4 leading-snug">{step.q}</h3>

        <div className="space-y-2 mt-4">
          {choices.map((c, index) => {
            const isPicked = picked?.v === c.v
            return (
              <button key={c.v} disabled={answered} onClick={() => choose(c)}
                className={`w-full text-left rounded-lg border px-3.5 py-3 text-sm transition flex items-center gap-3
                  ${isPicked ? 'bg-accent/10 border-accent/40 text-ink-1'
                    : answered ? 'bg-white/[0.02] border-white/[0.06] text-ink-3 opacity-70'
                    : 'bg-white/[0.03] border-white/[0.08] text-ink-2 hover:border-accent/40 hover:bg-white/[0.05] cursor-pointer'}`}>
                <span className={`shrink-0 w-5 h-5 rounded-full border flex items-center justify-center text-2xs
                  ${isPicked ? 'border-accent text-accent' : 'border-white/20 text-ink-5'}`}>
                  {answered && c.gut ? <Check size={12} className="text-up" /> : isPicked ? <CircleAlert size={12} className="text-warn" /> : String.fromCharCode(65 + index)}
                </span>
                <span className="flex-1">{c.label}</span>
              </button>
            )
          })}
        </div>

        {answered && (
          <div className="mt-5" role="status">
            <div className={`rounded-lg border p-4 ${picked.gut ? 'border-up/25 bg-up/[0.06]' : 'border-warn/30 bg-warn/[0.06]'}`}>
              <div className="flex items-center gap-2 mb-1.5 flex-wrap">
                <Pill variant={picked.gut ? 'up' : 'warn'}>{picked.gut ? 'Correct' : 'Saved for review'}</Pill>
                <span className="text-xs text-ink-2">{step.concept}</span>
              </div>
              {!picked.gut && <p className="text-sm text-ink-1 font-medium mb-2">Best answer: {choices.find(choice => choice.gut).label}</p>}
              <p className="text-sm text-ink-2 leading-relaxed">{step.reveal}</p>
              {step.source && <a className="mt-3 inline-flex gap-1 items-center text-xs text-accent hover:underline" href={step.source.url} target="_blank" rel="noopener noreferrer">{step.source.label}<ExternalLink size={12} /></a>}
            </div>
            <NextBtn isLast={isLast} onNext={onNext} />
          </div>
        )}
      </div>
    </Card>
  )
}

// ── Decision step ────────────────────────────────────────────────────────
function DecisionStep({ step, idx, total, isLast, onNext }) {
  const [picked, setPicked] = useState(null)
  return (
    <Card className="overflow-hidden">
      <SectionHeader icon={step.icon} title={`Step ${idx + 1} of ${total} · Fictional scenario`} />
      <div className="p-5 md:p-6">
        <p className="text-sm text-ink-2 leading-relaxed">{step.scene}</p>
        <h3 className="font-display text-base md:text-lg text-ink-1 font-semibold mt-4 leading-snug">{step.q}</h3>

        <div className="space-y-2 mt-4">
          {step.options.map((o) => {
            const isPicked = picked?.v === o.v
            const dim = picked && !isPicked
            return (
              <button key={o.v} disabled={!!picked} onClick={() => setPicked(o)}
                className={`w-full text-left rounded-lg border px-3.5 py-3 text-sm transition
                  ${isPicked ? 'bg-accent/10 border-accent/40 text-ink-1'
                    : dim ? 'bg-white/[0.02] border-white/[0.06] text-ink-3 opacity-60'
                    : 'bg-white/[0.03] border-white/[0.08] text-ink-2 hover:border-accent/40 hover:bg-white/[0.05] cursor-pointer'}`}>
                {o.label}
              </button>
            )
          })}
        </div>

        {picked && (
          <div className="mt-5">
            <div className={`rounded-lg border p-4 ${picked.tone === 'up' ? 'border-up/25 bg-up/[0.06]' : picked.tone === 'down' ? 'border-down/25 bg-down/[0.06]' : 'border-warn/25 bg-warn/[0.06]'}`}>
              <div className="flex items-center gap-3 mb-3">
                <Outcome label="Your choice" pct={picked.you} />
                <span className="text-ink-5 text-xs">vs</span>
                <Outcome label="The alternative" pct={picked.baseline} muted />
              </div>
              <p className="text-sm text-ink-2 leading-relaxed">{picked.verdict}</p>
              <p className="text-xs text-ink-3 leading-relaxed mt-2 flex items-start gap-1.5">
                <Sparkles size={12} className="shrink-0 mt-0.5 text-accent" /> <span>{picked.lesson}</span>
              </p>
            </div>
            <NextBtn isLast={isLast} onNext={onNext} />
          </div>
        )}
      </div>
    </Card>
  )
}

function Outcome({ label, pct, muted }) {
  const up = pct >= 0
  return (
    <div className={`rounded-lg border px-3 py-2 ${muted ? 'border-white/[0.06] bg-white/[0.02]' : up ? 'border-up/25 bg-up/10' : 'border-down/25 bg-down/10'}`}>
      <div className="text-2xs uppercase tracking-wider text-ink-4">{label}</div>
      <div className={`font-mono tabular font-semibold text-lg leading-tight ${muted ? 'text-ink-3' : up ? 'text-up' : 'text-down'}`}>
        {up ? '+' : ''}{pct}%
      </div>
    </div>
  )
}

// ── Character step ───────────────────────────────────────────────────────
function CharacterStep({ step, idx, total, isLast, onNext }) {
  return (
    <Card className="overflow-hidden">
      <SectionHeader icon={step.icon} title={`Step ${idx + 1} of ${total} — meet a character`} />
      <div className="p-5 md:p-6">
        <div className="flex items-center gap-4">
          <span className={`shrink-0 inline-flex items-center justify-center w-14 h-14 rounded-2xl border
            ${step.color === 'up' ? 'bg-up/10 border-up/30 text-up' : step.color === 'info' ? 'bg-info/10 border-info/30 text-info' : 'bg-warn/10 border-warn/30 text-warn'}`}>
            <step.icon size={26} />
          </span>
          <div className="min-w-0">
            <div className="font-display text-xl text-ink-1 font-semibold">{step.name}</div>
            <div className="text-sm text-ink-3">{step.alias}</div>
          </div>
          <div className="ml-auto"><MiniSpark data={step.spark} color={step.color} /></div>
        </div>

        <div className="grid gap-2.5 mt-5">
          <Trait label="Superpower" tone="up" text={step.superpower} />
          <Trait label="Fatal flaw" tone="down" text={step.flaw} />
          <Trait label="Shines when" tone="accent" text={step.bestWhen} />
        </div>
        <NextBtn isLast={isLast} onNext={onNext} label="Next" />
      </div>
    </Card>
  )
}

function Trait({ label, tone, text }) {
  const c = tone === 'up' ? 'border-up/25 bg-up/[0.05]' : tone === 'down' ? 'border-down/25 bg-down/[0.05]' : 'border-accent/25 bg-accent/[0.05]'
  const t = tone === 'up' ? 'text-up' : tone === 'down' ? 'text-down' : 'text-accent'
  return (
    <div className={`rounded-lg border ${c} px-3.5 py-2.5`}>
      <div className={`text-2xs uppercase tracking-wider font-semibold ${t}`}>{label}</div>
      <p className="text-sm text-ink-2 leading-relaxed mt-0.5">{text}</p>
    </div>
  )
}

function MiniSpark({ data, color }) {
  const rows = data.map((v, i) => ({ i, v }))
  return (
    <ResponsiveContainer width={92} height={44}>
      <LineChart data={rows} margin={{ top: 4, right: 2, bottom: 4, left: 2 }}>
        <Line type="monotone" dataKey="v" stroke={COLOR_HEX[color] || COLOR_HEX.accent} strokeWidth={2} dot={false} />
      </LineChart>
    </ResponsiveContainer>
  )
}

// ── Break-it step (rung 5) ───────────────────────────────────────────────
function BreakItStep({ step, idx, total, isLast, onNext }) {
  const [revealed, setRevealed] = useState([])  // indices of variants shown
  const allShown = revealed.length === step.variants.length
  function reveal(i) { setRevealed((r) => (r.includes(i) ? r : [...r, i])) }
  return (
    <Card className="overflow-hidden">
      <SectionHeader icon={step.icon} title={`Step ${idx + 1} of ${total} — find its kryptonite`} />
      <div className="p-5 md:p-6">
        <p className="text-sm text-ink-2 leading-relaxed">{step.intro}</p>

        <div className="grid gap-2 mt-4">
          <ResultBar label={step.base.label} pct={step.base.pct} tone="up" big />
          <ResultBar label={step.bench.label} pct={step.bench.pct} tone="muted" />
        </div>

        <div className="mt-5">
          <div className="text-2xs uppercase tracking-wider text-ink-4 mb-2">Now run the exact same rule on a different basket:</div>
          <div className="grid gap-2">
            {step.variants.map((v, i) => (
              revealed.includes(i)
                ? <ResultBar key={i} label={v.label} pct={v.pct} tone="down" dead={v.dead} />
                : <button key={i} onClick={() => reveal(i)}
                    className="w-full text-left rounded-lg border border-white/[0.08] bg-white/[0.03] hover:border-accent/40 hover:bg-white/[0.05] px-3.5 py-3 text-sm text-ink-2 transition flex items-center justify-between">
                    <span>{v.label}</span>
                    <span className="text-2xs text-ink-4">tap to reveal →</span>
                  </button>
            ))}
          </div>
        </div>

        {allShown && (
          <div className="mt-5">
            <Alert variant="warn" title="The lesson">{step.lesson}</Alert>
            <NextBtn isLast={isLast} onNext={onNext} />
          </div>
        )}
      </div>
    </Card>
  )
}

function ResultBar({ label, pct, tone, dead, big }) {
  const up = pct >= 0
  const color = tone === 'up' ? 'text-up' : tone === 'down' ? 'text-down' : 'text-ink-3'
  const barColor = tone === 'up' ? 'bg-up/40' : tone === 'down' ? 'bg-down/40' : 'bg-white/15'
  const width = Math.min(100, Math.abs(pct) * 2)
  return (
    <div className={`rounded-lg border px-3.5 py-2.5 ${tone === 'up' ? 'border-up/20 bg-up/[0.04]' : tone === 'down' ? 'border-down/20 bg-down/[0.04]' : 'border-white/[0.06] bg-white/[0.02]'}`}>
      <div className="flex items-center justify-between">
        <span className="text-sm text-ink-2 flex items-center gap-1.5">{dead && <span>💀</span>}{label}</span>
        <span className={`font-mono tabular font-semibold ${big ? 'text-lg' : 'text-sm'} ${color}`}>{up ? '+' : ''}{pct}%</span>
      </div>
      <div className="h-1.5 rounded-full bg-white/[0.05] mt-1.5 overflow-hidden">
        <div className={`h-full rounded-full ${barColor}`} style={{ width: `${width}%` }} />
      </div>
    </div>
  )
}

// ── Builder step (rung 6) ────────────────────────────────────────────────
function BuilderStep({ step, idx, total, isLast, onNext }) {
  const [sel, setSel] = useState({})
  const ready = step.slots.every((s) => sel[s.key])
  const combo = ready ? step.combos[`${sel[step.slots[0].key]}|${sel[step.slots[1].key]}`] : null
  return (
    <Card className="overflow-hidden">
      <SectionHeader icon={step.icon} title={`Step ${idx + 1} of ${total} — build it in plain English`} />
      <div className="p-5 md:p-6">
        <p className="text-sm text-ink-2 leading-relaxed">{step.intro}</p>

        <div className="mt-4 space-y-4">
          {step.slots.map((slot) => (
            <div key={slot.key}>
              <div className="text-2xs uppercase tracking-wider text-ink-4 mb-2">{slot.label}</div>
              <div className="flex flex-wrap gap-2">
                {slot.options.map((o) => {
                  const on = sel[slot.key] === o.v
                  return (
                    <button key={o.v} onClick={() => setSel((s) => ({ ...s, [slot.key]: o.v }))}
                      className={`rounded-full border px-3.5 py-1.5 text-xs transition
                        ${on ? 'bg-accent/15 border-accent/50 text-ink-1' : 'bg-white/[0.03] border-white/[0.08] text-ink-2 hover:border-accent/40'}`}>
                      {o.text}
                    </button>
                  )
                })}
              </div>
            </div>
          ))}
        </div>

        {ready && (
          <div className="mt-5 rounded-lg bg-white/[0.03] border border-white/[0.06] p-3 text-sm text-ink-2 italic">
            “Buy <span className="text-ink-1 not-italic font-medium">{step.slots[0].options.find((o) => o.v === sel[step.slots[0].key])?.text}</span>, and <span className="text-ink-1 not-italic font-medium">{step.slots[1].options.find((o) => o.v === sel[step.slots[1].key])?.text}</span>.”
          </div>
        )}

        {combo && (
          <div className="mt-4">
            <div className="rounded-lg border p-4 border-accent/25 bg-accent/[0.06]">
              <div className="flex items-center gap-2 flex-wrap mb-2">
                <Pill variant="accent"><Wand2 size={10} /> {combo.name}</Pill>
              </div>
              <p className="text-sm text-ink-2 leading-relaxed">{combo.note}</p>
            </div>
            <p className="text-xs text-ink-3 leading-relaxed mt-3">{step.outro}</p>
            <NextBtn isLast={isLast} onNext={onNext} />
          </div>
        )}
      </div>
    </Card>
  )
}

// ── Recap / graduation step (rung 7) ─────────────────────────────────────
function RecapStep({ step, onNext, onGoPlatform }) {
  return (
    <Card className="overflow-hidden">
      <SectionHeader icon={step.icon} title="Research checklist" />
      <div className="p-6">
        <h2 className="font-display text-xl md:text-2xl text-ink-1 font-semibold">{step.title}</h2>
        <p className="text-sm text-ink-2 leading-relaxed mt-3">{step.closing}</p>

        <div className="text-2xs uppercase tracking-wider text-ink-4 mt-6 mb-2">What you now understand</div>
        <div className="space-y-2">
          {step.learned.map((t, i) => (
            <div key={i} className="flex items-start gap-2.5 text-sm text-ink-2">
              <CheckCircle2 size={16} className="shrink-0 mt-0.5 text-up" /> <span>{t}</span>
            </div>
          ))}
        </div>

        <div className="text-2xs uppercase tracking-wider text-ink-4 mt-6 mb-2">Research tools</div>
        <div className="grid grid-cols-2 gap-2">
          {step.links.map((l) => (
            <Button key={l.to} variant="ghost" size="sm" icon={ExternalLink} className="justify-start" onClick={() => onGoPlatform(l.to)}>
              {l.label}
            </Button>
          ))}
        </div>

        <NextBtn isLast={true} onNext={onNext} label="Finish checklist" />
      </div>
    </Card>
  )
}
