import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import {
  api,
  clearSession,
  getCsrfToken,
  refreshAccessToken,
  setSession,
} from '../lib/api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let active = true

    const restoreSession = async () => {
      try {
        // Refresh cookie is HttpOnly; csrf_token is the non-HttpOnly double-submit cookie.
        if (!getCsrfToken()) {
          clearSession()
          if (active) setUser(null)
          return
        }
        const token = await refreshAccessToken()
        if (!token) {
          clearSession()
          if (active) setUser(null)
          return
        }
        const profile = await api('/auth/me', { skipAuthRefresh: true })
        if (active) setUser(profile)
      } catch {
        clearSession()
        if (active) setUser(null)
      } finally {
        if (active) setLoading(false)
      }
    }

    restoreSession()
    const onExpired = () => {
      clearSession()
      setUser(null)
      setLoading(false)
    }
    window.addEventListener('pn:auth-expired', onExpired)
    return () => {
      active = false
      window.removeEventListener('pn:auth-expired', onExpired)
    }
  }, [])

  const refreshUser = useCallback(async () => {
    try {
      const profile = await api('/auth/me')
      setUser(profile)
      return profile
    } catch {
      clearSession()
      setUser(null)
      return null
    }
  }, [])

  const login = useCallback(async (email, password) => {
    const data = await api('/auth/login', { method: 'POST', body: { email, password } })
    setSession(data)
    setUser(data.user)
    return data.user
  }, [])

  const register = useCallback(async (payload) => {
    const data = await api('/auth/register', { method: 'POST', body: payload, idempotency: true })
    setSession(data)
    setUser(data.user)
    return data.user
  }, [])

  const logout = useCallback(async () => {
    try {
      await api('/auth/logout', { method: 'POST', skipAuthRefresh: true })
    } catch {
      // ignore network/CSRF errors on logout; local state is still cleared
    }
    clearSession()
    setUser(null)
  }, [])

  const hasRole = useCallback(
    (...roles) => {
      if (!user?.role?.name) return false
      return roles.flat().includes(user.role.name)
    },
    [user],
  )

  const value = useMemo(
    () => ({ user, loading, login, register, logout, refreshUser, hasRole }),
    [user, loading, login, register, logout, refreshUser, hasRole],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth() {
  const context = useContext(AuthContext)
  if (!context) throw new Error('useAuth must be used within AuthProvider')
  return context
}
