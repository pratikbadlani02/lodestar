import assert from 'node:assert/strict'
import test from 'node:test'
import { reportClientError } from '../src/lib/clientReports.js'

test('reports only allowlisted metadata, coalesces repeats and ignores reporting failure', async () => {
  const requests = []
  const send = async (url, options) => {
    requests.push({ url, options })
    throw new Error('offline')
  }
  await reportClientError('route', '/backtests/private-id?note=private', null, 'fixture', send)
  await reportClientError('route', '/backtests/other-id', null, 'fixture', send)
  await reportClientError('api', '/unlisted/secret', 503, 'fixture', send)
  await reportClientError('api', '/orders', 400, 'fixture', send)
  await reportClientError('route', '/orders', null, null, send)
  assert.equal(requests.length, 2)
  assert.equal(requests[0].url, '/api/health/client-error')
  assert.equal(requests[0].options.referrerPolicy, 'no-referrer')
  assert.deepEqual(requests.map(({ options }) => JSON.parse(options.body)), [
    { kind: 'route', area: 'backtests', status: null },
    { kind: 'api', area: 'other', status: 503 },
  ])
})