import { symbolFromLocation } from './urlSymbol.js'

export const MARKET_KEY = 'quant_market_v1'

export function marketOf(symbol) {
  const ticker = String(symbol || '').toUpperCase()
  return ticker.endsWith('.NS') || ticker.endsWith('.BO') ? 'in' : 'us'
}

function initialMarket() {
  const symbol = symbolFromLocation()
  if (symbol) return marketOf(symbol)
  try { return localStorage.getItem(MARKET_KEY) === 'in' ? 'in' : 'us' }
  catch { return 'us' }
}

let activeMarket = initialMarket()

export function currentMarket() {
  return activeMarket
}

export function selectMarket(code, persist = true) {
  if (code !== 'us' && code !== 'in') return
  activeMarket = code
  if (persist) {
    try { localStorage.setItem(MARKET_KEY, code) } catch {}
  }
}