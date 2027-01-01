import { useEffect, useState } from 'react'
import { RefreshCw, Plus, ListOrdered } from 'lucide-react'
import { api } from '../lib/api'
import { useOrderReview } from '../components/OrderReview'
import { currencySymbolOf, marketOf } from '../lib/MarketContext'
import { toast } from '../lib/toast'
import { useStore, selectOrders, selectOrdersLoaded } from '../lib/store'
import {
  PageShell, PageHeader, Card, Button, IconButton, Modal,
  Input, Select, Checkbox, FormField, Alert, StatusBadge, SkeletonRows,
} from '../components/ui/primitives'
import EmptyState from '../components/ui/EmptyState'
import ListLoadError from '../components/ui/ListLoadError'

const uncertain = order => ['awaiting_broker', 'broker_outcome_unknown'].includes(order.reason)
const canSync = order => marketOf(order.symbol) === 'us' && (
  ['submitted', 'accepted', 'partially_filled'].includes(order.status) || uncertain(order)
)

export default function Orders() {
  // Orders come from the global store; WS pushes updates on order_update events
  // so we never have to poll. Empty initial state shows skeleton via length check.
  const orders = useStore(selectOrders)
  const ordersLoaded = useStore(selectOrdersLoaded)
  const loadFailed = useStore(state => state.ordersError)
  const [showSubmit, setShowSubmit] = useState(false)
  const [role, setRole] = useState(null)
  const [syncing, setSyncing] = useState(null)
  const admin = role === 'admin'
  const loading = !ordersLoaded && orders.length === 0

  useEffect(() => {
    let active = true
    api.getMe().then(user => { if (active) setRole(user.role) })
      .catch(() => { if (active) setRole('unavailable') })
    return () => { active = false }
  }, [])

  async function sync(id) {
    if (!admin || syncing) return
    setSyncing(id)
    try {
      const order = await api.syncOrder(id)
      if (uncertain(order)) {
        toast.warn('Order still unconfirmed', { description: 'Check the broker using the client reference before placing another order.' })
      } else toast.info(`Order ${order.status.replaceAll('_', ' ')}`)
      useStore.getState().loadOrders()
    } catch (error) { toast.apiError(error, 'Could not verify order status') }
    finally { setSyncing(null) }
  }

  return (
    <PageShell>
      <PageHeader
        icon={ListOrdered}
        title="Orders"
        subtitle={role === 'viewer' ? 'Read-only order activity' : role === 'unavailable' ? 'Account permissions unavailable' : 'Manual and strategy order activity'}
        actions={admin && (
          <Button variant="primary" icon={Plus} disabled={loadFailed || !ordersLoaded} onClick={() => setShowSubmit(true)}>
            Manual Order
          </Button>
        )}
      />

      {loadFailed && <ListLoadError name="Orders" stale={orders.length > 0} retry={useStore.getState().loadOrders} />}
      {(!loadFailed || orders.length > 0) && <Card className="overflow-hidden">
        {loading ? (
          <div className="p-5"><SkeletonRows count={6} cols={7} /></div>
        ) : orders.length === 0 ? (
          <EmptyState
            icon={ListOrdered}
            title="No orders yet"
            body="No manual or strategy orders recorded."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm t-dense">
              <thead>
                <tr>
                  <th className="text-left">Time</th>
                  <th className="text-left">Symbol</th>
                  <th className="text-left">Mode</th>
                  <th className="text-left">Side</th>
                  <th className="text-right">Qty</th>
                  <th className="text-right">Filled</th>
                  <th className="text-right">Avg Price</th>
                  <th className="text-left">Status</th>
                  <th className="text-left">Reason</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {orders.map((o) => (
                  <tr key={o.id}>
                    <td className="text-ink-3 font-mono tabular text-xs">{new Date(o.submitted_at).toLocaleString()}</td>
                    <td className="font-mono font-semibold">{o.symbol}</td>
                    <td className={`uppercase text-xs ${o.mode === 'live' ? 'text-warn' : 'text-ink-3'}`}>{o.mode}</td>
                    <td className={`font-mono font-semibold ${o.side === 'buy' ? 'text-up' : 'text-down'}`}>
                      {o.side.toUpperCase()}
                    </td>
                    <td className="text-right font-mono tabular">{o.qty}</td>
                    <td className="text-right font-mono tabular">{o.filled_qty}</td>
                    <td className="text-right font-mono tabular">
                      {o.avg_fill_price ? `${currencySymbolOf(o.symbol)}${Number(o.avg_fill_price).toLocaleString(undefined, { maximumFractionDigits: 8 })}` : <span className="text-ink-5">—</span>}
                    </td>
                    <td><StatusBadge status={o.status} /></td>
                    <td className="text-ink-4 text-xs max-w-xs" title={o.reason}>
                      {uncertain(o) ? (
                        <div className="text-warn">Unconfirmed at broker<div className="font-mono text-ink-3 select-all break-all">{o.client_order_id}</div></div>
                      ) : o.reason?.replaceAll('_', ' ') || '—'}
                    </td>
                    <td>
                      {admin && canSync(o) && (
                        <IconButton icon={RefreshCw} label={`Sync ${o.symbol} order`} disabled={!!syncing} size="sm" onClick={() => sync(o.id)} />
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>}

      {showSubmit && <SubmitModal onClose={() => setShowSubmit(false)} onSubmitted={() => setShowSubmit(false)} />}
    </PageShell>
  )
}

function SubmitModal({ onClose, onSubmitted }) {
  const review = useOrderReview()
  const [symbol, setSymbol] = useState('')
  const [side, setSide] = useState('buy')
  const [qty, setQty] = useState('1')
  const [orderType, setOrderType] = useState('market')
  const [limitPrice, setLimitPrice] = useState('')
  const [stopPrice, setStopPrice] = useState('')
  const [tif, setTif] = useState('day')
  const [extendedHours, setExtendedHours] = useState(false)
  const [err, setErr] = useState(null)
  const [submitting, setSubmitting] = useState(false)

  const needsLimit = ['limit', 'stop_limit'].includes(orderType)
  const needsStop  = ['stop', 'stop_limit'].includes(orderType)

  async function submit(e) {
    e.preventDefault()
    setSubmitting(true); setErr(null)
    try {
      const payload = {
        symbol, side, qty,
        order_type: orderType, time_in_force: tif, extended_hours: extendedHours,
      }
      if (needsLimit) payload.limit_price = limitPrice
      if (needsStop) payload.stop_price = stopPrice
      const order = await review(payload)
      if (!order) return
      toast.success(`${side.toUpperCase()} ${qty} ${order.symbol}: ${order.status.replaceAll('_', ' ')}`, {
        description: `${orderType} · ${tif.toUpperCase()}`,
      })
      onSubmitted()
    } catch (e2) {
      const detail = e2.detail?.detail || e2.message
      setErr(typeof detail === 'string' ? detail : JSON.stringify(detail, null, 2))
      toast.apiError(e2, 'Order rejected')
    } finally { setSubmitting(false) }
  }

  return (
    <Modal
      title="Manual Order"
      subtitle="All orders pass through the full risk gate before submission"
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button variant={side === 'buy' ? 'up' : 'down'} onClick={submit} disabled={submitting}>
            {submitting ? 'Reviewing...' : `Review ${side}`}
          </Button>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-3">
        <FormField label="Symbol">
          <Input mono className="uppercase" placeholder="AAPL" value={symbol}
            onChange={(e) => setSymbol(e.target.value.toUpperCase())} required />
        </FormField>

        <div className="grid grid-cols-2 gap-3">
          <FormField label="Side">
            <Select value={side} onChange={(e) => setSide(e.target.value)}>
              <option value="buy">BUY</option>
              <option value="sell">SELL</option>
            </Select>
          </FormField>
          <FormField label="Type">
            <Select value={orderType} onChange={(e) => setOrderType(e.target.value)}>
              <option value="market">Market</option>
              <option value="limit">Limit</option>
              <option value="stop">Stop</option>
              <option value="stop_limit">Stop-Limit</option>
            </Select>
          </FormField>
        </div>

        <div className="grid grid-cols-2 gap-3">
          <FormField label="Quantity">
            <Input mono type="number" min="0.001" step="any" value={qty} onChange={(e) => setQty(e.target.value)} required />
          </FormField>
          <FormField label="TIF">
            <Select value={tif} onChange={(e) => setTif(e.target.value)}>
              <option value="day">Day</option>
              <option value="gtc">GTC</option>
              <option value="ioc">IOC</option>
              <option value="fok">FOK</option>
              <option value="opg">OPG</option>
            </Select>
          </FormField>
        </div>

        {needsLimit && (
          <FormField label="Limit Price">
            <Input mono type="number" step="0.01" min="0.01" placeholder="$" value={limitPrice}
              onChange={(e) => setLimitPrice(e.target.value)} />
          </FormField>
        )}
        {needsStop && (
          <FormField label="Stop Trigger Price">
            <Input mono type="number" step="0.01" min="0.01" placeholder="$" value={stopPrice}
              onChange={(e) => setStopPrice(e.target.value)} />
          </FormField>
        )}

        <Checkbox
          checked={extendedHours}
          onChange={(e) => setExtendedHours(e.target.checked)}
          label="Extended hours"
          hint={extendedHours && orderType === 'market' ? 'Requires limit order on Alpaca' : null}
        />

        {err && (
          <Alert variant="error" title="Order rejected">
            <pre className="font-mono whitespace-pre-wrap text-2xs leading-relaxed">{err}</pre>
          </Alert>
        )}
      </form>
    </Modal>
  )
}
