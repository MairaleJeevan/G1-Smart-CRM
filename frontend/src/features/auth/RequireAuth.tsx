import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'

import { LoadingRegion, Skeleton } from '@/features/demo/components'

import { useAuth } from './auth-context'

/**
 * Protects the workspace. Demo mode has no sign-in. In session mode: wait for the start-up
 * check, send an expired session to `/session-expired` and anyone else to `/login`, keeping
 * the page they asked for. The API still decides every access (the UI only follows it).
 */
export function RequireAuth({ children }: { readonly children: ReactNode }) {
  const { mode, session } = useAuth()
  const location = useLocation()
  if (mode === 'demo' || session.status === 'authenticated') return children
  if (session.status === 'unknown') {
    return (
      <div className="mx-auto max-w-md p-10">
        <LoadingRegion label="Checking your session…">
          <Skeleton className="h-10" />
        </LoadingRegion>
      </div>
    )
  }
  const from = `${location.pathname}${location.search}`
  const target = session.status === 'expired' ? '/session-expired' : '/login'
  return <Navigate to={target} replace state={{ from }} />
}
