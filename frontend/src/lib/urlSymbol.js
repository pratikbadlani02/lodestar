// Symbol (and thus market) named by the current URL, read synchronously at
// startup. Lets the providers initialise from the address bar on a browser
// refresh, instead of first rendering the previously stored symbol — which
// fired a burst of requests for the wrong ticker whose slow replies could land
// after, and overwrite, the right one.

const PATH_RE = /^\/(?:analysis|fundamentals|options|tape|dividends|insiders)\/([^/?#]+)/i

export function symbolFromLocation() {
  try {
    const { pathname, searchParams } = new URL(window.location.href)
    const q = searchParams.get('symbol')
    if (q && q.trim()) return q.trim().toUpperCase()
    const m = pathname.match(PATH_RE)
    if (m) return decodeURIComponent(m[1]).trim().toUpperCase()
  } catch {}
  return null
}
