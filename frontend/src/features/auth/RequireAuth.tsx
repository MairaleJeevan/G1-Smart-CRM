import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'

import { LoadingRegion, Skeleton } from '@/features/demo/components'

import { useAuth } from './auth-context'
import { SIGN_OUT_PATH } from './return-path'

/**
 * Protects the workspace. Demo mode has no sign-in. In session mode: wait for the start-up
 * check, send an expired session to `/session-expired`, an unfinished sign-out to
 * `/sign-out` and anyone else to `/login`, keeping the page they asked for. The API still decides every access (the UI only follows it).
 */
export function RequireAuth({ children }: { readonly children: ReactNode }) {
  const { mode, session } = useAuth()
  const location = useLocation()
  if (mode === 'demo' || session.status === 'authenticated') return children
  if (session.status === 'unknown' || session.status === 'switching') {
    // While switching (LLD 7.8.7), nothing from the previous session is rendered.
    const label =
      session.status === 'switching' ? 'Your session changed. Loading…' : 'Checking your session…'
    return (
      <div className="mx-auto max-w-md p-10">
        <LoadingRegion label={label}>
          <Skeleton className="h-10" />
        </LoadingRegion>
      </div>
    )
  }
  if (session.status === 'signing-out' || session.status === 'signout-unconfirmed') {
    return <Navigate to={SIGN_OUT_PATH} replace />
  }
  const from = `${location.pathname}${location.search}`
  const target = session.status === 'expired' ? '/session-expired' : '/login'
  return <Navigate to={target} replace state={{ from }} />
}
