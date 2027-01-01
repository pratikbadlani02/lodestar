// Global app store — single source of truth for live trading state.
//
// Pages subscribe to the slices they need; the WebSocket pushes updates here
// so we don't need per-page polling loops. The store also exposes loaders
// that hit the REST API once on mount and on WS-triggered invalidation.
//
// Design notes:
// - State is broken into namespaced slices to make selectors cheap.
// - Each loader is idempotent; concurrent calls coalesce via in-flight maps.
// - WS messages map to invalidations, not direct state writes, so the REST
//   call remains the canonical source (server is authoritative).

import { create } from 'zustand'
import { api, connectWebSocket } from './api.js'
import { toast } from './toast.js'
import { startPolling } from './polling.js'
import { currentMarket } from './marketPreference.js'

const inflight = new Map()
function coalesce(key, fn) {
  if (inflight.has(key)) return inflight.get(key)
  const current = () => inflight.get(key) === request
  const update = patch => { if (current()) useStore.setState(patch) }
  const request = Promise.resolve()
    .then(() => { if (current()) return fn(update) })
    .finally(() => { if (current()) inflight.delete(key) })
  inflight.set(key, request)
  return request
}

export const useStore = create((set, get) => ({
  // ── Control / health ─────────────────────────────────────
  control: null,
  controlError: false,
  health: null,
  loadControl: () => coalesce('control', async update => {
    try {
      const control = await api.getControl()
      const valid = typeof control?.is_live === 'boolean' &&
        control.mode === (control.is_live ? 'live' : 'paper') &&
        typeof control.trading_enabled === 'boolean' && typeof control.strategies_enabled === 'boolean'
      update({ control: valid ? control : null, controlError: !valid })
    } catch { update({ control: null, controlError: true }) }
  }),
  loadHealth: () => coalesce('health', async update => {
    try { update({ health: await api.health() }) } catch { update({ health: null }) }
  }),

  // ── Account & positions ──────────────────────────────────
  account: null,
  positions: [],
  positionsMarket: null,
  positionsFailed: false,
  loadAccount: () => {
    const mkt = currentMarket()
    return coalesce(`account:${mkt}`, async update => {
      try {
        const account = await api.getAccount(mkt)
        if (mkt === currentMarket()) update({ account: account?.market === mkt ? account : null })
      } catch { if (mkt === currentMarket()) update({ account: null }) }
    })
  },
  loadPositions: () => {
    const mkt = currentMarket()
    return coalesce(`positions:${mkt}`, async update => {
      try {
        const positions = await api.getPositions(mkt)
        if (mkt === currentMarket()) update({ positions, positionsMarket: mkt, positionsFailed: false })
      } catch { if (mkt === currentMarket()) update({ positionsFailed: true }) }
    })
  },

  // ── Orders ───────────────────────────────────────────────
  // `*Loaded` flags flip true after the first fetch resolves (success OR
  // failure) so pages can distinguish "still loading" from "loaded, empty"
  // and avoid showing skeletons forever on a quiet/empty account.
  orders: [],
  ordersLoaded: false,
  ordersError: false,
  loadOrders: (limit = 100) => coalesce('orders', async update => {
    try {
      update({ orders: await api.listOrders(limit), ordersLoaded: true, ordersError: false })
    } catch {
      update({ ordersLoaded: true, ordersError: true })
    }
  }),

  // ── Alerts ───────────────────────────────────────────────
  alerts: [],
  alertsLoaded: false,
  alertsError: false,
  unackCount: 0,
  loadAlerts: () => coalesce('alerts', async update => {
    try {
      const all = await api.listAlerts({ limit: 100 })
      update({ alerts: all, unackCount: all.filter((alert) => !alert.acknowledged).length, alertsLoaded: true, alertsError: false })
    } catch {
      update({ alertsLoaded: true, alertsError: true })
    }
  }),

  // ── Strategies ───────────────────────────────────────────
  strategies: [],
  strategiesLoaded: false,
  strategiesError: false,
  loadStrategies: () => coalesce('strategies', async update => {
    try {
      update({ strategies: await api.listStrategies(), strategiesLoaded: true, strategiesError: false })
    } catch {
      update({ strategiesLoaded: true, strategiesError: true })
    }
  }),

  // ── Backtests ────────────────────────────────────────────
  backtests: [],
  backtestsLoaded: false,
  backtestsError: false,
  loadBacktests: () => coalesce('backtests', async update => {
    try {
      update({ backtests: await api.listBacktests(), backtestsLoaded: true, backtestsError: false })
    } catch {
      update({ backtestsLoaded: true, backtestsError: true })
    }
  }),

  // ── WS connection state ──────────────────────────────────
  wsConnected: false,
  wsLastMessage: null,

  // Internal: WS event router (called by initStoreWS)
  _onWsMessage: (msg) => {
    set({ wsLastMessage: msg })
    switch (msg.type) {
      case 'order_update':
        get().loadOrders()
        get().loadPositions()
        get().loadAccount()
        break
      case 'position_closed':
        get().loadPositions()
        get().loadAccount()
        break
      case 'alert':
      case 'price_alert_triggered':
        get().loadAlerts()
        break
      case 'control_update':
        get().loadControl()
        break
      case 'strategy_update':
      case 'strategy_signal':
        get().loadStrategies()
        break
      case 'backtest_completed':
        get().loadBacktests()
        if (msg.return_pct != null) {
          const ret = Number(msg.return_pct).toFixed(2)
          toast.success('Backtest completed', {
            description: `${ret}% return · ${msg.trades ?? 0} trades`,
          })
        }
        break
      case 'trade':
        // Live tape — handled by Workspace ticker / Tape page directly via WS
        break
      default:
        break
    }
  },
  _setWs: (connected) => set({ wsConnected: connected }),
}))

// ── Bootstrap — call once at app start ──────────────────────
// Wires the WebSocket to the store, kicks off initial loads, and sets up
// a long-interval safety refresh in case the WS misses an event.
let bootstrapped = false
export function initStoreWS() {
  if (bootstrapped) return
  bootstrapped = true

  function refresh() {
    const st = useStore.getState()
    st.loadControl()
    st.loadHealth()
    st.loadAccount()
    st.loadPositions()
    st.loadOrders()
    st.loadAlerts()
  }
  refresh()
  const stopPolling = startPolling(refresh, 30000, { immediate: false })

  // Re-pull the account + positions when the user switches market.
  function changeMarket() {
    useStore.setState({ positions: [], positionsMarket: null, positionsFailed: false, account: null })
    const st = useStore.getState()
    st.loadAccount()
    st.loadPositions()
  }
  window.addEventListener('market:change', changeMarket)
  const ws = connectWebSocket(useStore.getState()._onWsMessage, useStore.getState()._setWs)
  window.addEventListener('session:ended', () => {
    stopPolling()
    window.removeEventListener('market:change', changeMarket)
    ws.close()
    inflight.clear()
    useStore.setState(useStore.getInitialState(), true)
    bootstrapped = false
  }, { once: true })
}

// ── Selectors — let pages subscribe to only what they need ─
export const selectControl    = (s) => s.control
export const selectHealth     = (s) => s.health
export const selectAccount    = (s) => s.account
export const selectPositions  = (s) => s.positions
export const selectOrders     = (s) => s.orders
export const selectOrdersLoaded     = (s) => s.ordersLoaded
export const selectAlerts     = (s) => s.alerts
export const selectAlertsLoaded     = (s) => s.alertsLoaded
export const selectUnackCount = (s) => s.unackCount
export const selectStrategies = (s) => s.strategies
export const selectStrategiesLoaded = (s) => s.strategiesLoaded
export const selectBacktests  = (s) => s.backtests
export const selectBacktestsLoaded  = (s) => s.backtestsLoaded
export const selectWsState    = (s) => ({ connected: s.wsConnected, last: s.wsLastMessage })
