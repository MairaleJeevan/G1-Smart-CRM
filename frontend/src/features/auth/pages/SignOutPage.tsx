import { Navigate } from 'react-router'

import { Button } from '@/components/ui/button'
import { FormAlert } from '@/features/crm/ui/form'
import { LoadingRegion, Skeleton } from '@/features/demo/components'

import { useAuth } from '../auth-context'
import { AuthLayout } from './AuthLayout'

/**
 * Where a sign-out waits for the server (AUTH-API-07). The login page opens only when the
 * server has confirmed it: until then the refresh cookie, which this app cannot delete, may
 * still reopen the session. A reload stays here and does not restore that session; a retry
 * then first names the user it would sign out.
 */
export function SignOutPage() {
  const { mode, session, api } = useAuth()
  if (mode === 'demo' || session.status === 'authenticated') {
    return <Navigate to="/dashboard" replace />
  }
  if (session.status === 'anonymous' || session.status === 'expired') {
    return <Navigate to="/login" replace />
  }
  if (session.status !== 'signout-unconfirmed') {
    return (
      <AuthLayout title="Signing out">
        <LoadingRegion label="Signing out…">
          <Skeleton className="h-10" />
        </LoadingRegion>
      </AuthLayout>
    )
  }
  const found = session.confirmSignOut
  return (
    <AuthLayout title="Sign-out not confirmed">
      <FormAlert>
        {found
          ? `This browser is still signed in as ${found.full_name} (${found.email}).`
          : 'The server has not confirmed that you are signed out. This browser may still be able to reopen your session without a password.'}
      </FormAlert>
      <p className="text-sm text-muted-foreground">
        Your data is no longer shown in this tab. Check your connection and try again before you
        leave this device. If it keeps failing, clear the cookies of this site in your browser.
      </p>
      <Button className="w-full" onClick={() => void api.retryLogout()}>
        {found ? `Sign out ${found.full_name}` : 'Try again'}
      </Button>
    </AuthLayout>
  )
}
