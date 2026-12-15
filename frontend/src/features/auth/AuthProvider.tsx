import { useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useSyncExternalStore, type ReactNode } from 'react'
import { useNavigate } from 'react-router'

import { env, type AuthMode } from '@/config/env'

import { authApi, REFRESH_MARGIN_SECONDS, type AuthApi } from './api'
import { AuthContext, type AuthContextValue } from './auth-context'
import { sessionStore, type SessionStore } from './session-store'

interface AuthProviderProps {
  readonly children: ReactNode
  readonly mode?: AuthMode
  readonly store?: SessionStore
  readonly api?: AuthApi
}

/**
 * The session for the whole app. In `session` mode it:
 * - restores the session from the refresh cookie at start-up;
 * - rotates the access token shortly before it expires (single flight, Web Lock; a token
 *   another tab already shared is used instead, LLD 7.8.3);
 * - follows other tabs (LLD 7.8.7): a sign-in or a change of principal clears this tab's
 *   query cache before the new principal is shown, and a sign-out ends the session here.
 */
export function AuthProvider({
  children,
  mode = env.authMode,
  store = sessionStore,
  api = authApi,
}: AuthProviderProps) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const subscribe = useCallback((listener: () => void) => store.subscribe(listener), [store])
  const getState = useCallback(() => store.getState(), [store])
  const session = useSyncExternalStore(subscribe, getState)

  useEffect(() => {
    if (mode === 'session' && store.getState().status === 'unknown') void api.restore()
  }, [mode, store, api])

  useEffect(() => {
    if (mode !== 'session') return undefined
    const stopListening = api.listen()
    const stopEvents = api.onSessionEvent((event) => {
      if (event.type === 'switching' || event.type === 'signed-out') {
        // Nothing of the previous session may be rendered with the next one's token.
        void queryClient.cancelQueries()
        queryClient.clear()
      } else if (event.principalChanged) {
        void navigate('/dashboard', { replace: true })
      }
    })
    const onPageShow = (event: PageTransitionEvent) => {
      if (event.persisted) api.resumed()
    }
    const onResume = () => {
      api.resumed()
    }
    // Permissions may change at any time (VIS-11); the menu follows on focus (LLD 7.9.2).
    const onFocus = () => {
      void api.reloadMe()
    }
    window.addEventListener('pageshow', onPageShow)
    window.addEventListener('focus', onFocus)
    document.addEventListener('resume', onResume)
    return () => {
      stopListening()
      stopEvents()
      window.removeEventListener('pageshow', onPageShow)
      window.removeEventListener('focus', onFocus)
      document.removeEventListener('resume', onResume)
    }
  }, [mode, api, queryClient, navigate])

  useEffect(() => {
    if (mode !== 'session' || session.status !== 'authenticated') return undefined
    let timer: ReturnType<typeof setTimeout> | undefined
    const schedule = (seconds: number) => {
      timer = setTimeout(
        () => {
          api.refresh('proactive').then(schedule, () => {
            // A change of principal already switched the tab; anything else ends it.
            if (store.getState().status === 'authenticated') store.expired()
          })
        },
        Math.max(seconds - REFRESH_MARGIN_SECONDS, 5) * 1000,
      )
    }
    schedule(api.secondsLeft())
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
