function numberOrNull(value) {
  if (typeof value !== 'number' && (typeof value !== 'string' || !value.trim())) return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : null
}

function timestamp(value) {
  if (typeof value !== 'string') return NaN
  return Date.parse(/^\d{4}-\d\d-\d\dT\d\d:\d\d(:\d\d(\.\d+)?)?$/.test(value) ? `${value}Z` : value)
}

export function summarizeRun(run) {
  const capital = numberOrNull(run.initial_capital)
  const costs = numberOrNull(run.total_costs)
  const trades = numberOrNull(run.total_trades)
  const terms = ['slippage_bps', 'commission_per_trade', 'commission_pct'].map(key => numberOrNull(run.params?.[key]))
  const drawdown = numberOrNull(run.max_drawdown_pct)
  return {
    capital, costs, trades,
    final: numberOrNull(run.final_equity),
    costPct: costs !== null && capital > 0 ? costs * 100 / capital : null,
    assumptions: costs !== null && !terms.includes(null) ? terms : null,
    returnPct: numberOrNull(run.total_return_pct),
    sharpe: numberOrNull(run.sharpe_ratio),
    drawdown: drawdown === null ? null : -Math.abs(drawdown),
    winRate: trades > 0 ? numberOrNull(run.win_rate_pct) : null,
  }
}

export function summarizeHistory(runs) {
  const completed = runs.filter(run => run.status === 'completed')
  const returns = []
  const sharpes = []
  const scatter = []
  for (const run of completed) {
    const { returnPct, sharpe } = summarizeRun(run)
    if (returnPct !== null) returns.push(returnPct)
    if (sharpe !== null) sharpes.push(sharpe)
    if (returnPct !== null && sharpe !== null) {
      scatter.push({ id: run.id, name: run.name, x: sharpe, y: returnPct })
    }
  }
  return {
    count: completed.length,
    returnCount: returns.length,
    bestReturn: returns.length ? Math.max(...returns) : null,
    bestSharpe: sharpes.length ? Math.max(...sharpes) : null,
    avgReturn: returns.length ? returns.reduce((sum, value) => sum + value, 0) / returns.length : null,
    positivePct: returns.length ? 100 * returns.filter(value => value > 0).length / returns.length : null,
    scatter,
  }
}

export function costAssumptions(summary, currency) {
  if (summary.costs === null) return 'Costs not recorded'
  if (!summary.assumptions) return 'Cost settings not recorded'
  const [slippage, fixed, percent] = summary.assumptions
  const charges = [fixed ? `${currency}${fixed}` : null, percent ? `${percent}%` : null].filter(Boolean)
  return `${slippage} bps slippage, ${charges.length ? charges.join(' + ') + ' per fill' : 'no commission'}`
}

export function equityHistory(run, timeZone) {
  const session = timeZone && new Intl.DateTimeFormat('sv-SE', { timeZone })
  const balances = new Map()
  for (const point of run.equity_curve ?? []) {
    const time = timestamp(point?.t)
    const equity = numberOrNull(point?.equity)
    if (!Number.isFinite(time) || equity === null) continue
    const day = session && /(?:Z|[+-]\d\d:\d\d)$/i.test(point.t) ? Date.parse(session.format(time)) : time
    balances.set(day, equity)
  }
  const points = Array.from(balances, ([time, equity]) => ({ time, equity }))
    .sort((left, right) => left.time - right.time)
  const final = numberOrNull(run.final_equity)
  let warning = null
  if (!points.length) warning = 'no dated equity observations'
  else if (final !== null && Math.abs(points.at(-1).equity - final) >= 0.005) {
    warning = 'chart ends at a different equity than the saved result'
  }
  return { points, warning }
}

export function compareRuns(first, second) {
  const A = summarizeRun(first)
  const B = summarizeRun(second)
  const warnings = []
  const symbols = run => [...new Set(run.symbols)].sort().join(',')
  if (timestamp(first.start_date) !== timestamp(second.start_date) || timestamp(first.end_date) !== timestamp(second.end_date)) {
    warnings.push('Different test windows')
  }
  if (symbols(first) !== symbols(second)) warnings.push('Different symbol sets')
  if (!A.assumptions || !B.assumptions) warnings.push('Incomplete cost assumptions')
  else if (A.assumptions.some((value, index) => value !== B.assumptions[index])) warnings.push('Different cost assumptions')
  const points = new Map()
  for (const [key, run, summary] of [['A', first, A], ['B', second, B]]) {
    const { capital } = summary
    if (!(capital > 0)) {
      warnings.push(`${key}: missing starting capital`)
      continue
    }
    const history = equityHistory(run)
    if (history.warning) warnings.push(`${key}: ${history.warning}`)
    for (const { time, equity } of history.points) {
      const row = points.get(time) ?? { time, A: null, B: null }
      row[key] = (equity - capital) * 100 / capital
      points.set(time, row)
    }
  }
  return { A, B, warnings, curve: Array.from(points.values()).sort((left, right) => left.time - right.time) }
}