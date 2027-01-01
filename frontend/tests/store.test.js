import test from 'node:test'
import assert from 'node:assert/strict'
import { initStoreWS, useStore } from '../src/lib/store.js'
import { api } from '../src/lib/api.js'
import { selectMarket } from '../src/lib/marketPreference.js'

function installGlobal(context, name, value) {
  const prior = Object.getOwnPropertyDescriptor(globalThis, name)
  Object.defineProperty(globalThis, name, { configurable: true, value })
  context.after(() => {
    if (prior) Object.defineProperty(globalThis, name, prior)
    else delete globalThis[name]
  })
}

test.afterEach(() => {
  selectMarket('us', false)
  useStore.setState(useStore.getInitialState(), true)
})

test('a stale 401 leaves a newer login intact; a current 401 clears the session and redirects once', async context => {
  const redirects = []
  const location = { pathname: '/alerts', search: '?severity=critical', set href(value) { redirects.push(value) } }
  const storage = new Map([['quant_token', 'old']])
  installGlobal(context, 'window', Object.assign(new EventTarget(), { location }))
  installGlobal(context, 'sessionStorage', { getItem: key => storage.get(key), removeItem: key => storage.delete(key) })
  context.mock.method(globalThis, 'fetch', async () => new Response(null, { status: 401 }))
  const earlier = api.getMe()
  storage.set('quant_token', 'new')
  await assert.rejects(earlier, { status: 401 })
  assert.equal(storage.get('quant_token'), 'new')
  assert.equal(redirects.length, 0)
  await assert.rejects(api.getMe(), { status: 401 })
  assert.equal(storage.has('quant_token'), false)
  assert.deepEqual(redirects, ['/login?from=%2Falerts%3Fseverity%3Dcritical'])
  await assert.rejects(api.getMe(), { status: 401 })
  assert.equal(redirects.length, 1)
})

test('an older account response cannot overwrite the newly selected market when storage is unavailable', async context => {
  installGlobal(context, 'sessionStorage', { getItem: () => null })
  installGlobal(context, 'localStorage', { setItem() { throw new Error('Storage unavailable') } })
  const delayed = Promise.withResolvers()
  const urls = []
  context.mock.method(globalThis, 'fetch', async url => {
    urls.push(url)
    return url === '/api/account?market=us' ? delayed.promise : Response.json({ market: 'in', currency: 'INR' })
  })
  const earlier = useStore.getState().loadAccount()
  await Promise.resolve()
  selectMarket('in')
  await useStore.getState().loadAccount()
  delayed.resolve(Response.json({ market: 'us', currency: 'USD' }))
  await earlier
  assert.deepEqual(urls, ['/api/account?market=us', '/api/account?market=in'])
  assert.equal(useStore.getState().account.currency, 'INR')
})

for (const [slice, loader] of [['orders', 'loadOrders'], ['alerts', 'loadAlerts'], ['strategies', 'loadStrategies']]) {
  test(`${slice}: concurrent reads share a request and failed refreshes retain the last successful list`, async context => {
    installGlobal(context, 'sessionStorage', { getItem: () => null })
    const rows = [{ id: 'fixture', acknowledged: false }]
    const responses = [503, rows, 503, []]
    const fetch = context.mock.method(globalThis, 'fetch', async () => {
      const result = responses.shift()
      return result === 503 ? new Response('Unavailable', { status: 503 }) : Response.json(result)
    })
    const load = useStore.getState()[loader]
    await Promise.all([load(), load()])
    assert.equal(fetch.mock.callCount(), 1)
    assert.equal(useStore.getState()[`${slice}Loaded`], true)
    assert.equal(useStore.getState()[`${slice}Error`], true)
    await load()
    assert.equal(useStore.getState()[`${slice}Error`], false)
    assert.deepEqual(useStore.getState()[slice], rows)
    await load()
    assert.equal(useStore.getState()[`${slice}Error`], true)
    assert.deepEqual(useStore.getState()[slice], rows)
    if (slice === 'alerts') assert.equal(useStore.getState().unackCount, 1)
    await load()
    assert.equal(useStore.getState()[`${slice}Error`], false)
    assert.deepEqual(useStore.getState()[slice], [])
    if (slice === 'alerts') assert.equal(useStore.getState().unackCount, 0)
  })
}

test('only verified control snapshots establish mode and switch states', async context => {
  installGlobal(context, 'sessionStorage', { getItem: () => null })
  const verified = { mode: 'paper', is_live: false, trading_enabled: false, strategies_enabled: false }
  const responses = [{}, { ...verified, is_live: true }, { ...verified, trading_enabled: 'false' }, verified, null]
  context.mock.method(globalThis, 'fetch', async () => {
    const next = responses.shift()
    return next ? Response.json(next) : new Response('Offline', { status: 503 })
  })
  const load = useStore.getState().loadControl
  for (const expected of [null, null, null, verified, null]) {
    await load()
    assert.deepEqual(useStore.getState().control, expected)
    assert.equal(useStore.getState().controlError, expected === null)
  }
})

test('one connection follows reconnects; logout stops refreshes and discards late account data', async context => {
  context.mock.timers.enable({ apis: ['setInterval', 'setTimeout', 'Date'], now: 100000 })
  const sockets = []
  class Socket extends EventTarget {
    static OPEN = 1
    constructor() { super(); sockets.push(this) }
    open() { this.readyState = 1; this.dispatchEvent(new Event('open')) }
    close() { this.readyState = 3; this.dispatchEvent(new Event('close')) }
    send() {}
  }
  const storage = new Map([['quant_token', 'offline']])
  installGlobal(context, 'sessionStorage', { getItem: key => storage.get(key), removeItem: key => storage.delete(key) })
  installGlobal(context, 'WebSocket', Socket)
  installGlobal(context, 'window', Object.assign(new EventTarget(), { location: new URL('https://fixture.invalid/') }))
  installGlobal(context, 'document', Object.assign(new EventTarget(), { visibilityState: 'visible' }))
  const pending = Promise.withResolvers()
  const fetch = context.mock.method(globalThis, 'fetch', async url => url.startsWith('/api/orders') ? pending.promise : Response.json([]))
  initStoreWS()
  initStoreWS()
  const orders = useStore.getState().loadOrders()
  await useStore.getState().loadAlerts()
  assert.equal(sockets.length, 1)
  assert.equal(useStore.getState().wsConnected, false)
  sockets[0].open()
  assert.equal(useStore.getState().wsConnected, true)
  sockets[0].close()
  assert.equal(useStore.getState().wsConnected, false)
  context.mock.timers.tick(5000)
  assert.equal(sockets.length, 2)
  sockets[1].open()
  assert.equal(useStore.getState().wsConnected, true)
  api.logout()
  assert.equal(sockets[1].readyState, 3)
  assert.equal(useStore.getState().wsConnected, false)
  pending.resolve(Response.json([{ id: 'previous' }]))
  await orders
  assert.deepEqual(useStore.getState().orders, [])
  const calls = fetch.mock.callCount()
  context.mock.timers.tick(65000)
  window.dispatchEvent(new Event('market:change'))
  await Promise.resolve()
  assert.equal(fetch.mock.callCount(), calls)
  assert.equal(sockets.length, 2)
})