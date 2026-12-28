// Client-side cache for the Subsectors page so switching between subsectors/sectors is instant.
// Entries live in memory and in localStorage (so they survive reloads) and expire after a
// user-chosen time (default 24h). The same number is sent to the API as max_age so the server
// cache honours it too. Payloads that are still loading (pending fundamentals) or errored are
// never stored.

const PREFIX = 'lodestar_sub_cache_v1:'
const TTL_KEY = 'quant_subsector_cache_ttl'

export const TTL_OPTIONS = [
  [300, '5 minutes'],
  [3600, '1 hour'],
  [21600, '6 hours'],
  [86400, '24 hours'],
  [259200, '3 days'],
  [604800, '7 days'],
]
export const DEFAULT_TTL = 86400

const mem = new Map()

export function getTtl() {
  try {
    const v = Number(localStorage.getItem(TTL_KEY))
    return TTL_OPTIONS.some(([s]) => s === v) ? v : DEFAULT_TTL
  } catch { return DEFAULT_TTL }
}

export function setTtl(seconds) {
  try { localStorage.setItem(TTL_KEY, String(seconds)) } catch { /* private mode */ }
}

/** Cached entry {t, data} if it is younger than `ttl` seconds, else null. */
export function cacheGet(key, ttl) {
  let entry = mem.get(key)
  if (!entry) {
    try {
      const raw = localStorage.getItem(PREFIX + key)
      if (raw) { entry = JSON.parse(raw); mem.set(key, entry) }
    } catch { entry = null }
  }
  if (!entry || Date.now() - entry.t > ttl * 1000) return null
  return entry
}

export function cacheSet(key, data) {
  const entry = { t: Date.now(), data }
  mem.set(key, entry)
  const write = () => localStorage.setItem(PREFIX + key, JSON.stringify(entry))
  try { write() } catch {
    // Storage full: drop the oldest half of our entries and retry once.
    try {
      const mine = Object.keys(localStorage).filter((k) => k.startsWith(PREFIX))
        .map((k) => { try { return [k, JSON.parse(localStorage.getItem(k)).t] } catch { return [k, 0] } })
        .sort((a, b) => a[1] - b[1])
      mine.slice(0, Math.ceil(mine.length / 2)).forEach(([k]) => localStorage.removeItem(k))
      write()
    } catch { /* memory copy still works */ }
  }
}

/** Remove every entry whose key starts with `prefix` ('' = all). */
export function cacheDelete(prefix = '') {
  for (const k of [...mem.keys()]) if (k.startsWith(prefix)) mem.delete(k)
  try {
    Object.keys(localStorage).filter((k) => k.startsWith(PREFIX + prefix)).forEach((k) => localStorage.removeItem(k))
  } catch { /* ignore */ }
}
