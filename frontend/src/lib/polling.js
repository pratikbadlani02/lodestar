// Quote polling that only runs while someone can actually see the numbers.
//
// startPolling(fn, ms, { el }) calls fn now and then about every `ms`, but only while the browser tab is
// visible and, when `el` is given, that element is on screen (a collapsed rail, a `display:none` panel or a
// scrolled-away block all count as off screen). Coming back into view refreshes at once if the data is older
// than `ms`. Returns a stop() function, so it drops straight into a useEffect cleanup.

export function startPolling(fn, ms, { el = null, immediate = true } = {}) {
  let last = immediate ? 0 : Date.now()     // immediate=false: the caller already loaded; first refresh is ms from now
  let stopped = false
  let inView = !el                          // with an element, wait for the observer to say it is on screen
  let io = null

  const active = () => !stopped && inView && document.visibilityState === 'visible'
  const run = () => { last = Date.now(); try { fn() } catch { /* the caller handles its own errors */ } }
  const maybeRun = () => { if (active() && Date.now() - last >= ms) run() }

  if (el && typeof IntersectionObserver !== 'undefined') {
    io = new IntersectionObserver((entries) => {
      inView = entries[entries.length - 1].isIntersecting
      maybeRun()
    })
    io.observe(el)
  } else {
    inView = true
  }

  // A cheap local check each second keeps the cadence accurate without a request per second.
  const timer = setInterval(maybeRun, 1000)
  document.addEventListener('visibilitychange', maybeRun)
  maybeRun()

  return () => {
    stopped = true
    clearInterval(timer)
    document.removeEventListener('visibilitychange', maybeRun)
    if (io) io.disconnect()
  }
}

// Pages where someone is watching markets or trading. The watchlist rail, the ticker strip and the
// top-bar quote only show (and only fetch) on these; admin, research-tooling and learning pages do not.
const MARKET_PREFIXES = [
  'coach', 'market', 'stocks', 'screener', 'scanner', 'heatmap', 'movers', 'tape', 'crypto',
  'analysis', 'fundamentals', 'options', 'earnings', 'dividends', 'insiders', 'compare',
  'workspace', 'dashboard', 'trade', 'paper', 'orders', 'positions', 'watchlists', 'subsectors',
]

export function isMarketView(pathname) {
  const first = String(pathname || '/').split('/').filter(Boolean)[0]
  return !first || MARKET_PREFIXES.includes(first)
}
