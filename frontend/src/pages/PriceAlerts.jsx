import { useEffect, useRef, useState } from 'react'
import { BellRing, Plus, Trash2, CheckCircle, Clock } from 'lucide-react'
import { api } from '../lib/api'
import { useStore } from '../lib/store'
import { toast } from '../lib/toast'
import { currencySymbolOf } from '../lib/MarketContext'
import { startPolling } from '../lib/polling'
import {
  PageShell, PageHeader, Card, Button, IconButton, Modal,
  Input, Select, FormField, Alert, Pill, SkeletonRows,
} from '../components/ui/primitives'
import EmptyState from '../components/ui/EmptyState'

export default function PriceAlerts() {
  const [alerts, setAlerts] = useState([])
  const [showCreate, setShowCreate] = useState(false)
  const [loading, setLoading] = useState(true)
  const [failed, setFailed] = useState(false)
  const latest = useRef(0)

  async function load() {
    const request = ++latest.current
    try {
      const rows = await api.listPriceAlerts()
      if (request !== latest.current) return
      setAlerts(rows)
      setFailed(false)
    } catch {
      if (request === latest.current) setFailed(true)
    } finally {
      if (request === latest.current) setLoading(false)
    }
  }

  useEffect(() => {
    const stop = startPolling(load, 15000)
    const unsubscribe = useStore.subscribe((state, previous) => {
      const message = state.wsLastMessage
      if (message !== previous.wsLastMessage && message?.type === 'price_alert_triggered') load()
    })
    return () => { stop(); unsubscribe(); latest.current++ }
  }, [])

  async function remove(id) {
    try {
      await api.deletePriceAlert(id)
      await load()
    } catch (error) { toast.apiError(error, 'Could not delete price alert') }
  }

  const active = alerts.filter((a) => !a.triggered)
  const fired = alerts.filter((a) => a.triggered)

  return (
    <PageShell>
      <PageHeader
        icon={BellRing}
        title="Price Alerts"
        subtitle="Periodic checks while the service is awake. Evaluation time is not the quote time."
        actions={
          <Button variant="primary" icon={Plus} onClick={() => setShowCreate(true)}>
            New Alert
          </Button>
        }
      />

      {failed ? <Alert variant="error">Alerts unavailable. <Button onClick={load}>Retry</Button></Alert> : loading ? (
        <Card className="p-5"><SkeletonRows count={3} cols={3} /></Card>
      ) : (
        <div className="space-y-5">
          <section>
            <h2 className="text-2xs uppercase tracking-[0.16em] text-ink-4 font-semibold mb-3">
              Active <span className="text-ink-5">({active.length})</span>
            </h2>
            {active.length === 0 ? (
              <Card>
                <EmptyState
                  icon={BellRing}
                  title="No active alerts"
                  body="No pending price, volume or change alerts."
                  action={() => setShowCreate(true)}
                  actionLabel="New Alert"
                />
              </Card>
            ) : (
              <div className="space-y-2">
                {active.map((a) => <AlertCard key={a.id} alert={a} onDelete={() => remove(a.id)} />)}
              </div>
            )}
          </section>

          {fired.length > 0 && (
            <section>
              <h2 className="text-2xs uppercase tracking-[0.16em] text-ink-4 font-semibold mb-3">
                Triggered <span className="text-ink-5">({fired.length})</span>
              </h2>
              <div className="space-y-2">
                {fired.map((a) => <AlertCard key={a.id} alert={a} onDelete={() => remove(a.id)} />)}
              </div>
            </section>
          )}
        </div>
      )}

      {showCreate && (
        <CreateModal onClose={() => setShowCreate(false)} onCreate={async (data) => {
          await api.createPriceAlert(data)
          setShowCreate(false)
          load()
        }} />
      )}
    </PageShell>
  )
}

function AlertCard({ alert: a, onDelete }) {
  const triggered = a.triggered
  return (
    <Card className={`p-4 flex items-start gap-3 transition ${triggered ? 'opacity-70 border-up/30 bg-up/[0.04]' : ''}`}>
      <div className={`shrink-0 mt-0.5 ${triggered ? 'text-up' : 'text-warn'}`}>
        {triggered ? <CheckCircle size={16} /> : <Clock size={16} />}
      </div>
      <div className="flex-1 min-w-0">
        <div className="flex items-center gap-2 mb-1 flex-wrap">
          <span className="font-mono font-semibold text-ink-1">{a.symbol}</span>
          <Pill variant={a.condition === 'above' ? 'up' : 'down'} className="uppercase">
            {a.alert_type === 'volume' ? 'Volume' : a.alert_type === 'pct_change' ? 'Change from open' : 'Price'} {a.condition === 'above' ? '≥' : '≤'}{' '}
            {a.alert_type === 'price' && currencySymbolOf(a.symbol)}{Number(a.threshold).toLocaleString(undefined, { maximumFractionDigits: 8 })}{a.alert_type === 'pct_change' && '%'}
          </Pill>
          {triggered && a.triggered_at && (
            <span className="text-2xs text-ink-4 font-mono">
              fired {new Date(a.triggered_at).toLocaleString()}
            </span>
          )}
        </div>
        {a.message && <p className="text-xs text-ink-2">{a.message}</p>}
        <p className="text-2xs text-ink-5 font-mono mt-1">
          Created {new Date(a.created_at).toLocaleDateString()}
          {' · '}Last evaluated: {a.last_evaluated_at ? new Date(a.last_evaluated_at).toLocaleString() : 'No successful check recorded'}
        </p>
      </div>
      <IconButton icon={Trash2} label="Delete alert" variant="danger" size="sm" onClick={onDelete} />
    </Card>
  )
}

function CreateModal({ onClose, onCreate }) {
  const [symbol, setSymbol] = useState('')
  const [alertType, setAlertType] = useState('price')
  const [condition, setCondition] = useState('above')
  const [threshold, setThreshold] = useState('')
  const [message, setMessage] = useState('')
  const [err, setErr] = useState(null)
  const [submitting, setSubmitting] = useState(false)

  const thresholdLabel =
    alertType === 'volume' ? 'Volume threshold' :
    alertType === 'pct_change' ? 'Change % threshold' :
    `Price threshold (${currencySymbolOf(symbol)})`

  async function submit(e) {
    e.preventDefault()
    setSubmitting(true); setErr(null)
    try {
      await onCreate({
        symbol: symbol.toUpperCase(),
        alert_type: alertType,
        condition,
        threshold,
        message: message || null,
      })
    } catch (e2) { setErr(e2.message) }
    finally { setSubmitting(false) }
  }

  return (
    <Modal
      icon={BellRing}
      title="New Alert"
      subtitle="Worker checks prices every 60 seconds during market hours"
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>Cancel</Button>
          <Button variant="primary" onClick={submit} disabled={submitting}>
            {submitting ? 'Creating…' : 'Create Alert'}
          </Button>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-3">
        <FormField label="Symbol">
          <Input mono className="uppercase" placeholder="AAPL" value={symbol}
            onChange={(e) => setSymbol(e.target.value.toUpperCase())} required autoFocus />
        </FormField>

        <FormField label="Alert Type">
          <Select value={alertType} onChange={(e) => setAlertType(e.target.value)}>
            <option value="price">Price</option>
            <option value="volume">Volume</option>
            <option value="pct_change">% Change from open</option>
          </Select>
        </FormField>

        <div className="grid grid-cols-2 gap-3">
          <FormField label="Condition">
            <Select value={condition} onChange={(e) => setCondition(e.target.value)}>
              <option value="above">At or above</option>
              <option value="below">At or below</option>
            </Select>
          </FormField>
          <FormField label={thresholdLabel}>
            <Input mono type="number" step="0.00000001" min={alertType === 'pct_change' ? '-99.99999999' : '0.00000001'} value={threshold}
              onChange={(e) => setThreshold(e.target.value)} required />
          </FormField>
        </div>

        <FormField label="Message" hint="Optional">
          <Input value={message} onChange={(e) => setMessage(e.target.value)}
            placeholder="e.g. AAPL broke 200d MA" />
        </FormField>

        {err && <Alert variant="error">{err}</Alert>}
      </form>
    </Modal>
  )
}
