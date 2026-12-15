import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { FormAlert } from '@/features/crm/ui/form'
import { LoadingRegion, Skeleton } from '@/features/demo/components'

import { useAuth } from '../auth-context'
import { useFragmentToken } from '../use-fragment-token'
import { AuthLayout } from './AuthLayout'
import { authErrorMessage } from './messages'
import { useConsumeToken } from './use-consume-token'

/**
 * `/confirm-email-change#token=…` (AUTH-API-12, FRD AUTH-13): the new address takes
 * effect and the old one is notified. 409 `conflict`: someone registered it meanwhile.
 */
export function ConfirmEmailChangePage() {
  const { api, mode } = useAuth()
  const token = useFragmentToken()
  const state = useConsumeToken(token, (t) => api.confirmEmailChange(t), mode === 'session')

  if (state.status === 'missing') {
    return (
      <AuthLayout title="Confirm your new email">
        <FormAlert>This confirmation link is incomplete or invalid.</FormAlert>
        <BackToSignIn />
      </AuthLayout>
    )
  }
  if (state.status === 'failed') {
    return (
      <AuthLayout title="Confirm your new email">
        <FormAlert>{authErrorMessage(state.error)}</FormAlert>
        <BackToSignIn />
      </AuthLayout>
    )
  }
  if (state.status === 'done') {
    return (
      <AuthLayout title="Email address changed">
        <p role="status" className="text-sm text-foreground">
          Your new email address is confirmed. Use it the next time you sign in.
        </p>
        <Button asChild className="w-full">
          <Link to="/dashboard">Continue</Link>
        </Button>
      </AuthLayout>
    )
  }
  return (
    <AuthLayout title="Confirm your new email">
      {mode === 'session' ? (
        <LoadingRegion label="Confirming your new email address…">
          <Skeleton className="h-10" />
        </LoadingRegion>
      ) : null}
    </AuthLayout>
  )
}

function BackToSignIn() {
  return (
    <p className="text-center text-sm">
      <Link className="font-medium text-primary hover:underline" to="/login">
        Back to sign in
      </Link>
    </p>
  )
}
