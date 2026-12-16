import { useQueryClient } from '@tanstack/react-query'
import {
  useCallback,
  useEffect,
  useMemo,
  useState,
  useSyncExternalStore,
  type ReactNode,
} from 'react'
import { useLocation, useNavigate } from 'react-router'

import { env, type AuthMode } from '@/config/env'

import { authApi, REFRESH_MARGIN_SECONDS, type AuthApi } from './api'
import { AuthContext, type AuthContextValue } from './auth-context'
import { SIGN_OUT_PATH } from './return-path'
import { sessionStore, type SessionStore } from './session-store'

interface AuthProviderProps {
  readonly children: ReactNode
  readonly mode?: AuthMode
  readonly store?: SessionStore
  readonly api?: AuthApi
}

/**
 * The session for the whole app. In `session` mode it:
 * - restores the session from the refresh cookie at start-up, except on `/sign-out`: the
 *   user asked to leave that session, and the server may still accept its cookie;
 * - rotates the access token shortly before it expires (single flight, Web Lock; a token
 *   another tab already shared is used instead, LLD 7.8.3);
 * - clears this tab's query cache as soon as its user is gone or replaced: sign-out here or
 *   in another tab, an expired session, or a change of principal (LLD 7.8.7).
 */
export function AuthProvider({
  children,
  mode = env.authMode,
  store = sessionStore,
  api = authApi,
}: AuthProviderProps) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  const [startedSigningOut] = useState(pathname === SIGN_OUT_PATH)
  const subscribe = useCallback((listener: () => void) => store.subscribe(listener), [store])
  const getState = useCallback(() => store.getState(), [store])
  const session = useSyncExternalStore(subscribe, getState)

  useEffect(() => {
    if (mode !== 'session' || store.getState().status !== 'unknown') return
    if (startedSigningOut) store.signOutUnconfirmed()
    else void api.restore()
  }, [mode, store, api, startedSigningOut])

  useEffect(() => {
    if (mode !== 'session') return undefined
    let cachedFor = store.getState().user?.id ?? null
    return store.subscribe((state) => {
      const userId = state.user?.id ?? null
      const previous = cachedFor
      cachedFor = userId
      if (previous === null || previous === userId) return
      // Nothing of the previous user may stay in memory or be shown to the next one.
      void queryClient.cancelQueries()
      queryClient.clear()
    })
  }, [mode, store, queryClient])

  useEffect(() => {
    if (mode !== 'session') return undefined
    const stopListening = api.listen()
    const stopEvents = api.onSessionEvent((event) => {
      if (event.type === 'switched' && event.principalChanged) {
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
  }, [mode, api, navigate])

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
