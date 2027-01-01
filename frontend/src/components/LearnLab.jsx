import { useState } from 'react'
import { ArrowRight, ExternalLink, RotateCcw } from 'lucide-react'
import { ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid } from 'recharts'
import { useMarket } from '../lib/MarketContext'
import { compound, exposure, recovery } from '../lib/learnMath'
import { SOURCES } from '../lib/learnTopics'
import { Button } from './ui/primitives'

const exercises = [
  { id: 'returns', label: 'Fees & inflation', title: 'What will 10,000 buy?', source: SOURCES.performance, Example: Growth },
  { id: 'loss', label: 'Recovery', title: 'Can a 20% gain undo a 20% loss?', source: SOURCES.performance, Example: Recovery },
  { id: 'overlap', label: 'Fund overlap', title: 'How much of one company do you own?', source: SOURCES.concentration, Example: Overlap },
]

function Slider({ label, value, change, min = 0, max = 100, step = 1, unit = '%' }) {
  return (
    <label className="block text-xs text-ink-2">
      <span className="flex items-center justify-between gap-2">{label}<span className="font-mono tabular text-ink-1">{value}{unit}</span></span>
      <input className="w-full h-7 cursor-pointer accent-accent" type="range" aria-label={label} aria-valuetext={`${value}${unit}`}
        min={min} max={max} step={step} value={value} onChange={event => change(Number(event.target.value))} />
    </label>
  )
}

const series = [
  ['gross', 'Before fees', '#94a3b8'], ['net', 'After fees', '#60a5fa'], ['real', 'Purchasing power', '#2dd4bf'],
]

function Growth() {
  const { market, meta } = useMarket()
  const [years, setYears] = useState(20)
  const [growth, setGrowth] = useState(6)
  const [fee, setFee] = useState(1)
  const [inflation, setInflation] = useState(3)
  const data = compound({ years, growth, fee, inflation })
  const final = data.at(-1)
  const money = value => meta.symbol + value.toLocaleString(market === 'in' ? 'en-IN' : 'en-US', { maximumFractionDigits: 2 })
  return (
    <>
      <p className="text-sm text-ink-2">Start with {money(10000)}. Compare the balance before fees with the selected annual fee at the same gross return. How does the gap change over time?</p>
      <div className="grid grid-cols-2 gap-x-5 gap-y-2 my-5">
        <Slider label="Years" value={years} change={setYears} min={1} max={40} unit="" />
        <Slider label="Gross return" value={growth} change={setGrowth} min={-10} max={15} step={0.5} />
        <Slider label="Annual fee" value={fee} change={setFee} max={3} step={0.1} />
        <Slider label="Inflation" value={inflation} change={setInflation} max={10} step={0.5} />
      </div>
      <dl className="flex flex-wrap justify-between gap-3" aria-live="polite">
        {series.map(([key, label, color]) => <div key={key}>
          <dt className="flex gap-1.5 items-center text-xs text-ink-3"><span className="h-2 w-2 rounded-sm" style={{ backgroundColor: color }} />{label}</dt>
          <dd className="mt-1 text-base font-mono tabular text-ink-1">{money(final[key])}</dd>
        </div>)}
      </dl>
      <div className="h-52 my-4 text-xs text-ink-3" role="img" aria-label={`Illustrative balances over ${years} years. Ending amounts listed above.`}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 12, right: 12, bottom: 0, left: 0 }}>
            <CartesianGrid vertical={false} stroke="currentColor" opacity={0.15} />
            <XAxis dataKey="year" stroke="currentColor" tickLine={false} minTickGap={18} tickFormatter={year => `Y${year}`} />
            <YAxis width={50} axisLine={false} tickLine={false} tickFormatter={value => value.toLocaleString('en', { notation: 'compact' })} />
            <Tooltip labelFormatter={year => `Year ${year}`} formatter={money} contentStyle={{ background: '#111827', color: '#fff', border: 'none', borderRadius: 6 }} />
            {series.map(([key, label, color]) => <Line key={key} name={label} dataKey={key} stroke={color} strokeWidth={2.5} strokeDasharray={key === 'gross' ? '5 4' : undefined} dot={false} isAnimationActive={false} />)}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <p className="text-sm text-ink-2">Fees leave <strong className="text-ink-1">{money(final.gross - final.net)} less</strong> at the end, including the change in future earnings. The final balance buys {money(final.real)} worth of goods at starting prices.</p>
      <p className="mt-2 text-xs text-ink-3">One deposit, constant annual total return, fee deducted from the year-end balance. Purchasing power divides the balance by cumulative price growth. No taxes, additional deposits or withdrawals.</p>
    </>
  )
}

function Bar({ label, value, color }) {
  return <div className="my-3 grid grid-cols-[7rem_1fr_4rem] items-center gap-2 text-xs text-ink-2">
    <span>{label}</span>
    <div className="h-3 rounded-sm overflow-hidden bg-white/[0.06]"><div className={`h-full ${color}`} style={{ width: `${value}%` }} /></div>
    <span className="font-mono tabular text-right">{Number(value.toFixed(2))}</span>
  </div>
}

function Recovery() {
  const [loss, setLoss] = useState(20)
  const required = recovery(loss)
  return <>
    <p className="text-sm text-ink-2 mb-4">Start with 100. The same percentage down and up applies to two different balances.</p>
    <Slider label="Loss" value={loss} change={setLoss} />
    <Bar label="Starting value" value={100} color="bg-ink-4" />
    <Bar label={`After ${loss}% loss`} value={100 - loss} color="bg-warn" />
    <Bar label={`After ${loss}% gain`} value={(100 - loss) * (1 + loss / 100)} color="bg-accent" />
    <p className="mt-5 text-sm text-ink-2" aria-live="polite">
      {required == null ? 'At zero, no percentage gain restores the original balance without new capital.' : loss === 0 ? 'With no loss, no gain is needed.' : <>
        Back to 100 takes <strong className="text-ink-1 font-mono">{Number(required.toFixed(2))}%</strong>. Divide the shortfall of {loss} by the {100 - loss} remaining, not by 100.
      </>}
    </p>
  </>
}

function Overlap() {
  const [direct, setDirect] = useState(20)
  const [weight, setWeight] = useState(10)
  const total = exposure(direct, weight)
  const indirect = Number((total - direct).toFixed(2))
  return <>
    <p className="text-sm text-ink-2 mb-5">A fictional portfolio holds one company directly and the rest in a fund. The fund owns some of the same company.</p>
    <Slider label="Direct company holding" value={direct} change={setDirect} />
    <Slider label="Company weight inside the fund" value={weight} change={setWeight} />
    <div className="flex h-8 my-5 rounded overflow-hidden bg-white/10" aria-hidden="true">
      <div className="bg-accent" style={{ width: `${direct}%` }} /><div className="bg-warn" style={{ width: `${indirect}%` }} />
    </div>
    <div className="flex gap-4 flex-wrap text-xs"><span className="text-accent">Direct {direct}%</span><span className="text-warn">Through fund {indirect}%</span><span className="text-ink-3">Other holdings {Number((100 - total).toFixed(2))}%</span></div>
    <p className="text-sm text-ink-2 mt-5" aria-live="polite">The fund contributes {weight}% of its {100 - direct}% allocation. The company makes up <strong className="text-ink-1">{Number(total.toFixed(2))}%</strong> of the portfolio. A 30% fall in that company would cost the portfolio {Number((total * 0.3).toFixed(2))}% if everything else stayed flat.</p>
  </>
}

export default function LearnLab({ onPractice }) {
  const [exercise, setExercise] = useState(exercises[0])
  const [attempt, setAttempt] = useState(0)
  const { Example, source } = exercise
  return <div className="max-w-3xl mx-auto">
    <div className="flex flex-wrap gap-1 mb-5" role="group" aria-label="Practice exercises">
      {exercises.map(item => <button key={item.id} aria-pressed={item === exercise} onClick={() => setExercise(item)}
        className={`px-2 py-2 text-xs rounded-md ${item === exercise ? 'bg-accent/15 text-accent' : 'text-ink-3 hover:bg-white/5'}`}>{item.label}</button>)}
    </div>
    <div className="flex items-center justify-between gap-3 mb-3">
      <h2 className="font-display text-lg font-semibold text-ink-1">{exercise.title}</h2>
      <Button size="sm" icon={RotateCcw} onClick={() => setAttempt(value => value + 1)}>Reset</Button>
    </div>
    <Example key={`${exercise.id}:${attempt}`} />
    <div className="flex flex-wrap gap-3 justify-between items-center mt-6 pt-4 border-t border-white/10">
      <a href={source.url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 text-xs text-accent hover:underline">{source.label}<ExternalLink size={12} /></a>
      <Button variant="primary" icon={ArrowRight} onClick={() => onPractice(exercise.id)}>Check your understanding</Button>
    </div>
    <p className="mt-4 text-xs text-ink-4">Hypothetical illustrations, not forecasts. No account data or orders.</p>
  </div>
}