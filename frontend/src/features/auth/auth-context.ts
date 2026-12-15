import { createContext, useContext } from 'react'

import { env, type AuthMode } from '@/config/env'

import type { AuthApi } from './api'
import type { Grants, Permission } from './permissions'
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

/** The session, or `null` outside a provider (isolated component tests). */
export function useOptionalSession(): SessionState | null {
  return useContext(AuthContext)?.session ?? null
}

/**
 * What the signed-in user may see (LLD 7.9.2). `'all'` in demo mode, where every request
 * acts as the demo Org Admin. Outside a provider (isolated component tests) the build's
 * mode decides.
 */
export function useGrants(): Grants | 'all' {
  const value = useContext(AuthContext)
  const mode = value?.mode ?? env.authMode
  if (mode === 'demo') return 'all'
  const user = value?.session.status === 'authenticated' ? value.session.user : null
  return {
    permissions: new Set(user?.permissions ?? []),
    aiEnabled: value?.session.organization?.ai_enabled ?? null,
  }
}

/** UI-01: hide an action the user's permissions do not allow. */
export function useCan(permission: Permission): boolean {
  const grants = useGrants()
  return grants === 'all' || grants.permissions.has(permission)
}

/** An AI control: the organization's AI switch is on and the permission is held (ORG-09). */
export function useCanUseAi(permission: Permission): boolean {
  const grants = useGrants()
  return grants === 'all' || (grants.aiEnabled === true && grants.permissions.has(permission))
}
