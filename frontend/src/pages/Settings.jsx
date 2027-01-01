import { useEffect, useRef, useState } from 'react'
import { ShieldAlert, Pause, Play, AlertOctagon, Settings as SettingsIcon } from 'lucide-react'
import { api } from '../lib/api'
import { useStore, selectControl } from '../lib/store'
import ListLoadError from '../components/ui/ListLoadError'
import {
  PageShell, PageHeader, Card, Button, Input, Alert, Pill, SkeletonRows,
} from '../components/ui/primitives'

export default function Settings() {
  const ctrl = useStore(selectControl)
  const controlError = useStore(state => state.controlError)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const [result, setResult] = useState(null)
  const [admin, setAdmin] = useState(false)
  const active = useRef(false)
  const modeVerified = ctrl?.mode === (ctrl?.is_live ? 'live' : 'paper')

  useEffect(() => {
    let mounted = true
    api.getMe().then(user => { if (mounted) setAdmin(user.role === 'admin') }).catch(() => {})
    return () => { mounted = false }
  }, [])

  async function run(fn, liquidation = false) {
    if (!admin || active.current) return
    active.current = true
    setBusy(true); setErr(null)
    if (liquidation) setResult(null)
    try {
      const response = await fn()
      if (liquidation) setResult(response)
    } catch (error) {
      setErr(liquidation && error.status !== 409
        ? 'Liquidation not verified. Check trading controls, open orders and positions at the broker before taking further action.'
        : error.message)
    } finally {
      const store = useStore.getState()
      if (liquidation) { store.loadAccount(); store.loadOrders(); store.loadPositions() }
      await store.loadControl()
      active.current = false
      setBusy(false)
    }
  }

  return (
    <PageShell>
      <PageHeader
        icon={SettingsIcon}
        title="Settings & Controls"
        subtitle="Runtime control and safety switches"
      />

      {err && <Alert variant="error">{err}</Alert>}
      {controlError ? (
        <div className="space-y-4 max-w-3xl">
          <ListLoadError name="Trading controls" retry={useStore.getState().loadControl} />
          {admin && <KillButton disabled={busy} onKill={reason => run(() => api.kill(reason))} />}
          {result && <LiquidationResult result={result} />}
        </div>
      ) : !ctrl ? (
        <Card className="p-5"><SkeletonRows count={3} cols={3} /></Card>
      ) : (
        <div className="space-y-4 max-w-3xl">
          {modeVerified ? <ModeBanner isLive={ctrl.is_live} /> : <Alert variant="warn">Trading mode unavailable.</Alert>}
          {!admin && <p className="text-xs text-ink-3">Read-only controls</p>}

          <ControlCard
            title="Global Trading"
            subtitle="Kill switch — stops all order submission (does not close positions)"
            state={ctrl.trading_enabled ? 'Active' : 'Halted'}
            stateVariant={ctrl.trading_enabled ? 'up' : 'down'}
          >
            {!admin ? null : ctrl.trading_enabled ? (
              <KillButton disabled={busy} onKill={(reason) => run(() => api.kill(reason))} />
            ) : (
              <Button variant="up" icon={Play} disabled={busy} onClick={() => run(() => api.resume())}>
                Resume Trading
              </Button>
            )}
          </ControlCard>

          <ControlCard
            title="Strategy Execution"
            subtitle="Pause or resume all strategy ticks — manual orders are unaffected"
            state={ctrl.strategies_enabled ? 'Running' : 'Paused'}
            stateVariant={ctrl.strategies_enabled ? 'up' : 'warn'}
          >
            {!admin ? null : ctrl.strategies_enabled ? (
              <Button variant="ghost" icon={Pause} disabled={busy}
                onClick={() => run(() => api.pauseStrategies())}
                className="!bg-warn/10 !border-warn/30 !text-warn hover:!bg-warn/20">
                Pause Strategies
              </Button>
            ) : (
              <Button variant="up" icon={Play} disabled={busy}
                onClick={() => run(() => api.resumeStrategies())}>
                Resume Strategies
              </Button>
            )}
          </ControlCard>

          <ControlCard
            title="Emergency Liquidation"
            subtitle="Halts trading and strategies, then requests cancellation and closure for Alpaca US and the India simulator. Fills are not guaranteed."
            danger
          >
            {admin && modeVerified && <LiquidateButton key={ctrl.mode} mode={ctrl.mode} disabled={busy}
              onLiquidate={reason => run(() => api.liquidate(reason, ctrl.mode), true)} />}
            {result && <LiquidationResult result={result} />}
          </ControlCard>
        </div>
      )}
    </PageShell>
  )
}

function ModeBanner({ isLive }) {
  if (isLive) {
    return (
      <Alert variant="error" title="LIVE TRADING ACTIVE">
        Real money at risk. Enabled via <code className="font-mono text-2xs">ALPACA_LIVE_CONFIRMED=true</code> in .env
      </Alert>
    )
  }
  return (
    <Alert variant="success" title="PAPER TRADING MODE">
      Safe mode — no real money at risk. Default setting.
    </Alert>
  )
}

function ControlCard({ title, subtitle, state, stateVariant, danger, children }) {
  return (
    <Card className={`p-5 ${danger ? 'border-down/40' : ''}`}>
      <div className="flex items-start justify-between gap-4 mb-4">
        <div className="min-w-0">
          <h3 className="font-display font-semibold text-ink-1">{title}</h3>
          <p className="text-2xs text-ink-4 mt-1 leading-relaxed">{subtitle}</p>
        </div>
        {state && <Pill variant={stateVariant} className="uppercase tracking-wider">{state}</Pill>}
      </div>
      {children}
    </Card>
  )
}

function KillButton({ onKill, disabled }) {
  const [show, setShow] = useState(false)
  const [reason, setReason] = useState('')

  if (!show) return (
    <Button variant="down" icon={ShieldAlert} disabled={disabled} onClick={() => setShow(true)}>
      Activate Kill Switch
    </Button>
  )

  return (
    <div className="space-y-2">
      <Input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason (required)" autoFocus />
      <div className="flex gap-2">
        <Button variant="down" className="flex-1"
          disabled={!reason}
          onClick={() => { onKill(reason); setShow(false); setReason('') }}>
          Confirm Kill
        </Button>
        <Button variant="ghost" onClick={() => { setShow(false); setReason('') }}>Cancel</Button>
      </div>
    </div>
  )
}

function LiquidationResult({ result }) {
  const verified = result.status === 'verified_flat'
  return (
    <div role={verified ? 'status' : 'alert'} className="mt-3 space-y-2 text-xs">
      <Alert variant={verified ? 'success' : 'warn'}>
        {verified ? 'No positions or open orders reported at verification.' : 'Liquidation incomplete or unverified. Check the broker before resuming.'}
      </Alert>
      {[[`US ${result.mode}`, result.us], ['India simulator', result.in_sim]].map(([label, book]) => (
        <div key={label} className="flex flex-wrap gap-x-3 gap-y-1 text-ink-3">
          <strong>{label}</strong>
          <span>Positions remaining: {book?.positions_remaining ?? 'unknown'}</span>
          <span>Open orders: {book?.open_orders == null ? 'unknown' : book.open_orders ? 'yes' : 'no'}</span>
          <span>Failed closures: {book?.failed_closures ?? 'unknown'}</span>
          {book?.failed_steps?.length > 0 && <span className="text-warn">Unverified: {book.failed_steps.join(', ').replaceAll('_', ' ')}</span>}
        </div>
      ))}
    </div>
  )
}

function LiquidateButton({ onLiquidate, disabled, mode }) {
  const [show, setShow] = useState(false)
  const [confirm, setConfirm] = useState('')
  const [reason, setReason] = useState('')

  if (!show) return (
    <Button variant="down" icon={AlertOctagon} disabled={disabled} onClick={() => setShow(true)}>
      Liquidate All Positions
    </Button>
  )

  return (
    <div className="space-y-2">
      <Input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="Reason (required)" autoFocus />
      <p className="text-sm font-semibold text-down">{mode.toUpperCase()} US account and India simulator</p>
      <Input mono value={confirm} onChange={(e) => setConfirm(e.target.value)}
        placeholder='Type "LIQUIDATE" to confirm'
        className="!border-down/40 focus:!border-down" />
      <div className="flex flex-wrap gap-2">
        <Button variant="down" className="flex-1"
          disabled={disabled || confirm !== 'LIQUIDATE' || !reason.trim() || reason.trim().length > 500}
          onClick={() => { onLiquidate(reason.trim()); setShow(false); setConfirm(''); setReason('') }}>
          Confirm {mode} liquidation
        </Button>
        <Button variant="ghost" onClick={() => { setShow(false); setConfirm(''); setReason('') }}>Cancel</Button>
      </div>
    </div>
  )
}
