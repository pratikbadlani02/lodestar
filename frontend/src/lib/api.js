// API client v2 — adds analytics, optimizer, alerts, websocket
import { loadWatch, persistWatch, loadWatchItems, persistWatchItems } from './marketDefaults.js'
import { reportClientError } from './clientReports.js'
import { currentMarket } from './marketPreference.js'

const BASE = '/api'

function getToken() { return sessionStorage.getItem('quant_token') }
export function reportRouteError() { void reportClientError('route', window.location.pathname, null, getToken()) }
export function setToken(token) {
  if (token) sessionStorage.setItem('quant_token', token)
  else {
    sessionStorage.removeItem('quant_token')
    window.dispatchEvent(new Event('session:ended'))
  }
}

function mkt(market) {
  return market || currentMarket()
}

async function request(method, path, body) {
  const headers = {}
  const token = getToken()
  if (token) headers['Authorization'] = `Bearer ${token}`

  let payload
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }

  let res
  try {
    res = await fetch(`${BASE}${path}`, { method, headers, body: payload })
  } catch (error) {
    if (error.name !== 'AbortError') void reportClientError('api', path, null, token)
    throw error
  }
  if (res.status === 401) {
    // Only force the user to /login if they had a token (i.e. their session
    // expired mid-use). Anonymous callers hitting a private endpoint should
    // just receive the 401 — pages can decide how to surface it.
    if (token && token === getToken()) {
      setToken(null)
      const here = window.location.pathname + window.location.search
      window.location.href = `/login?from=${encodeURIComponent(here)}`
    }
    const err = new Error('unauthorized'); err.status = 401; throw err
  }
  if (!res.ok) {
    if (res.status >= 500) void reportClientError('api', path, res.status, token)
    const text = await res.text()
    let detail
    try { detail = JSON.parse(text) } catch { detail = text || `HTTP ${res.status}` }
    const validation = Array.isArray(detail?.detail) && detail.detail.map(issue => issue.msg).filter(Boolean).join(' ')
    const err = new Error(typeof detail === 'string' ? detail : (validation || detail?.detail?.reason || detail?.detail || `HTTP ${res.status}`))
    err.status = res.status; err.detail = detail; throw err
  }
  if (res.status === 204) return null
  if (res.headers.get('content-type')?.startsWith('text/csv')) return res.blob()
  return res.json()
}

async function downloadCsv(path, filename) {
  const data = await request('GET', path)
  const url = URL.createObjectURL(data)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

export const DEFAULT_LIST_ID = 'default'
function defaultList(market) {
  const m = mkt(market)
  return { id: DEFAULT_LIST_ID, name: 'Default (side panel)', owner: 'you', virtual: true,
    symbols: loadWatch(m), items: loadWatchItems(m) }
}

export const api = {
  login: async (u, p) => {
    const f = new URLSearchParams(); f.set('username', u); f.set('password', p)
    const r = await fetch(`${BASE}/auth/login`, { method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' }, body: f })
    if (r.status === 429) {
      const seconds = Number(r.headers.get('Retry-After'))
      const delay = Number.isInteger(seconds) && seconds > 0 ? `in ${seconds} seconds` : 'later'
      throw new Error(`Too many login attempts. Try again ${delay}.`)
    }
    if (!r.ok) throw new Error('Login failed')
    const d = await r.json(); setToken(d.access_token); return d
  },
  logout: () => setToken(null),

  health: () => request('GET', '/health'),
  liveness: () => request('GET', '/health/live'),
  getControl: () => request('GET', '/control/state'),
  kill: (reason) => request('POST', '/control/kill', { reason }),
  resume: () => request('POST', '/control/resume'),
  pauseStrategies: () => request('POST', '/control/strategies/pause'),
  resumeStrategies: () => request('POST', '/control/strategies/resume'),
  liquidate: (reason, expected_mode) => request('POST', '/control/liquidate', { reason, expected_mode }),

  getMarkets: () => request('GET', '/market/markets'),
  getAccount: (market) => request('GET', `/account${market ? `?market=${market}` : ''}`),
  getPositions: (market) => request('GET', `/positions${market ? `?market=${market}` : ''}`),

  listStrategyTypes: () => request('GET', '/strategies/available'),
  listStrategies: () => request('GET', '/strategies'),
  createStrategy: (d) => request('POST', '/strategies', d),
  updateStrategy: (id, d) => request('PATCH', `/strategies/${id}`, d),
  deleteStrategy: (id) => request('DELETE', `/strategies/${id}`),

  listOrders: (limit = 50) => request('GET', `/orders?limit=${limit}`),
  submitOrder: (d) => request('POST', '/orders', d),
  syncOrder: (id) => request('POST', `/orders/${id}/sync`),

  listBacktests: () => request('GET', '/backtests'),
  createBacktest: (d) => request('POST', '/backtests', d),
  getBacktest: (id) => request('GET', `/backtests/${id}`),
  getBacktestBenchmark: (id) => request('GET', `/backtests/${id}/benchmark`),
  getBacktestTrades: (id) => request('GET', `/backtests/${id}/trades`),
  deleteBacktest: (id) => request('DELETE', `/backtests/${id}`),

  getOhlcv: (symbol, days = 365, timeframe = '1d') => request('GET', `/market/ohlcv/${symbol}?days=${days}&timeframe=${timeframe}`),
  fetchMarket: (symbol, days = 365, timeframe = '1Day') => request('POST', `/market/fetch/${symbol}?lookback_days=${days}&timeframe=${timeframe}`),

  getAudit: (limit = 100) => request('GET', `/audit?limit=${limit}`),

  // ── v2 ────────────────────────────────────────────────────
  getEquityCurve: (days = 30) => request('GET', `/analytics/equity-curve?days=${days}`),
  getPortfolioRisk: (days = 90) => request('GET', `/analytics/portfolio-risk?lookback_days=${days}`),
  getStrategyPnl: (days = 30) => request('GET', `/analytics/strategy-pnl?days=${days}`),

  listAlerts: (params = {}) => {
    const q = new URLSearchParams(params).toString()
    return request('GET', `/alerts${q ? `?${q}` : ''}`)
  },
  ackAlert: (id) => request('POST', `/alerts/${id}/ack`),

  listOptimizerRuns: () => request('GET', '/optimizer'),
  simulatePortfolio: data => request('POST', '/analytics/portfolio-simulation', data),
  optimizerStrategies: () => request('GET', '/optimizer/available'),
  createOptimizerRun: (d) => request('POST', '/optimizer', d),
  getOptimizerRun: (id) => request('GET', `/optimizer/${id}`),

  exportOrdersCsv: () => downloadCsv('/export/orders.csv', 'orders.csv'),
  exportBacktestCsv: (id) => downloadCsv(`/export/backtest/${id}/trades.csv`, `backtest_${id}.csv`),

  // ── v3 Webull features ────────────────────────────────────────
  // The side-panel list ("Default") lives in this browser, not the database. It is added to the lists for
  // signed-in users and every call below understands its id, so each page's list picker shows it.
  listWatchlists: async (market) => {
    const db = await request('GET', `/watchlists?market=${mkt(market)}`)
    return getToken() ? [defaultList(market), ...db] : db
  },
  createWatchlist: (d) => request('POST', '/watchlists', d),
  updateWatchlist: async (id, d) => {
    if (id !== DEFAULT_LIST_ID) return request('PATCH', `/watchlists/${id}`, d)
    const m = mkt()
    const symbols = d.symbols ? [...new Set(d.symbols.map((x) => String(x).trim().toUpperCase()).filter(Boolean))] : loadWatch(m)
    if (d.symbols) persistWatch(m, symbols)
    if (d.items || d.symbols) {
      const keep = new Set(symbols)
      const items = d.items || loadWatchItems(m)
      persistWatchItems(m, Object.fromEntries(Object.entries(items).filter(([k]) => keep.has(k))))
    }
    return defaultList(m)
  },
  deleteWatchlist: (id) => (id === DEFAULT_LIST_ID
    ? Promise.reject(new Error('The default list powers the side panel and can’t be deleted'))
    : request('DELETE', `/watchlists/${id}`)),
  getWatchlistQuotes: async (id) => {
    if (id === DEFAULT_LIST_ID) {
      const d = defaultList()
      return { ...(await request('POST', '/watchlists/adhoc/quotes', { symbols: d.symbols })), name: d.name }
    }
    const r = await request('GET', `/watchlists/${id}/quotes`)   // id may be 'all'
    if (id !== 'all' || !getToken()) return r
    // "All lists" also covers the default list: fetch whatever the server doesn't already know about.
    const d = defaultList()
    const extra = d.symbols.filter((s) => !(s in (r.lists || {})))
    const more = extra.length ? await request('POST', '/watchlists/adhoc/quotes', { symbols: extra }).catch(() => null) : null
    const lists = { ...(r.lists || {}) }
    for (const s of d.symbols) lists[s] = [...(lists[s] || []), d.name]
    return { ...r, quotes: { ...r.quotes, ...(more?.quotes || {}) }, lists }
  },
  getWatchlistOverview: async (id) => {
    if (id === DEFAULT_LIST_ID) return request('POST', '/watchlists/adhoc/overview', { symbols: defaultList().symbols })
    const r = await request('GET', `/watchlists/${id}/overview`)  // id may be 'all'
    if (id !== 'all' || !getToken()) return r
    const have = new Set((r.rows || []).map((x) => x.symbol))
    const extra = defaultList().symbols.filter((s) => !have.has(s))
    if (!extra.length) return r
    const more = await request('POST', '/watchlists/adhoc/overview', { symbols: extra }).catch(() => null)
    return more ? { ...r, rows: [...(r.rows || []), ...more.rows],
      fundamentals_pending: (r.fundamentals_pending || 0) + (more.fundamentals_pending || 0) } : r
  },

  // ── Subsector watchlists (shared; writes are admin-only) ───────
  getSubsectorTaxonomy: () => request('GET', '/subsectors/taxonomy'),
  getSubsectorSummary: ({ sector, subsectors, maxAge, refresh } = {}) => {
    const p = new URLSearchParams()
    if (sector) p.set('sector', sector)
    if (subsectors) p.set('subsectors', subsectors)
    if (maxAge) p.set('max_age', maxAge)
    if (refresh) p.set('refresh', 'true')
    const q = p.toString()
    return request('GET', `/subsectors/summary${q ? `?${q}` : ''}`)
  },
  getSubsector: (slug, { maxAge, refresh } = {}) => {
    const p = new URLSearchParams()
    if (maxAge) p.set('max_age', maxAge)
    if (refresh) p.set('refresh', 'true')
    const q = p.toString()
    return request('GET', `/subsectors/${slug}${q ? `?${q}` : ''}`)
  },
  getSubsectorAiSummary: (slug) => request('GET', `/subsectors/${slug}/ai-summary`),
  generateSubsectorAiSummary: (slug, force = false) => request('POST', `/subsectors/${slug}/ai-summary${force ? '?force=true' : ''}`),
  getSubsectorEarnings: (slug) => request('GET', `/subsectors/${slug}/earnings`),
  getStockCard: (symbol) => request('GET', `/subsectors/stock/${encodeURIComponent(symbol)}`),
  getStockFinancials: (symbol) => request('GET', `/subsectors/stock/${encodeURIComponent(symbol)}/financials`),
  placeStocks: (body) => request('POST', '/subsectors/stocks', body),
  addSubsectorSymbols: (slug, symbols) => request('POST', `/subsectors/${slug}/symbols`, { symbols }),
  removeSubsectorSymbol: (slug, symbol) => request('DELETE', `/subsectors/${slug}/symbols/${encodeURIComponent(symbol)}`),
  restoreSubsectorDefaults: (slug) => request('POST', `/subsectors/${slug}/restore-defaults`),

  getNews: (symbols, limit = 20, market) => {
    const p = new URLSearchParams({ limit, market: mkt(market) })
    if (symbols) p.set('symbols', symbols)
    return request('GET', `/market/news?${p}`)
  },
  getSnapshots: (symbols, market) => request('GET', `/market/snapshots?symbols=${symbols}&market=${mkt(market)}`),
  screenStocks: (params = {}, market) => {
    const p = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => v !== '' && v !== undefined && p.set(k, v))
    p.set('market', mkt(market))
    return request('GET', `/market/screener?${p}`)
  },

  listPriceAlerts: () => request('GET', '/price-alerts'),
  createPriceAlert: (d) => request('POST', '/price-alerts', d),
  deletePriceAlert: (id) => request('DELETE', `/price-alerts/${id}`),

  // ── Fundamentals / options / earnings (yfinance-backed) ──────
  getProfile: (symbol) => request('GET', `/market/profile/${symbol}`),
  getFundamentals: (symbol, period = 'annual') => request('GET', `/market/fundamentals/${symbol}?period=${period}`),
  getOptionExpirations: (symbol) => request('GET', `/market/options/${symbol}/expirations`),
  getOptionChain: (symbol, expiry) => request('GET', `/market/options/${symbol}${expiry ? `?expiry=${expiry}` : ''}`),
  getEarnings: (symbol) => request('GET', `/market/earnings/${symbol}`),
  getEarningsCalendar: (symbols) => request('GET', `/market/earnings/calendar?symbols=${symbols}`),
  getAnalysts: (symbol) => request('GET', `/market/analysts/${symbol}`),
  getHolders: (symbol) => request('GET', `/market/holders/${symbol}`),
  getDividends: (symbol) => request('GET', `/market/dividends/${symbol}`),
  getSplits: (symbol) => request('GET', `/market/splits/${symbol}`),
  getSustainability: (symbol) => request('GET', `/market/sustainability/${symbol}`),
  getRecommendationTrend: (symbol) => request('GET', `/market/recommendation-trend/${symbol}`),

  // ── Tape / quotes / movers / crypto / sentiment ──────────────
  getTrades: (symbol, limit = 200) => request('GET', `/market/trades/${symbol}?limit=${limit}`),
  getQuotes: (symbol, limit = 200) => request('GET', `/market/quotes/${symbol}?limit=${limit}`),
  getMovers: (top = 25, market) => request('GET', `/market/movers?top=${top}&market=${mkt(market)}`),
  getMostActives: (top = 25, by = 'volume', market) => request('GET', `/market/most-actives?top=${top}&by=${by}&market=${mkt(market)}`),
  getCryptoSnapshots: (symbols) => request('GET', `/market/crypto/snapshots?symbols=${encodeURIComponent(symbols)}`),
  getCryptoBars: (symbol, days = 180, timeframe = '1Day') =>
    request('GET', `/market/crypto/bars/${encodeURIComponent(symbol)}?days=${days}&timeframe=${timeframe}`),
  getNewsSentiment: (symbol, limit = 30) => request('GET', `/market/news-sentiment/${symbol}?limit=${limit}`),
  // (per-symbol news routes by the symbol's suffix on the backend)

  // ── Sentiment scanner (ranked top picks) ─────────────────────
  getSentimentUniverses: (market) => request('GET', `/market/sentiment-scan/universes?market=${mkt(market)}`),
  getSentimentScan: ({ universe = 'megacap', symbols = '', refresh = false } = {}) => {
    const p = new URLSearchParams({ universe })
    if (symbols) p.set('symbols', symbols)
    if (refresh) p.set('refresh', 'true')
    return request('GET', `/market/sentiment-scan?${p}`)
  },

  // ── Holistic analysis ────────────────────────────────────────
  getAnalysis: (symbol, includeNews = true) =>
    request('GET', `/market/analysis/${symbol}?include_news=${includeNews}`),
  getEarningsSurprise: (symbol) => request('GET', `/market/earnings-surprise/${symbol}`),
  getShortInterest: (symbol) => request('GET', `/market/short-interest/${symbol}`),

  // ── Users (admin) ─────────────────────────────────────────────
  listUsers: () => request('GET', '/users'),
  createUser: (d) => request('POST', '/users', d),
  deleteUser: (id) => request('DELETE', `/users/${id}`),
  updateUserRole: (id, role) => request('PATCH', `/users/${id}/role?role=${role}`),
  getMe: () => request('GET', '/auth/me'),
}

// ── WebSocket helper ─────────────────────────────────────────────────
export function connectWebSocket(onMessage, onConnection = () => {}) {
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  const url = `${proto}//${window.location.host}/api/ws`
  let socket, reconnect, ping
  let stopped = false

  function connect() {
    socket = new WebSocket(url)
    socket.addEventListener('open', () => {
      if (stopped) return
      onConnection(true)
      ping = setInterval(() => {
        if (socket.readyState === WebSocket.OPEN) socket.send('ping')
      }, 30000)
    })
    socket.addEventListener('message', event => {
      if (stopped) return
      try { onMessage(JSON.parse(event.data)) } catch {}
    })
    socket.addEventListener('close', () => {
      clearInterval(ping)
      if (stopped) return
      onConnection(false)
      reconnect = setTimeout(connect, 5000)
    })
  }

  connect()
  return {
    close() {
      stopped = true
      clearTimeout(reconnect)
      clearInterval(ping)
      socket.close()
      onConnection(false)
    },
  }
}
