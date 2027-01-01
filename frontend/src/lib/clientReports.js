const areas = new Set([
  'workspace', 'backtests', 'backtest-compare', 'portfolio-lab', 'optimizer', 'strategies',
  'market', 'analytics', 'subsectors', 'watchlists', 'orders', 'positions', 'account', 'alerts',
])
const lastSent = new Map()

export async function reportClientError(kind, path, status, token, send = fetch) {
  if (!token || (kind === 'api' && status !== null && !(status >= 500 && status <= 599))) return
  const section = path.split(/[/?#]/)[1]
  const area = areas.has(section) ? section : 'other'
  const key = `${kind}:${area}`
  const now = Date.now()
  if (now - (lastSent.get(key) ?? 0) < 60000) return
  lastSent.set(key, now)
  try {
    await send('/api/health/client-error', {
      method: 'POST', referrerPolicy: 'no-referrer', redirect: 'error',
      headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
      body: JSON.stringify({ kind, area, status }),
    })
  } catch { return }
}