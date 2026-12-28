// Per-market defaults + persisted watch lists, so every page follows the
// US ⇄ India selector instead of each hardcoding US tickers.
//
// The US list keeps the original storage key (existing users keep their list);
// India gets its own key so the two lists never mix.

export const WATCH_DEFAULTS = {
  us: ['AAPL', 'MSFT', 'NVDA', 'GOOGL', 'AMZN', 'META', 'TSLA', 'SPY', 'QQQ'],
  in: [
    'RELIANCE.NS', 'TCS.NS', 'HDFCBANK.NS', 'INFY.NS', 'ICICIBANK.NS',
    'SBIN.NS', 'BHARTIARTL.NS', 'ITC.NS', 'NIFTYBEES.NS',
  ],
}

export const COMPARE_DEFAULTS = {
  us: 'AAPL,MSFT,GOOGL',
  in: 'RELIANCE.NS,TCS.NS,INFY.NS',
}

export const SUGGESTION_DEFAULTS = {
  us: ['AAPL', 'MSFT', 'NVDA', 'GOOGL', 'AMZN', 'SPY'],
  in: ['RELIANCE.NS', 'TCS.NS', 'HDFCBANK.NS', 'INFY.NS', 'ITC.NS', 'NIFTYBEES.NS'],
}

const WATCH_KEY = { us: 'quant_railwatch_v1', in: 'quant_railwatch_in_v1' }
export const WATCH_EVENT = 'watch:change'

const keyFor = (market) => WATCH_KEY[market] || WATCH_KEY.us
export const defaultsFor = (table, market) => table[market] || table.us

export function loadWatch(market) {
  try {
    const s = JSON.parse(localStorage.getItem(keyFor(market)) || 'null')
    if (Array.isArray(s) && s.length) return s
  } catch {}
  return WATCH_DEFAULTS[market] || WATCH_DEFAULTS.us
}

export function persistWatch(market, arr) {
  try { localStorage.setItem(keyFor(market), JSON.stringify(arr)) } catch {}
  // Same-tab listeners (ticker strip, rail, Stocks panel) re-read the list.
  try { window.dispatchEvent(new CustomEvent(WATCH_EVENT, { detail: market })) } catch {}
}

// Per-symbol note / target / tag for the side-panel list (a saved list keeps these in the database).
const ITEMS_KEY = { us: 'quant_railwatch_items_v1', in: 'quant_railwatch_items_in_v1' }
export function loadWatchItems(market) {
  try {
    const o = JSON.parse(localStorage.getItem(ITEMS_KEY[market] || ITEMS_KEY.us) || '{}')
    return o && typeof o === 'object' && !Array.isArray(o) ? o : {}
  } catch { return {} }
}
export function persistWatchItems(market, obj) {
  try { localStorage.setItem(ITEMS_KEY[market] || ITEMS_KEY.us, JSON.stringify(obj || {})) } catch {}
}
