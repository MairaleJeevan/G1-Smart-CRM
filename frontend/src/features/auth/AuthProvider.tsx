import { useCallback, useEffect, useMemo, useSyncExternalStore, type ReactNode } from 'react'

import { env, type AuthMode } from '@/config/env'

import { authApi, type AuthApi } from './api'
import { AuthContext, type AuthContextValue } from './auth-context'
import { sessionStore, type SessionStore } from './session-store'

/** Refresh this long before the access token expires (AUTH-06, 15-minute tokens). */
export const REFRESH_MARGIN_SECONDS = 60

interface AuthProviderProps {
  readonly children: ReactNode
  readonly mode?: AuthMode
  readonly store?: SessionStore
  readonly api?: AuthApi
}

/**
 * The session for the whole app. In `session` mode it restores the session from the
 * refresh cookie at start-up and rotates the access token before it expires. Several tabs
 * refreshing at once is LLD OQ3-11 (open): each tab refreshes on its own for now.
 */
export function AuthProvider({
  children,
  mode = env.authMode,
  store = sessionStore,
  api = authApi,
}: AuthProviderProps) {
  const subscribe = useCallback((listener: () => void) => store.subscribe(listener), [store])
  const getState = useCallback(() => store.getState(), [store])
  const session = useSyncExternalStore(subscribe, getState)

  useEffect(() => {
    if (mode === 'session' && store.getState().status === 'unknown') void api.restore()
  }, [mode, store, api])

  useEffect(() => {
    if (mode !== 'session' || session.status !== 'authenticated') return undefined
    let timer: ReturnType<typeof setTimeout> | undefined
    const schedule = (seconds: number) => {
      timer = setTimeout(
        () => {
          api.refresh().then(schedule, () => {
            store.expired()
          })
        },
        Math.max(seconds - REFRESH_MARGIN_SECONDS, 5) * 1000,
      )
    }
    schedule(900)
    return () => {
      clearTimeout(timer)
    }
  }, [mode, session.status, store, api])

  const value = useMemo<AuthContextValue>(
    () => ({ mode, session, store, api }),
    [mode, session, store, api],
  )
  return <AuthContext value={value}>{children}</AuthContext>
}
