import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import {
  api,
  clearSession,
  getAccessToken,
  getStoredUser,
  setSession,
} from '../lib/api'

const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => getStoredUser())
  const [loading, setLoading] = useState(true)

  const refreshUser = useCallback(async () => {
    if (!getAccessToken()) {
      setUser(null)
      return null
    }
    try {
      const profile = await api('/auth/me')
      setUser(profile)
      localStorage.setItem('pn_user', JSON.stringify(profile))
      return profile
    } catch {
      clearSession()
      setUser(null)
      return null
    }
  }, [])

  useEffect(() => {
    refreshUser().finally(() => setLoading(false))
    const onExpired = () => setUser(null)
    window.addEventListener('pn:auth-expired', onExpired)
    return () => window.removeEventListener('pn:auth-expired', onExpired)
  }, [refreshUser])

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
      if (getAccessToken()) await api('/auth/logout', { method: 'POST' })
    } catch {
      // ignore network errors on logout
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