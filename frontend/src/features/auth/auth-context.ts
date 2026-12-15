import { createContext, useContext } from 'react'

import type { AuthMode } from '@/config/env'

import type { AuthApi } from './api'
import type { SessionState, SessionStore } from './session-store'

export interface AuthContextValue {
  readonly mode: AuthMode
  readonly session: SessionState
  readonly store: SessionStore
  readonly api: AuthApi
}

export const AuthContext = createContext<AuthContextValue | null>(null)

export function useAuth(): AuthContextValue {
  const value = useContext(AuthContext)
  if (!value) throw new Error('useAuth must be used inside AuthProvider')
  return value
}

/** UI-01: hide an action the user's permissions do not allow. Demo mode allows all. */
export function useCan(permission: string): boolean {
  const { mode, session } = useAuth()
  return mode === 'demo' || (session.user?.permissions.includes(permission) ?? false)
}
