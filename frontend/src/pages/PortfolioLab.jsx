import { useState } from 'react'
import { PieChart, Plus, Trash2, Play, Equal } from 'lucide-react'
import { api } from '../lib/api'
import { currencySymbolOf, marketOf } from '../lib/MarketContext'
import { PageShell, PageHeader, Button, IconButton, Input, FormField, Alert, Stat, StatGrid, SectionHeader } from '../components/ui/primitives'
import { BenchmarkResults } from './BacktestDetail'

const dateAgo = days => new Date(Date.now() - days * 86400000).toISOString().slice(0, 10)

export default function PortfolioLab() {
  const [rows, setRows] = useState([{ symbol: 'AAPL', weight: '50' }, { symbol: 'MSFT', weight: '50' }])
  const [start, setStart] = useState(dateAgo(366))
  const [end, setEnd] = useState(dateAgo(1))
  const [capital, setCapital] = useState('10000')
  const [cost, setCost] = useState('2')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const symbols = rows.map(row => row.symbol.trim().toUpperCase())
  const weights = rows.map(row => Number(row.weight))
  const total = Math.round(weights.reduce((sum, value) => sum + value, 0) * 100) / 100
  const currency = currencySymbolOf(symbols[0])
  const money = value => currency + value.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
  const reset = () => { setResult(null); setError('') }
  function changeRows(next) { reset(); setRows(next) }
  function equalize() {
    const share = Math.floor(10000 / rows.length)
    changeRows(rows.map((row, index) => ({ ...row, weight: ((share + (index < 10000 % rows.length ? 1 : 0)) / 100).toFixed(2) })))
  }
  async function simulate(event) {
    event.preventDefault()
    if (busy) return
    reset()
    if (symbols.some(symbol => !symbol) || new Set(symbols).size !== symbols.length) return setError('Enter a distinct ticker for each holding.')
    if (new Set(symbols.map(marketOf)).size !== 1) return setError('Use one market per simulation. US and Indian prices have different currencies.')
    if (total > 100) return setError('Allocation exceeds 100%.')
    if (start >= end) return setError('The end date must follow the start date.')
    setBusy(true)
    try {
      const data = await api.simulatePortfolio({ symbols, weights, start_date: start, end_date: end, initial_capital: capital, cost_bps: cost })
      if (!data?.points?.length) throw new Error('No common prices available.')
      setResult(data)
    } catch (failure) { setError(failure.message) }
    finally { setBusy(false) }
  }
  return <PageShell>
    <PageHeader title="Portfolio Simulator" icon={PieChart} subtitle="Historical buy and hold · Fractional shares · No orders" />
    <div className="grid gap-6 xl:grid-cols-[minmax(320px,380px)_minmax(0,1fr)]">
      <form onSubmit={simulate} onChange={reset} className="min-w-0">
        <fieldset disabled={busy} className="min-w-0 space-y-3">
          <div className="flex items-center justify-between"><h2 className="text-sm font-semibold">Allocation</h2>
            <Button type="button" variant="ghost" icon={Equal} onClick={equalize}>Equal weights</Button></div>
          <div className="grid grid-cols-[1fr_96px_32px] gap-2 text-xs text-ink-3"><span>Ticker</span><span>Weight %</span></div>
          {rows.map((row, index) => <div key={index} className="grid grid-cols-[minmax(0,1fr)_96px_32px] items-center gap-2">
            <Input mono required aria-label={`Ticker ${index + 1}`} value={row.symbol} onChange={event => changeRows(rows.map((item, position) => position === index ? { ...item, symbol: event.target.value.toUpperCase() } : item))} />
            <Input mono required aria-label={`Weight ${index + 1}`} type="number" min="0.01" max="100" step="0.01" value={row.weight} onChange={event => changeRows(rows.map((item, position) => position === index ? { ...item, weight: event.target.value } : item))} />
            <IconButton type="button" icon={Trash2} label={`Remove holding ${index + 1}`} disabled={rows.length === 1} onClick={() => changeRows(rows.filter((_, position) => position !== index))} />
          </div>)}
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <Button type="button" variant="ghost" icon={Plus} disabled={rows.length >= 10} onClick={() => changeRows([...rows, { symbol: '', weight: '' }])}>Add holding</Button>
            <span className={`font-mono text-xs ${total > 100 ? 'text-down' : 'text-ink-3'}`}>{total.toFixed(2)}% invested · {total > 100 ? 'Over budget' : `${(100 - total).toFixed(2)}% cash`}</span>
          </div>
          <div className="flex h-2 overflow-hidden bg-surf-3 rounded" aria-hidden="true">{weights.map((weight, index) => <div key={index} style={{ width: `${weight}%`, background: `hsl(${165 + index * 49} 55% 51%)` }} />)}</div>
          <div className="grid sm:grid-cols-2 gap-3">
            <FormField label="Start date"><Input required type="date" value={start} onChange={event => setStart(event.target.value)} /></FormField>
            <FormField label="End date"><Input required type="date" value={end} max={dateAgo(0)} onChange={event => setEnd(event.target.value)} /></FormField>
            <FormField label={`Capital (${currency})`}><Input required type="number" min="0.01" step="0.01" value={capital} onChange={event => setCapital(event.target.value)} /></FormField>
            <FormField label="Cost per side (bps)"><Input required type="number" min="0" max="500" step="0.01" value={cost} onChange={event => setCost(event.target.value)} /></FormField>
          </div>
          {error && <Alert variant="error">{error}</Alert>}
          <Button variant="primary" className="w-full" type="submit" icon={Play} disabled={busy}>{busy ? 'Loading prices...' : error ? 'Retry simulation' : 'Run simulation'}</Button>
          <p className="text-xs text-ink-3">Yahoo Finance daily closing prices. No dividends, taxes, interest or rebalancing. US tickers in USD; .NS and .BO tickers in INR.</p>
        </fieldset>
      </form>
      <div className="space-y-4 min-w-0" aria-live="polite">
        {!result ? <><SectionHeader title="Starting allocation" />
          {rows.map((row, index) => <div key={index} className="flex items-center justify-between gap-2 border-b border-line pb-3 text-sm font-mono">
            <span className="break-all"><span className="inline-block w-2 h-2 mr-2" style={{ background: `hsl(${165 + index * 49} 55% 51%)` }} />{symbols[index] || 'N/A'}</span><span>{money(Number(capital) * weights[index] / 100)}</span>
          </div>)}<div className="flex justify-between text-sm font-mono"><span>Cash</span><span>{money(Number(capital) * (100 - total) / 100)}</span></div></> : <>
          <StatGrid cols={2}>
            <Stat label="Final equity" value={money(result.final_equity)} />
            <Stat label="Max drawdown" value={`${(-result.max_drawdown_pct).toFixed(2)}%`} />
            <Stat label="Trading costs" value={money(result.total_costs)} />
            <Stat label="Cash held" value={money(result.cash)} />
          </StatGrid>
          {result.drawdown_window && <p className="text-xs text-ink-3">Maximum drawdown: peak at {result.drawdown_window.peak || 'starting capital'}, trough on {result.drawdown_window.trough}.</p>}
          <BenchmarkResults portfolio result={result} label={result.benchmark === '^NSEI' ? 'Nifty 50' : 'SPY (S&P 500 ETF)'} />
          <SectionHeader title="Return contributions" />
          <div className="overflow-x-auto"><table className="w-full t-dense text-xs tabular whitespace-nowrap"><thead><tr><th>Ticker</th><th>Initial weight</th><th>Net proceeds</th><th>Contribution</th></tr></thead>
            <tbody>{result.holdings.map(row => <tr key={row.symbol}><th>{row.symbol}</th><td>{row.weight}%</td><td>{money(row.proceeds)}</td><td className={row.contribution_pp < 0 ? 'text-down' : row.contribution_pp > 0 ? 'text-up' : ''}>{row.contribution_pp.toFixed(2)} pp</td></tr>)}</tbody>
          </table></div>
        </>}
      </div>
    </div>
  </PageShell>
}