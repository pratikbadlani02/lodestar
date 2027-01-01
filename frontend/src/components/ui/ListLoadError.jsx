import { useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { Alert, Button } from './primitives'

export default function ListLoadError({ name, stale, retry }) {
  const [pending, setPending] = useState(false)

  async function reload() {
    setPending(true)
    try { await retry() } finally { setPending(false) }
  }

  return (
    <div role="alert" className="mb-3">
      <Alert variant={stale ? 'warn' : 'error'} title={stale ? `${name} refresh failed. Showing previous results.` : `${name} unavailable`}>
        <Button variant="ghost" icon={RefreshCw} disabled={pending} aria-busy={pending} onClick={reload}>
          {pending ? 'Retrying...' : 'Retry'}
        </Button>
      </Alert>
    </div>
  )
}