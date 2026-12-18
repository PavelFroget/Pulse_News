import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { fileURLToPath, pathToFileURL } from 'node:url'

const srcUrl = (relative) => new URL(`../../frontend/src/${relative}`, import.meta.url)

// Fail the test if any auth code tries to persist tokens in Web Storage.
// Only idempotency keys (pn_idempotency_*) may be kept in sessionStorage.
const storageCalls = []
const makeStorage = (name) => {
  const data = new Map()
  return {
    getItem: (...args) => {
      storageCalls.push([name, 'getItem', ...args])
      return data.has(args[0]) ? data.get(args[0]) : null
    },
    setItem: (...args) => {
      storageCalls.push([name, 'setItem', ...args])
      data.set(args[0], String(args[1]))
    },
    removeItem: (...args) => {
      storageCalls.push([name, 'removeItem', ...args])
      data.delete(args[0])
    },
  }
}
globalThis.localStorage = makeStorage('localStorage')
globalThis.sessionStorage = makeStorage('sessionStorage')

let cookieJar = 'csrf_token=csrf-1'
globalThis.document = {
  get cookie() {
    return cookieJar
  },
  set cookie(value) {
    cookieJar = value
  },
}

const events = []
globalThis.window = {
  dispatchEvent: (event) => events.push(event.type || String(event)),
}

function jsonResponse(data, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    json: async () => data,
    blob: async () => new Blob([JSON.stringify(data)]),
  }
}

const calls = []
let refreshCount = 0
let idemAttempts = 0

globalThis.fetch = async (url, init = {}) => {
  const headers = init.headers || {}
  calls.push({
    url,
    method: init.method || 'GET',
    credentials: init.credentials,
    auth: headers.Authorization || null,
    csrf: headers['X-CSRF-Token'] || null,
    idempotency: headers['Idempotency-Key'] || null,
    hasBody: init.body !== undefined,
    body: init.body,
  })

  if (url.endsWith('/auth/refresh')) {
    refreshCount += 1
    assert.equal(init.method, 'POST')
    assert.equal(init.credentials, 'include')
    assert.equal(init.body, undefined)
    if (refreshCount === 1) {
      assert.equal(headers['X-CSRF-Token'], 'csrf-1')
      cookieJar = 'csrf_token=csrf-2'
      return jsonResponse({ access_token: 'access-2', token_type: 'bearer' })
    }
    assert.equal(headers['X-CSRF-Token'], 'csrf-2')
    cookieJar = 'csrf_token=csrf-3'
    return jsonResponse({ access_token: 'access-3', token_type: 'bearer' })
  }
  if (url === '/api/first') {
    if (headers.Authorization === 'Bearer access-1') return jsonResponse({ detail: 'expired' }, 401)
    if (headers.Authorization === 'Bearer access-2') return jsonResponse({ ok: true, step: 1 })
  }
  if (url === '/api/second') {
    if (headers.Authorization === 'Bearer access-2') return jsonResponse({ detail: 'expired' }, 401)
    if (headers.Authorization === 'Bearer access-3') return jsonResponse({ ok: true, step: 2 })
  }
  if (url === '/api/expired') {
    assert.equal(init.credentials, 'include')
    return jsonResponse({ detail: 'unauthorized' }, 401)
  }
  if (url === '/api/idem') {
    idemAttempts += 1
    if (idemAttempts === 1) throw new TypeError('network down')
    return jsonResponse({ ok: true, attempt: idemAttempts })
  }
  return jsonResponse({ detail: 'unauthorized' }, 401)
}

const apiModuleUrl = pathToFileURL(
  fileURLToPath(srcUrl('lib/api.js')),
).href
const { ApiError, api, getAccessToken, refreshAccessToken, setSession } = await import(apiModuleUrl)

assert.equal(getAccessToken(), null)
setSession({ access_token: 'access-1', refresh_token: 'must-be-ignored' })
assert.equal(getAccessToken(), 'access-1')
assert.equal(typeof refreshAccessToken, 'function')

const first = await api('/first')
assert.equal(first.ok, true)
assert.equal(first.step, 1)
assert.equal(getAccessToken(), 'access-2')

const second = await api('/second')
assert.equal(second.ok, true)
assert.equal(second.step, 2)
assert.equal(getAccessToken(), 'access-3')

assert.equal(refreshCount, 2)
const refreshCalls = calls.filter((call) => call.url.endsWith('/auth/refresh'))
assert.equal(refreshCalls.length, 2)
assert.ok(refreshCalls.every((call) => call.auth === null))
assert.ok(refreshCalls.every((call) => call.hasBody === false && call.credentials === 'include'))
assert.ok(calls.every((call) => call.credentials === 'include'))
assert.equal(events.length, 0)

// Without a readable CSRF cookie, refresh must not be attempted and the session is cleared.
cookieJar = ''
const expired = await api('/expired').then(
  () => null,
  (error) => error,
)
assert.ok(expired instanceof ApiError)
assert.equal(expired.status, 401)
assert.equal(getAccessToken(), null)
assert.equal(refreshCount, 2)
assert.deepEqual(events, ['pn:auth-expired'])

// The access token is accepted only from the response body; refresh is cookie + CSRF header.
assert.equal(storageCalls.length, 0, `unexpected Web Storage access: ${JSON.stringify(storageCalls)}`)

// Idempotency keys are generated once per body, reused after a network failure and cleared on a reply.
const firstIdem = await api('/idem', {
  method: 'POST',
  body: { item: 'first' },
  idempotency: true,
}).then(
  () => null,
  (error) => error,
)
assert.ok(firstIdem instanceof TypeError)
const retried = await api('/idem', {
  method: 'POST',
  body: { item: 'first' },
  idempotency: true,
})
assert.equal(retried.ok, true)
assert.equal(retried.attempt, 2)
const changed = await api('/idem', {
  method: 'POST',
  body: { item: 'second' },
  idempotency: true,
})
assert.equal(changed.ok, true)
const idemCalls = calls.filter((call) => call.url === '/api/idem')
assert.equal(idemCalls.length, 3)
assert.ok(idemCalls.every((call) => call.idempotency))
assert.equal(idemCalls[0].idempotency, idemCalls[1].idempotency)
assert.notEqual(idemCalls[2].idempotency, idemCalls[0].idempotency)
assert.equal(idemCalls[0].body, idemCalls[1].body)
assert.ok(storageCalls.length > 0)
assert.ok(
  storageCalls.every(([name, , key]) => name === 'sessionStorage' && String(key).startsWith('pn_idempotency_')),
  `unexpected Web Storage access: ${JSON.stringify(storageCalls)}`,
)
assert.equal(await globalThis.sessionStorage.getItem('pn_idempotency_POST:/idem'), null)

const files = {
  api: await readFile(srcUrl('lib/api.js'), 'utf8'),
  authContext: await readFile(srcUrl('context/AuthContext.jsx'), 'utf8'),
  authPage: await readFile(srcUrl('pages/AuthPage.jsx'), 'utf8'),
}
assert.ok(!files.api.includes('localStorage'))
const sessionStorageUses = files.api.split('\n').filter((line) => line.includes('sessionStorage'))
assert.ok(sessionStorageUses.length > 0)
assert.ok(sessionStorageUses.every((line) => line.includes('bucketKey')))
assert.ok(files.api.includes("IDEMPOTENCY_STORAGE_PREFIX = 'pn_idempotency_'"))
assert.ok(files.api.includes('X-CSRF-Token'))
assert.ok(files.api.includes("credentials: 'include'"))
assert.ok(!files.api.includes('pn_access'))
assert.ok(!files.api.includes('pn_refresh'))
assert.ok(!files.authContext.includes('localStorage'))
assert.ok(!files.authContext.includes('sessionStorage'))
assert.ok(files.authContext.includes('refreshAccessToken'))
assert.ok(files.authContext.includes('getCsrfToken'))
assert.ok(!files.authPage.includes('DEMO_ACCOUNTS'))
assert.ok(!files.authPage.includes('Demo123!'))
assert.ok(!files.authPage.includes('Admin123!'))
assert.ok(!files.authPage.includes('reset_token'))

console.log('PASS cookie+memory auth refresh, CSRF rotation and no-token-storage checks')
