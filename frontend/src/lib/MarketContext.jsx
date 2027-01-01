// Global market selector (US ⇄ India).
//
// A lightweight UX scope: it decides which symbol universe the search shows,
// which currency the dashboard formats in, and which account the trading
// surfaces query. The backend derives the *actual* market from each symbol's
// suffix (Indian tickers carry .NS/.BO), so this is purely a front-of-house
// preference, persisted in localStorage.

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { setActiveCurrency } from '../components/ui/format'
import { MARKET_KEY, marketOf, currentMarket, selectMarket } from './marketPreference.js'
import { exchangeSession } from './researchDates'
import { startPolling } from './polling'
export { marketOf }

// Mirrors app/core/markets.py so the UI works without a network round-trip.
export const MARKETS = {
  us: {
    code: 'us', label: 'United States', short: 'US', flag: '🇺🇸',
    currency: 'USD', symbol: '$', suffix: '', defaultSymbol: 'AAPL',
  },
  in: {
    code: 'in', label: 'India · NSE', short: 'IN', flag: '🇮🇳',
    currency: 'INR', symbol: '₹', suffix: '.NS', defaultSymbol: 'RELIANCE.NS',
  },
}

const MarketContext = createContext({
  market: 'us',
  meta: MARKETS.us,
  setMarket: () => {},
})

export function MarketProvider({ children }) {
  const [market, setMarketState] = useState(currentMarket)

  useEffect(() => { selectMarket(currentMarket()) }, [])

  const applyMarket = useCallback((code, persist) => {
    if (!Object.hasOwn(MARKETS, code)) return
    selectMarket(code, persist)
    setMarketState(code)
    setActiveCurrency(MARKETS[code].symbol)
    // Let the store re-pull the market-scoped account/positions.
    try { window.dispatchEvent(new CustomEvent('market:change', { detail: code })) } catch {}
  }, [])
  const setMarket = useCallback(code => applyMarket(code, true), [applyMarket])

  // Cross-tab sync
  useEffect(() => {
    function handler(e) {
      if (e.key === MARKET_KEY && e.newValue) applyMarket(e.newValue, false)
    }
    window.addEventListener('storage', handler)
    return () => window.removeEventListener('storage', handler)
  }, [applyMarket])

  const value = useMemo(
    () => ({ market, meta: MARKETS[market], setMarket }),
    [market, setMarket],
  )
  return <MarketContext.Provider value={value}>{children}</MarketContext.Provider>
}

export function useMarket() {
  return useContext(MarketContext)
}

export function useMarketSession() {
  const { market } = useMarket()
  const [minute, setMinute] = useState(() => Math.floor(Date.now() / 60000))
  useEffect(() => startPolling(() => setMinute(Math.floor(Date.now() / 60000)), 1000), [])
  return exchangeSession(market, new Date(minute * 60000))
}

export function currencySymbolOf(symbol) {
  return MARKETS[marketOf(symbol)].symbol
}
