const API_BASE = import.meta.env.VITE_API_URL || '/api'
const AUTH_HEADER = import.meta.env.VITE_AUTH_HEADER || 'Authorization'
const ACCESS_KEY = 'pn_access'
const REFRESH_KEY = 'pn_refresh'
const USER_KEY = 'pn_user'

export class ApiError extends Error {
  constructor(message, status, payload) {
    super(message)
    this.status = status
    this.payload = payload
  }
}

export const getAccessToken = () => localStorage.getItem(ACCESS_KEY)
export const getRefreshToken = () => localStorage.getItem(REFRESH_KEY)
export const getStoredUser = () => {
  try {
    return JSON.parse(localStorage.getItem(USER_KEY) || 'null')
  } catch {
    return null
  }
}

export function setSession({ access_token, refresh_token, user }) {
  if (access_token) localStorage.setItem(ACCESS_KEY, access_token)
  if (refresh_token) localStorage.setItem(REFRESH_KEY, refresh_token)
  if (user) localStorage.setItem(USER_KEY, JSON.stringify(user))
}

export function clearSession() {
  localStorage.removeItem(ACCESS_KEY)
  localStorage.removeItem(REFRESH_KEY)
  localStorage.removeItem(USER_KEY)
}

let refreshInFlight = null

async function refreshAccessToken() {
  const refreshToken = getRefreshToken()
  if (!refreshToken) return null
  if (!refreshInFlight) {
    refreshInFlight = fetch(`${API_BASE}/auth/refresh`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh_token: refreshToken }),
    })
      .then(async (res) => {
        if (!res.ok) return null
        const data = await res.json()
        if (data.access_token) setSession(data)
        return data.access_token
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

export async function api(path, { method = 'GET', body, headers = {}, signal } = {}) {
  const init = {
    method,
    headers: buildHeaders({ ...headers }),
    signal,
  }
  if (body !== undefined) {
    init.headers['Content-Type'] = 'application/json'
    init.body = JSON.stringify(body)
  }

  let res = await fetch(`${API_BASE}${path}`, init)

  if (res.status === 401 && getRefreshToken() && !path.startsWith('/auth/login')) {
    const newToken = await refreshAccessToken()
    if (newToken) {
      init.headers[AUTH_HEADER] = `Bearer ${newToken}`
      res = await fetch(`${API_BASE}${path}`, init)
    } else {
      clearSession()
      window.dispatchEvent(new Event('pn:auth-expired'))
    }
  }

  if (!res.ok) throw await parseError(res)
  if (res.status === 204) return null
  return res.json()
}

export async function downloadFile(path, filename) {
  const res = await fetch(`${API_BASE}${path}`, { headers: buildHeaders() })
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
