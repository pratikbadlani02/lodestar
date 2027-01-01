import { NavLink, Outlet, useNavigate, useLocation } from 'react-router-dom'
import { useEffect, useState } from 'react'
import {
  Bot, BarChart3, ListOrdered, Briefcase, PieChart,
  ShieldAlert, Settings, LogOut, LogIn, Lock, Activity, AlertTriangle,
  Sparkles, Bell, Shield, GitCompare, Star, Newspaper, BellRing, Users,
  TrendingUp, Filter, Zap, FlaskConical,
  Layers, Boxes, Building2, Calendar, LayoutGrid,
  Radio, Bitcoin, Coins, Gauge, PanelLeftClose, PanelLeftOpen, ChevronDown,
  X, GraduationCap, Radar,
} from 'lucide-react'
import { Toaster } from 'sonner'
import { api } from '../lib/api'
import { useStore, initStoreWS, selectControl, selectHealth, selectUnackCount } from '../lib/store'
import { useTheme } from '../lib/ThemeContext'
import { installHotkeys, useHotkey } from '../lib/hotkeys'
import TopBar from './TopBar'
import WatchRail from './WatchRail'
import Ticker from './Ticker'
import { isMarketView } from '../lib/polling'
import OrderSlideOver from './OrderSlideOver'
import CommandPalette from './CommandPalette'
import StatusBar from './StatusBar'
import ShortcutHelp from './ShortcutHelp'
import ErrorBoundary from './ErrorBoundary'
import HoverCard from './HoverCard'

// Routes whose page already renders a watchlist (the global rail would duplicate it).
const PAGES_WITH_OWN_WATCHLIST = ['/stocks', '/workspace']

const SIDEBAR_COLLAPSED_KEY = 'quant_sidebar_collapsed_v1'
const NAV_GROUPS_COLLAPSED_KEY = 'quant_nav_groups_collapsed_v1'

// Sidebar nav. `priv: true` means the route requires login — the click still
// works (RequireAuth in App.jsx will redirect to /login?from=...) but we tag
// the item visually for anonymous users so it's clear what's gated.
const NAV_GROUPS = [
  { id: 'pinned', label: null, items: [
    { to: '/',            icon: LayoutGrid,   label: 'Market',       end: true, desc: 'Today at a glance: major indices, sectors, top movers and headlines. The best place to start each day.' },
    { to: '/learn',       icon: GraduationCap, label: 'Learn', desc: 'Short, plain-English lessons and a glossary, from “what is a stock” to reading charts. Hover any dotted-underline term anywhere in the app for a quick definition.' },
    { to: '/workspace',   icon: Activity,     label: 'Workspace',    priv: true, desc: 'Your personal desk: watchlist, chart and quote side by side.' },
  ]},
  { id: 'markets', label: 'Markets', items: [
    { to: '/stocks',      icon: TrendingUp,   label: 'Stocks', desc: 'Look up any stock: price chart, fundamentals, options, dividends and insider activity in tabs.' },
    { to: '/market/region/6', icon: Newspaper, label: 'Market News', desc: 'Latest market headlines.' },
    { to: '/heatmap',     icon: LayoutGrid,   label: 'Heatmap', desc: 'A colour map of the market: each box is a company, sized by how much it trades and coloured by today’s move. Spot what’s leading or lagging in a glance.' },
    { to: '/scanner',     icon: Radar,        label: 'Sentiment Scanner', desc: 'Ranks stocks by a mix of momentum, news, earnings, analyst and insider signals. A starting list to research, not advice.' },
    { to: '/movers',      icon: Activity,     label: 'Movers', desc: 'Today’s biggest gainers, losers and most-traded stocks.' },
    { to: '/tape',        icon: Radio,        label: 'Time & Sales', desc: 'A live feed of individual trades (price, size, time) as they happen. Useful for seeing real-time activity in one stock.' },
    { to: '/crypto',      icon: Bitcoin,      label: 'Crypto', desc: 'Bitcoin and other digital currencies, which trade 24/7 and swing more than stocks.' },
    { to: '/screener',    icon: Filter,       label: 'Screener', desc: 'Filter thousands of stocks by size, valuation, growth or technical signals to build a shortlist.' },
  ]},
  // Analysis · Fundamentals · Options · Dividends · Insiders are embedded as
  // tabs inside the Stocks page (per-symbol research), so they're no longer
  // top-level menu items. Earnings (calendar) and Compare (multi-symbol) stay.
  { id: 'research', label: 'Research', items: [
    { to: '/watchlists',  icon: Star,         label: 'Watchlists',   priv: true, desc: 'Your own lists of stocks to follow, with notes, target prices, tags, performance and valuation columns.' },
    { to: '/subsectors',  icon: Boxes,        label: 'Subsectors',   priv: true, desc: 'Compare industry groups on performance, valuation and growth.' },
    { to: '/earnings',    icon: Calendar,     label: 'Earnings', desc: 'Calendar of upcoming company earnings reports. Prices often jump or drop on these days.' },
    { to: '/compare',     icon: GitCompare,   label: 'Compare Symbols', desc: 'Put up to six stocks side by side on valuation, growth and profitability.' },
  ]},
  { id: 'strategy', label: 'Strategy Lab', items: [
    { to: '/backtests',   icon: BarChart3,    label: 'Backtests',        priv: true, desc: 'Replay a strategy on past prices to see how it would have done. Past results don’t guarantee the future.' },
    { to: '/backtest-compare', icon: GitCompare, label: 'Compare Backtests', priv: true, desc: 'Compare returns, drawdowns and trading costs across two historical simulations.' },
    { to: '/portfolio-lab', icon: PieChart, label: 'Portfolio Simulator', priv: true, desc: 'Test a buy-and-hold allocation against SPY or the Nifty 50, with costs and cash.' },
    { to: '/optimizer',   icon: Sparkles,     label: 'Optimizer',        priv: true, desc: 'Rank settings on earlier sessions and evaluate the selected parameters on a separate holdout.' },
    { to: '/strategies',  icon: Bot,          label: 'Strategies',       priv: true, desc: 'Automated trading rules. They start paused, and every order still passes the risk checks.' },
  ]},
  { id: 'trade', label: 'Trade', items: [
    { to: '/coach',       icon: GraduationCap, label: 'Guided Trade', desc: 'Guided practice: reads a stock’s analysis in plain English, checks your understanding, then lets you place a safe practice trade.' },
    { to: '/trade',       icon: Zap,          label: 'Quick Trade',  priv: true, desc: 'Place a buy or sell order quickly. In paper mode this uses practice money.' },
    { to: '/paper',       icon: FlaskConical, label: 'Paper Trade',  priv: true, desc: 'Practice trading with pretend money against real prices. No real money is at risk.' },
    { to: '/orders',      icon: ListOrdered,  label: 'Orders',       priv: true, desc: 'Every order placed, by you or by a strategy: pending, filled or rejected by the risk checks.' },
    { to: '/positions',   icon: Briefcase,    label: 'Positions',    priv: true, desc: 'What you hold right now, with profit and loss on each holding.' },
  ]},
  { id: 'risk', label: 'Risk & Alerts', items: [
    { to: '/risk',        icon: Shield,       label: 'Risk Analytics',   priv: true, desc: 'How risky your portfolio is: a typical bad day (VaR), market sensitivity (beta), concentration and correlation.' },
    { to: '/alerts',      icon: Bell,         label: 'System Alerts',    priv: true, badgeKey: 'alerts', desc: 'System warnings and strategy notifications, such as a risk rule blocking an order.' },
    { to: '/price-alerts',icon: BellRing,     label: 'Price Alerts',     priv: true, desc: 'Get notified when a stock crosses a price you choose.' },
    { to: '/audit',       icon: ShieldAlert,  label: 'Audit Log',        priv: true, desc: 'A permanent record of every important action (logins, orders, kill switch, edits).' },
  ]},
  { id: 'admin', label: 'Admin', items: [
    { to: '/settings',    icon: Settings,     label: 'Settings',     priv: true, desc: 'Safety switches: the kill switch, trading on or off, and strategy controls.' },
    { to: '/users',       icon: Users,        label: 'Users',        priv: true, desc: 'Who can sign in and whether they can trade (admin) or only look (viewer).' },
  ]},
]

function loadCollapsed() {
  try { return localStorage.getItem(SIDEBAR_COLLAPSED_KEY) === '1' } catch { return false }
}
function loadGroupCollapsed() {
  try { return JSON.parse(localStorage.getItem(NAV_GROUPS_COLLAPSED_KEY) || '{}') } catch { return {} }
}
function hasToken() {
  try { return !!sessionStorage.getItem('quant_token') } catch { return false }
}

export default function Layout() {
  const navigate = useNavigate()
  const location = useLocation()
  const control    = useStore(selectControl)
  const health     = useStore(selectHealth)
  const unackCount = useStore(selectUnackCount)
  const alertsError = useStore(state => state.alertsError)
  const [collapsed, setCollapsed] = useState(loadCollapsed)
  const [groupCollapsed, setGroupCollapsed] = useState(loadGroupCollapsed)
  const [authed, setAuthed] = useState(hasToken)
  const [mobileNavOpen, setMobileNavOpen] = useState(false)

  // Close the mobile drawer when the route changes.
  useEffect(() => { setMobileNavOpen(false) }, [location.pathname])

  // Stocks and Workspace embed their own watchlist; showing the global rail too
  // put two copies of the same list on one screen.
  const hasOwnWatchlist = PAGES_WITH_OWN_WATCHLIST.some(
    (p) => location.pathname === p || location.pathname.startsWith(p + '/'),
  )

  // The watchlist rail and ticker strip (and their quote polling) only exist while someone is watching
  // markets or trading — not on strategy, backtest, admin or learning pages.
  const watchingMarkets = isMarketView(location.pathname)

  // Lock body scroll while the mobile drawer is open.
  useEffect(() => {
    if (!mobileNavOpen) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => { document.body.style.overflow = prev }
  }, [mobileNavOpen])

  // Boot the global store + WS only after auth. Anonymous users don't fetch
  // any private state. Re-check after navigation in case Login just ran.
  useEffect(() => {
    installHotkeys()
    if (authed) initStoreWS()
  }, [authed])

  // Keep `authed` in sync with sessionStorage across tabs / login flow.
  useEffect(() => {
    function check() { setAuthed(hasToken()) }
    window.addEventListener('storage', check)
    window.addEventListener('focus', check)
    return () => {
      window.removeEventListener('storage', check)
      window.removeEventListener('focus', check)
    }
  }, [])

  useHotkey('/', () => {
    const input = document.querySelector('input[placeholder*="ticker" i], input[placeholder*="search" i]')
    if (input) { input.focus(); input.select?.() }
  })
  useHotkey('shift+?', () => window.dispatchEvent(new CustomEvent('shortcut-help:open')))
  useHotkey('g m', () => navigate('/'))
  useHotkey('g s', () => navigate('/stocks'))
  useHotkey('g c', () => navigate('/screener'))
  useHotkey('g h', () => navigate('/heatmap'))
  useHotkey('g a', () => navigate('/analysis'))
  useHotkey('g p', () => navigate('/positions'))
  useHotkey('g o', () => navigate('/orders'))
  useHotkey('g t', () => navigate('/trade'))

  const refresh = () => {
    if (!authed) return
    const s = useStore.getState()
    s.loadControl(); s.loadHealth(); s.loadAccount(); s.loadPositions(); s.loadOrders(); s.loadAlerts()
  }

  useEffect(() => {
    try { localStorage.setItem(SIDEBAR_COLLAPSED_KEY, collapsed ? '1' : '0') } catch {}
  }, [collapsed])
  useEffect(() => {
    try { localStorage.setItem(NAV_GROUPS_COLLAPSED_KEY, JSON.stringify(groupCollapsed)) } catch {}
  }, [groupCollapsed])

  function logout() {
    api.logout()
    setAuthed(false)
    navigate('/')
  }
  function signIn() {
    navigate('/login')
  }
  function toggleGroup(id) { setGroupCollapsed((g) => ({ ...g, [id]: !g[id] })) }

  const isLive       = authed && control?.is_live
  const tradingOn    = authed && control?.trading_enabled
  const strategiesOn = authed && control?.strategies_enabled
  const tradingLabel = !control ? 'UNKNOWN' : tradingOn ? 'ON' : 'OFF'
  const strategiesLabel = !control ? 'UNKNOWN' : strategiesOn ? 'ON' : 'PAUSE'
  const badges = { alerts: alertsError ? null : unackCount }

  return (
    <div className="flex flex-col h-screen bg-surf-0">
     <div className="flex-1 flex min-h-0 relative">
      {/* Mobile drawer backdrop */}
      {mobileNavOpen && (
        <div
          onClick={() => setMobileNavOpen(false)}
          className="md:hidden fixed inset-0 z-40 bg-black/60 backdrop-blur-sm"
          aria-hidden="true"
        />
      )}
      <aside className={`${collapsed ? 'md:w-14' : 'md:w-56'} w-64 bg-surf-1/95 md:bg-surf-1/80 backdrop-blur-xl border-r border-white/[0.06] flex flex-col fixed md:relative inset-y-0 left-0 z-50 md:z-auto transition-transform md:transition-[width] duration-200 ${mobileNavOpen ? 'translate-x-0' : '-translate-x-full md:translate-x-0'}`}>
        <div className="absolute inset-y-0 right-0 w-px bg-gradient-to-b from-transparent via-accent/20 to-transparent" />

        {/* Brand mark + collapse toggle */}
        <div className={`${collapsed ? 'px-2' : 'px-4'} py-4 border-b border-white/[0.06]`}>
          <div className="flex items-center gap-2.5">
            <div className="relative shrink-0">
              <div className="w-8 h-8 rounded-lg bg-brand-grad flex items-center justify-center shadow-glow-accent">
                <Activity size={15} className="text-[#fff]" />
              </div>
              <div className="absolute inset-0 rounded-lg bg-brand-grad opacity-30 blur-md -z-10" />
            </div>
            {!collapsed && (
              <div className="min-w-0 flex-1">
                <div className="font-display font-semibold text-sm leading-tight text-ink-1">Lodestar</div>
                <div className={`text-2xs font-mono font-medium tracking-[0.16em] ${
                  !authed ? 'text-ink-4' : !control ? 'text-warn' : (isLive ? 'text-down' : 'text-up')
                }`}>
                  {!authed ? 'PUBLIC' : !control ? 'UNKNOWN' : (isLive ? 'LIVE' : 'PAPER')}
                </div>
              </div>
            )}
            <button
              onClick={() => setCollapsed((c) => !c)}
              title={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              className={`hidden md:flex shrink-0 w-6 h-6 rounded-md items-center justify-center text-ink-4 hover:text-ink-1 hover:bg-white/[0.06] transition ${collapsed ? 'mx-auto mt-2' : ''}`}
            >
              {collapsed ? <PanelLeftOpen size={13} /> : <PanelLeftClose size={13} />}
            </button>
            {/* Mobile close — only visible inside the drawer on phones */}
            <button
              onClick={() => setMobileNavOpen(false)}
              aria-label="Close navigation"
              className="md:hidden shrink-0 w-7 h-7 rounded-md flex items-center justify-center text-ink-3 hover:text-ink-1 hover:bg-white/[0.06] transition"
            >
              <X size={15} />
            </button>
          </div>
        </div>

        {/* Nav */}
        <nav className={`flex-1 ${collapsed ? 'px-1.5' : 'px-2'} py-2 overflow-y-auto`}>
          {NAV_GROUPS.map((group) => {
            const groupIsCollapsed = !collapsed && groupCollapsed[group.id]
            return (
              <div key={group.id} className="mb-1">
                {group.label && !collapsed && (
                  <button
                    onClick={() => toggleGroup(group.id)}
                    className="w-full flex items-center gap-1.5 pt-3 pb-1 px-2 group hover:text-ink-3 transition"
                  >
                    <ChevronDown size={9} className={`text-ink-5 transition-transform ${groupIsCollapsed ? '-rotate-90' : ''}`} />
                    <span className="text-2xs uppercase tracking-[0.16em] text-ink-5 font-medium group-hover:text-ink-4">{group.label}</span>
                  </button>
                )}
                {collapsed && group.label && (
                  <div className="my-2 mx-2 border-t border-white/[0.06]" />
                )}
                {!groupIsCollapsed && (
                  <div className="space-y-0.5">
                    {group.items.map((item) => {
                      const { to, icon: Icon, label, end, badgeKey, priv, desc } = item
                      const badge = badgeKey ? badges[badgeKey] : 0
                      const gated = priv && !authed
                      return (
                        <HoverCard key={to} as="div" side="right" width={270} delay={450} disabled={!desc}
                          content={(
                            <div className="space-y-1">
                              <div className="font-display font-semibold text-ink-1 text-sm">{label}</div>
                              <div className="text-xs text-ink-2 leading-relaxed">{desc}</div>
                              {gated && <div className="text-2xs text-ink-4 pt-1">Sign in required.</div>}
                            </div>
                          )}>
                        <NavLink to={to} end={end}
                          className={({ isActive }) =>
                            `group relative flex items-center gap-2.5 ${collapsed ? 'justify-center px-1.5 py-2' : 'px-2.5 py-1.5'} rounded-lg text-xs transition-all ${
                              isActive
                                ? 'bg-white/[0.06] text-ink-1'
                                : gated
                                  ? 'text-ink-4 hover:bg-white/[0.03] hover:text-ink-2'
                                  : 'text-ink-3 hover:bg-white/[0.03] hover:text-ink-1'
                            }`
                          }>
                          {({ isActive }) => (
                            <>
                              {isActive && (
                                <span className="absolute left-0 top-1/2 -translate-y-1/2 w-0.5 h-4 bg-brand-grad rounded-r" />
                              )}
                              <Icon size={14} className={isActive ? 'text-accent' : ''} />
                              {!collapsed && <span className="flex-1 font-medium truncate">{label}</span>}
                              {!collapsed && gated && (
                                <Lock size={10} className="text-ink-5 shrink-0" />
                              )}
                              {!collapsed && badge > 0 && (
                                <span className="bg-down/90 text-[#fff] text-2xs font-semibold rounded-full px-1.5 min-w-[18px] text-center shadow-glow-down">
                                  {badge}
                                </span>
                              )}
                              {collapsed && badge > 0 && (
                                <span className="absolute top-1 right-1 w-1.5 h-1.5 rounded-full bg-down shadow-glow-down" />
                              )}
                            </>
                          )}
                        </NavLink>
                        </HoverCard>
                      )
                    })}
                  </div>
                )}
              </div>
            )
          })}
        </nav>

        {/* Status block (auth-only) + sign in/out button */}
        <div className={`${collapsed ? 'px-1.5' : 'px-3'} py-3 border-t border-white/[0.06] space-y-2`}>
          {authed && !collapsed && (
            <>
              <div className="grid grid-cols-2 gap-2">
                <div className="bg-white/[0.025] rounded-lg p-2 border border-white/[0.04]">
                  <div className="text-2xs text-ink-4 mb-1">Trading</div>
                  <div className={`text-xs font-semibold flex items-center gap-1 ${!control ? 'text-warn' : tradingOn ? 'text-up' : 'text-down'}`}>
                    <span className="w-1.5 h-1.5 rounded-full bg-current" />
                    {tradingLabel}
                  </div>
                </div>
                <div className="bg-white/[0.025] rounded-lg p-2 border border-white/[0.04]">
                  <div className="text-2xs text-ink-4 mb-1">Strategies</div>
                  <div className={`text-xs font-semibold flex items-center gap-1 ${strategiesOn ? 'text-up' : 'text-warn'}`}>
                    <span className={`w-1.5 h-1.5 rounded-full ${strategiesOn ? 'bg-up' : 'bg-warn'}`} />
                    {strategiesLabel}
                  </div>
                </div>
              </div>
              {health && (
                <div className="flex items-center justify-between text-2xs px-1">
                  <span className="text-ink-4">Services</span>
                  <span className={`font-mono ${health.status === 'ok' ? 'text-up' : 'text-warn'}`}>
                    ● {health.status}
                  </span>
                </div>
              )}
            </>
          )}
          {authed && collapsed && (
            <div className="flex flex-col items-center gap-1.5 py-1" title={`Trading ${tradingLabel} · Strategies ${strategiesLabel}`}>
              <span className={`w-2 h-2 rounded-full ${!control ? 'bg-warn' : tradingOn ? 'bg-up shadow-glow-up' : 'bg-down'} soft-pulse`} />
              <span className={`w-2 h-2 rounded-full ${strategiesOn ? 'bg-up' : 'bg-warn'}`} />
            </div>
          )}
          {!authed && !collapsed && (
            <p className="text-2xs leading-relaxed text-ink-5">
              Sign in to access trading, strategies, and account features.
            </p>
          )}
          {authed ? (
            <button onClick={logout}
              title="Logout"
              className={`w-full flex items-center ${collapsed ? 'justify-center' : 'gap-2'} px-2.5 py-1.5 rounded-lg text-xs text-ink-3 hover:bg-white/[0.04] hover:text-ink-1 transition`}>
              <LogOut size={12} />{!collapsed && 'Logout'}
            </button>
          ) : (
            <button onClick={signIn}
              title="Sign in"
              className={`w-full flex items-center ${collapsed ? 'justify-center' : 'gap-2'} px-2.5 py-1.5 rounded-lg text-xs bg-up/10 text-up hover:bg-up/20 transition`}>
              <LogIn size={12} />{!collapsed && 'Sign in'}
            </button>
          )}
        </div>
      </aside>

      {authed && !hasOwnWatchlist && watchingMarkets && <div className="hidden lg:flex"><WatchRail /></div>}

      <main className="flex-1 flex flex-col overflow-hidden min-w-0">
        <TopBar onMenuOpen={() => setMobileNavOpen(true)} />
        {watchingMarkets && <Ticker />}
        {authed && isLive && !tradingOn && (
          <div className="bg-down/10 border-b border-down/25 px-3 md:px-4 py-2 text-xs text-down flex items-center gap-2 backdrop-blur-sm">
            <AlertTriangle size={12} className="shrink-0" />
            <span className="font-medium">Trading is HALTED.</span>
          </div>
        )}
        <div className="flex-1 overflow-auto">
          <ErrorBoundary>
            <Outlet context={{ refresh, control, health, authed }} />
          </ErrorBoundary>
        </div>
      </main>
     </div>
      <StatusBar control={control} authed={authed} />
      {authed && <OrderSlideOver />}
      <CommandPalette authed={authed} />
      <ShortcutHelp />
      <ToasterShell />
    </div>
  )
}

function ToasterShell() {
  const { theme } = useTheme()
  return (
    <Toaster
      position="bottom-right"
      theme={theme}
      richColors
      closeButton
      toastOptions={{
        style: {
          fontFamily: 'Inter, system-ui, sans-serif',
          fontSize: '13px',
        },
      }}
    />
  )
}
