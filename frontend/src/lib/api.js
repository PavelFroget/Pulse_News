const API_BASE = import.meta.env?.VITE_API_URL || '/api'
const AUTH_HEADER = import.meta.env?.VITE_AUTH_HEADER || 'Authorization'
const IDEMPOTENCY_STORAGE_PREFIX = 'pn_idempotency_'
const IDEMPOTENCY_TTL = 24 * 60 * 60 * 1000
const MAX_PENDING_IDEMPOTENCY = 10

let accessToken = null
let refreshInFlight = null

export class ApiError extends Error {
  constructor(message, status, payload) {
    super(message)
    this.status = status
    this.payload = payload
  }
}

export const getAccessToken = () => accessToken

export function setSession({ access_token } = {}) {
  accessToken = access_token || null
}

export function clearSession() {
  accessToken = null
}

export function getCsrfToken() {
  if (typeof document === 'undefined' || !document.cookie) return ''
  for (const part of document.cookie.split(';')) {
    const [name, ...rest] = part.trim().split('=')
    if (name === 'csrf_token') {
      try {
        return decodeURIComponent(rest.join('='))
      } catch {
        return rest.join('=')
      }
    }
  }
  return ''
}

export function refreshAccessToken() {
  const csrfToken = getCsrfToken()
  if (!csrfToken) return Promise.resolve(null)
  if (!refreshInFlight) {
    refreshInFlight = fetch(`${API_BASE}/auth/refresh`, {
      method: 'POST',
      credentials: 'include',
      headers: { 'X-CSRF-Token': csrfToken },
    })
      .then(async (res) => {
        if (!res.ok) return null
        const data = await res.json()
        if (data?.access_token) {
          accessToken = data.access_token
          return accessToken
        }
        return null
      })
      .catch(() => null)
      .finally(() => {
        refreshInFlight = null
      })
  }
  return refreshInFlight
}

function buildHeaders(extra = {}) {
  const headers = { ...extra }
  const token = getAccessToken()
  if (token) headers[AUTH_HEADER] = `Bearer ${token}`
  const csrfToken = getCsrfToken()
  if (csrfToken) headers['X-CSRF-Token'] = csrfToken
  return headers
}

async function parseError(res) {
  let payload = null
  try {
    payload = await res.json()
  } catch {
    payload = null
  }
  let message = 'Не удалось выполнить запрос'
  if (payload?.detail) {
    if (Array.isArray(payload.detail)) {
      message = payload.detail.map((item) => item.msg || item.message || String(item)).join('; ')
    } else {
      message = payload.detail
    }
  } else if (payload?.message) {
    message = payload.message
  } else if (res.status === 401) {
    message = 'Требуется авторизация'
  } else if (res.status === 403) {
    message = 'Недостаточно прав'
  }
  return new ApiError(message, res.status, payload)
}

function createIdempotencyKey() {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID()
  }
  const bytes = new Uint8Array(16)
  if (typeof crypto !== 'undefined' && typeof crypto.getRandomValues === 'function') {
    crypto.getRandomValues(bytes)
  } else {
    for (let i = 0; i < bytes.length; i += 1) bytes[i] = Math.floor(Math.random() * 256)
  }
  bytes[6] = (bytes[6] & 0x0f) | 0x40
  bytes[8] = (bytes[8] & 0x3f) | 0x80
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('')
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
}

function fnv1a(value) {
  let hash = 0x811c9dc5
  for (let i = 0; i < value.length; i += 1) {
    hash ^= value.charCodeAt(i)
    hash = Math.imul(hash, 0x01000193)
  }
  return (hash >>> 0).toString(16).padStart(8, '0')
}

async function fingerprintBody(serialized) {
  if (typeof crypto !== 'undefined' && crypto.subtle && typeof TextEncoder !== 'undefined') {
    try {
      const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(serialized))
      return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, '0')).join('')
    } catch {
      // Fall back to a non-cryptographic fingerprint when SubtleCrypto is unavailable.
    }
  }
  return `${serialized.length}:${fnv1a(serialized)}`
}

const memoryIdempotency = new Map()

function idempotencyBucketKey(method, path) {
  return `${IDEMPOTENCY_STORAGE_PREFIX}${method}:${path}`
}

function readPendingAttempts(bucketKey) {
  let attempts
  try {
    const raw = sessionStorage.getItem(bucketKey)
    attempts = raw ? JSON.parse(raw) : []
  } catch {
    attempts = memoryIdempotency.get(bucketKey) || []
  }
  if (!Array.isArray(attempts)) attempts = []
  const now = Date.now()
  const fresh = attempts.filter(
    (item) =>
      item &&
      typeof item.key === 'string' &&
      typeof item.bodyHash === 'string' &&
      typeof item.createdAt === 'number' &&
      now - item.createdAt <= IDEMPOTENCY_TTL,
  )
  memoryIdempotency.set(bucketKey, fresh)
  return fresh
}

function writePendingAttempts(bucketKey, attempts) {
  memoryIdempotency.set(bucketKey, attempts)
  try {
    if (attempts.length) sessionStorage.setItem(bucketKey, JSON.stringify(attempts))
    else sessionStorage.removeItem(bucketKey)
  } catch {
    // The in-memory copy still protects retries within the current page.
  }
}

function getOrCreateIdempotencyAttempt(method, path, bodyHash) {
  const bucketKey = idempotencyBucketKey(method, path)
  const attempts = readPendingAttempts(bucketKey)
  const existing = attempts.find((item) => item.bodyHash === bodyHash)
  if (existing) return { bucketKey, key: existing.key }

  const attempt = { key: createIdempotencyKey(), bodyHash, createdAt: Date.now() }
  writePendingAttempts(bucketKey, [...attempts, attempt].slice(-MAX_PENDING_IDEMPOTENCY))
  return { bucketKey, key: attempt.key }
}

function forgetIdempotencyAttempt(bucketKey, key) {
  if (!bucketKey || !key) return
  const attempts = readPendingAttempts(bucketKey).filter((item) => item.key !== key)
  writePendingAttempts(bucketKey, attempts)
}

/**
 * Shared API client. Pass `idempotency: true` for mutating POST requests that
 * accept an Idempotency-Key: the UUID is generated once per request body and
 * reused after a network error or timeout, while a different body gets a new key.
 */
export async function api(
  path,
  { method = 'GET', body, headers = {}, signal, skipAuthRefresh = false, idempotency = false } = {},
) {
  const requestHeaders = { ...headers }
  const serializedBody = body === undefined ? undefined : JSON.stringify(body)
  let attempt = null

  if (idempotency && serializedBody !== undefined && !requestHeaders['Idempotency-Key']) {
    const bodyHash = await fingerprintBody(serializedBody)
    attempt = getOrCreateIdempotencyAttempt(String(method).toUpperCase(), path, bodyHash)
    requestHeaders['Idempotency-Key'] = attempt.key
  }

  const buildInit = (extraHeaders = requestHeaders) => {
    const init = {
      method,
      credentials: 'include',
      headers: buildHeaders(extraHeaders),
      signal,
    }
    if (serializedBody !== undefined) {
      init.headers['Content-Type'] = 'application/json'
      init.body = serializedBody
    }
    return init
  }

  let res = await fetch(`${API_BASE}${path}`, buildInit())
  const noRefresh = skipAuthRefresh || ['/auth/login', '/auth/register', '/auth/refresh'].includes(path)

  if (res.status === 401 && !noRefresh) {
    if (getCsrfToken()) {
      const newToken = await refreshAccessToken()
      if (newToken) {
        res = await fetch(`${API_BASE}${path}`, buildInit())
      } else {
        clearSession()
        if (typeof window !== 'undefined') {
          window.dispatchEvent(new Event('pn:auth-expired'))
        }
      }
    } else {
      clearSession()
      if (typeof window !== 'undefined') {
        window.dispatchEvent(new Event('pn:auth-expired'))
      }
    }
  }

  // A response (successful or not) finishes the attempt. Only a missing
  // response (network error/timeout) keeps the key for the next retry.
  if (attempt) forgetIdempotencyAttempt(attempt.bucketKey, attempt.key)

  if (!res.ok) throw await parseError(res)
  if (res.status === 204) return null
  return res.json()
}

export async function downloadFile(path, filename) {
  let res = await fetch(`${API_BASE}${path}`, {
    credentials: 'include',
    headers: buildHeaders(),
  })
  if (res.status === 401 && getCsrfToken()) {
    const newToken = await refreshAccessToken()
    if (newToken) {
      res = await fetch(`${API_BASE}${path}`, {
        credentials: 'include',
        headers: buildHeaders(),
      })
    }
  }
  if (!res.ok) throw await parseError(res)
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

export function formatDate(value, withTime = true) {
  if (!value) return ''
  const date = new Date(value.endsWith?.('Z') ? value : `${value}Z`)
  if (Number.isNaN(date.getTime())) return ''
  return new Intl.DateTimeFormat('ru-RU', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    ...(withTime ? { hour: '2-digit', minute: '2-digit' } : {}),
  }).format(date)
}

export function timeAgo(value) {
  if (!value) return ''
  const date = new Date(value.endsWith?.('Z') ? value : `${value}Z`)
  if (Number.isNaN(date.getTime())) return ''
  const diff = Math.max(0, Date.now() - date.getTime())
  const minutes = Math.floor(diff / 60000)
  if (minutes < 1) return 'только что'
  if (minutes < 60) return `${minutes} мин назад`
  const hours = Math.floor(minutes / 60)
  if (hours < 24) return `${hours} ч назад`
  const days = Math.floor(hours / 24)
  if (days < 7) return `${days} дн назад`
  return formatDate(value, false)
}

export function plural(n, one, few, many) {
  const mod10 = n % 10
  const mod100 = n % 100
  if (mod10 === 1 && mod100 !== 11) return one
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 10 || mod100 >= 20)) return few
  return many
}
