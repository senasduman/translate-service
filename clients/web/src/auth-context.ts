import { createContext, useContext } from 'react'

import type { User } from './api'

export type AuthStatus = 'checking' | 'anonymous' | 'authenticated'

export interface AuthContextValue {
  status: AuthStatus
  user: User | null
  sessionNotice: string | null
  login: (username: string, password: string) => Promise<void>
  register: (
    username: string,
    password: string,
    turnstileToken: string,
  ) => Promise<void>
  logout: () => Promise<void>
  clearSessionNotice: () => void
}

export const AuthContext = createContext<AuthContextValue | null>(null)

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext)
  if (context === null) {
    throw new Error('useAuth must be used inside AuthProvider')
  }
  return context
}
