import { createContext, useContext, useEffect, useRef, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { ShieldCheck, TriangleAlert } from 'lucide-react'
import { api } from '../lib/api'
import { marketOf, useMarket } from '../lib/MarketContext'
import { useStore } from '../lib/store'
import { Alert, Button } from './ui/primitives'

const ReviewContext = createContext(null)
export const useOrderReview = () => useContext(ReviewContext)

const reasons = {
  order_in_progress: 'Another order for this symbol and side is working or unconfirmed. Check Orders before trying again.',
  price_unavailable: 'No recent price is available for the risk check.',
  market_clock_unavailable: 'Market hours could not be verified.',
  market_closed: 'The market is closed for new purchases.',
  insufficient_shares: 'Not enough shares are available to sell.',
  insufficient_buying_power: 'This order exceeds available buying power.',
  reservation_unavailable: 'A pending buy has no reliable price. Check outstanding orders before placing another buy.',
  max_positions_reached: 'The account has reached its position limit.',
  position_size_exceeded: 'The resulting position would exceed the account limit.',
  trading_disabled: 'Trading is paused.',
  daily_loss_limit_breached: 'The daily loss limit has been reached.',
}

function validate(order) {
  const positive = value => Number.isFinite(Number(value)) && Number(value) > 0
  if (!/^[A-Z0-9][A-Z0-9.&-]{0,15}$/.test(order.symbol)) return 'Enter a valid stock symbol.'
  if (!positive(order.qty)) return 'Enter a positive quantity.'
  const stop = ['stop', 'stop_limit'].includes(order.order_type)
  if (stop && !positive(order.stop_price)) return 'Enter a positive stop trigger.'
  if (['limit', 'stop_limit'].includes(order.order_type) && !positive(order.limit_price)) return 'Enter a positive limit price.'
  if (order.extended_hours && order.order_type !== 'limit') return 'Extended hours require a limit order.'
  if ((stop || order.extended_hours) && !['day', 'gtc'].includes(order.time_in_force)) return 'Choose Day or GTC for this order.'
  if (marketOf(order.symbol) === 'in' && (stop || order.extended_hours || order.time_in_force !== 'day')) {
    return 'The India simulator supports immediate day market and limit fills only.'
  }
}

export function OrderReviewProvider({ children }) {
  const location = useLocation()
  const { market } = useMarket()
  const pending = useRef(null)
  const [ticket, setTicket] = useState(null)

  function review(order, { paperOnly = false } = {}) {
    if (pending.current) return Promise.resolve(null)
    return new Promise(resolve => {
      pending.current = resolve
      setTicket({
        order: { ...order, symbol: order.symbol.trim().toUpperCase() },
        paperOnly: paperOnly || /^\/(paper|learn|coach)(\/|$)/i.test(location.pathname),
        route: location.key, market,
      })
    })
  }

  function finish(result = null) {
    pending.current?.(result)
    pending.current = null
    setTicket(null)
  }

  return (
    <ReviewContext.Provider value={review}>
      {children}
      {ticket && <ReviewDialog {...ticket} finish={finish} changed={location.key !== ticket.route || market !== ticket.market} />}
    </ReviewContext.Provider>
  )
}

function ReviewDialog({ order, paperOnly, market, changed, finish }) {
  const dialog = useRef(null)
  const sent = useRef(false)
  const [account, setAccount] = useState(null)
  const [quote, setQuote] = useState(null)
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)
  const [expired, setExpired] = useState(false)
  const [expiresAt] = useState(() => Date.now() + 60000)
  const [reference, setReference] = useState('')
  const [quoteExpired, setQuoteExpired] = useState(false)
  const stamp = Date.parse(quote?.t)
  const buying = order.side === 'buy'
  const live = account?.mode === 'live'

  useEffect(() => {
    const remaining = stamp + 60000 - Date.now()
    if (!(remaining > 0 && remaining <= 60000)) return
    const timer = setTimeout(() => setQuoteExpired(true), remaining)
    return () => clearTimeout(timer)
  }, [stamp])

  useEffect(() => {
    const element = dialog.current
    element.showModal()
    const timer = setTimeout(() => setExpired(true), Math.max(0, expiresAt - Date.now()))
    return () => { clearTimeout(timer); element.close() }
  }, [expiresAt])

  useEffect(() => {
    let cancelled = false
    async function prepare() {
      const problem = validate(order)
      if (problem) return setError(problem)
      if (marketOf(order.symbol) !== market) return setError('The symbol does not match the selected market.')
      const user = await api.getMe()
      if (cancelled) return
      if (user?.role !== 'admin') return setError('Read-only account. Only administrators can submit orders.')
      const [current, data] = await Promise.all([
        api.getAccount(market), api.getSnapshots(order.symbol, market).catch(() => null),
      ])
      if (cancelled) return
      if (current?.market !== market || !['paper', 'live'].includes(current.mode)) return setError('Account mode could not be verified.')
      if ((paperOnly || market === 'in') && current.mode !== 'paper') return setError('Paper trading is unavailable on this live account. No order was sent.')
      if (current.trading_enabled !== true) return setError(reasons.trading_disabled)
      setQuote(data?.snapshots?.[order.symbol]?.latestQuote)
      setAccount(current)
    }
    prepare().catch(() => { if (!cancelled) setError('Could not verify the account. No order was sent.') })
    return () => { cancelled = true }
  }, [market, order, paperOnly])

  const problem = error || (!sending && (expired || changed) ? 'Review expired. Check the account and order again.' : '')
  const unknown = 'Order outcome unknown. Check Orders and the broker before trying again.'
  async function confirm() {
    if (sent.current || !account || problem) return
    if (Date.now() >= expiresAt) return setExpired(true)
    if (!globalThis.crypto?.randomUUID) return setError('A secure connection is required. No order was sent.')
    const requestId = crypto.randomUUID()
    setReference(`manual-${requestId.replaceAll('-', '')}`)
    sent.current = true
    setSending(true)
    try {
      const result = await api.submitOrder({ ...order, expected_mode: account.mode, request_id: requestId })
      if (['submitted', 'accepted', 'partially_filled', 'filled'].includes(result?.status)) {
        finish(result)
      } else if (['rejected', 'canceled', 'expired', 'risk_rejected'].includes(result?.status)) {
        setError(`Order ${result.status.replaceAll('_', ' ')}. Check Orders for details.`)
      } else setError(unknown)
    } catch (failure) {
      const detail = failure.detail?.detail
      if (detail?.reason === 'duplicate_order') {
        setError('This order was already recorded. Check Orders before taking further action.')
      } else if (failure.status === 422) {
        if (!detail?.reason) setReference('')
        const risk = detail?.risk_check
        if (detail?.reason === 'insufficient_buying_power' && Number(risk?.reserved_buying_power) > 0) {
          setError(`This order requires ${money(risk.required)}. Lodestar reserved ${money(risk.reserved_buying_power)} for outstanding buys, leaving ${money(risk.available)} available.`)
        } else if (detail?.reason === 'max_positions_reached' && risk?.reserved_positions > 0) {
          setError(`Position limit reached (${risk.max}). Held: ${risk.current}. Reserved for outstanding buys: ${risk.reserved_positions}.`)
        } else {
          setError(reasons[detail?.reason] || detail?.reason?.replaceAll('_', ' ') || detail?.[0]?.msg || 'Check order terms.')
        }
      } else if ([401, 403, 409].includes(failure.status)) {
        setReference('')
        setError('Account access or trading mode changed. No order was sent.')
      } else setError(unknown)
    } finally {
      setSending(false)
      useStore.getState().loadOrders()
    }
  }

  const age = Date.now() - stamp
  const current = !quoteExpired && age >= 0 && age < 60000
  const price = order.limit_price || (current && (buying ? quote?.ap : quote?.bp))
  const currency = market === 'in' ? 'INR' : 'USD'
  const money = value => Number(value).toLocaleString(undefined, { style: 'currency', currency })
  const rows = [
    ['Account', `${market === 'in' ? 'India simulator' : 'Alpaca US'} / ${currency}`],
    ['Order type', order.order_type.replace('_', ' ')],
    ['Duration', order.time_in_force.toUpperCase()],
    ['Session', order.extended_hours ? 'Extended requested' : 'Regular'],
    ['Stop trigger', order.stop_price], ['Limit price', order.limit_price],
    [market === 'us' ? 'IEX quote' : 'Quote', Number.isFinite(stamp) ? `${current ? '' : 'Stale / '}${new Date(stamp).toLocaleString()}` : 'Time unavailable'],
    [order.limit_price ? 'Value at limit' : 'Estimated value', price > 0 ? money(Number(order.qty) * Number(price)) : 'Unavailable'],
    ['Broker buying power', buying && account?.buying_power != null ? money(account.buying_power) : null],
  ]

  return (
    <dialog ref={dialog} aria-labelledby="review-title" className="m-auto w-[min(26rem,92vw)] max-h-[90dvh] rounded-lg bg-surf-1 text-ink-1 shadow-2xl backdrop:bg-black/70"
      onKeyDown={event => event.stopPropagation()} onCancel={event => { event.preventDefault(); if (!sending) finish() }}>
      <div className="p-5 space-y-4">
        <div className="flex items-center justify-between gap-3">
          <h2 id="review-title" className="font-display text-base font-semibold">Review order</h2>
          {account && <strong className={`text-xs uppercase ${live ? 'text-down' : 'text-accent'}`}>{account.mode}</strong>}
        </div>
        {problem ? <div role="alert">
          <Alert variant="warn">{problem}</Alert>
          {reference && <p className="mt-3 text-xs text-ink-3">Client reference <code className="select-all break-all">{reference}</code></p>}
        </div> : !account ? (
          <p role="status" className="text-sm text-ink-3">Checking account and quote...</p>
        ) : (
          <>
            <div className="flex gap-2 items-baseline flex-wrap font-mono text-lg font-semibold break-all">
              <span className={buying ? 'text-up' : 'text-down'}>{order.side.toUpperCase()}</span>{order.qty} {order.symbol}
            </div>
            <dl className="text-xs divide-y divide-surf-3">
              {rows.filter(([, value]) => value != null).map(([label, value]) => (
                <div key={label} className="flex justify-between gap-3 py-2">
                  <dt className="text-ink-3 shrink-0">{label}</dt><dd className="text-right font-mono break-all">{value}</dd>
                </div>
              ))}
            </dl>
            <Alert variant={live ? 'warn' : 'info'}>
              {live ? 'Real money. ' : 'No real money. '}
              {market === 'in' ? 'Simulated fills are immediate.' : 'Prices can change. Submission does not guarantee a fill.'}
            </Alert>
          </>
        )}
        <div className="flex justify-end flex-wrap gap-2">
          <Button variant="ghost" disabled={sending} onClick={() => finish()}>{problem ? 'Close' : 'Cancel'}</Button>
          {account && !problem && <Button variant={live ? 'down' : 'primary'} icon={live ? TriangleAlert : ShieldCheck} disabled={sending} onClick={confirm}>
            {sending ? 'Submitting...' : `Confirm ${account.mode} ${order.side}`}
          </Button>}
        </div>
      </div>
    </dialog>
  )
}