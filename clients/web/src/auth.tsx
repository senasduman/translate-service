import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react'

import { api, describeApiError, type User } from './api'
import {
  AuthContext,
  type AuthContextValue,
  type AuthStatus,
} from './auth-context'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>('checking')
  const [user, setUser] = useState<User | null>(null)
  const [sessionNotice, setSessionNotice] = useState<string | null>(null)

  const expireSession = useCallback(() => {
    setUser(null)
    setStatus('anonymous')
    setSessionNotice('Your session expired. Sign in again to continue.')
  }, [])

  useEffect(() => {
    let active = true
    api.setSessionExpiredHandler(expireSession)

    void api
      .restoreSession()
      .then((restoredUser) => {
        if (!active) return
        if (restoredUser) {
          setUser(restoredUser)
          setStatus('authenticated')
        } else {
          setStatus('anonymous')
        }
      })
      .catch((error: unknown) => {
        if (!active) return
        setStatus('anonymous')
        setSessionNotice(describeApiError(error))
      })

    return () => {
      active = false
      api.setSessionExpiredHandler(null)
    }
  }, [expireSession])

  const login = useCallback(async (username: string, password: string) => {
    const loggedInUser = await api.login(username, password)
    setUser(loggedInUser)
    setStatus('authenticated')
    setSessionNotice(null)
  }, [])

  const register = useCallback(
    async (username: string, password: string, turnstileToken: string) => {
      const registeredUser = await api.register(
        username,
        password,
        turnstileToken,
      )
      setUser(registeredUser)
      setStatus('authenticated')
      setSessionNotice(null)
    },
    [],
  )

  const logout = useCallback(async () => {
    try {
      await api.logout()
    } catch (error) {
      setSessionNotice(
        `Signed out locally, but the server could not be reached: ${describeApiError(error)}`,
      )
    } finally {
      setUser(null)
      setStatus('anonymous')
    }
  }, [])

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user,
      sessionNotice,
      login,
      register,
      logout,
      clearSessionNotice: () => setSessionNotice(null),
    }),
    [status, user, sessionNotice, login, register, logout],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
