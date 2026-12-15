import { useState, type SyntheticEvent } from 'react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { FormAlert } from '@/features/crm/ui/form'
import { LoadingRegion, Skeleton } from '@/features/demo/components'

import { useAuth } from '../auth-context'
import { CAPTCHA_UNAVAILABLE, captchaProvider, type CaptchaProvider } from '../captcha'
import { emailSchema } from '../schemas'
import { useFragmentToken } from '../use-fragment-token'
import { AuthLayout } from './AuthLayout'
import { TextField } from './fields'
import { authErrorMessage } from './messages'
import { useConsumeToken } from './use-consume-token'

/**
 * `/verify-email#token=…` (AUTH-API-02, FRD AUTH-02). Without a valid link, or when the
 * link has expired, the user can ask for a new one (AUTH-API-03), which needs a CAPTCHA.
 */
export function VerifyEmailPage({
  captcha = captchaProvider,
}: {
  readonly captcha?: CaptchaProvider | null
}) {
  const { api, mode } = useAuth()
  const token = useFragmentToken()
  const state = useConsumeToken(token, (t) => api.verifyEmail(t), mode === 'session')

  if (state.status === 'working' && mode === 'session') {
    return (
      <AuthLayout title="Verifying your email">
        <LoadingRegion label="Verifying your email address…">
          <Skeleton className="h-10" />
        </LoadingRegion>
      </AuthLayout>
    )
  }

  if (state.status === 'done') {
    return (
      <AuthLayout title="Email verified">
        <p role="status" className="text-sm text-foreground">
          Your email address is verified. You can sign in now.
        </p>
        <Button asChild className="w-full">
          <Link to="/login">Sign in</Link>
        </Button>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout
      title="Verify your email"
      description="Verification links work once, for 24 hours. Ask for a new one here."
    >
      {state.status === 'failed' ? <FormAlert>{authErrorMessage(state.error)}</FormAlert> : null}
      <ResendVerification captcha={captcha} />
    </AuthLayout>
  )
}

/** AUTH-API-03: the confirmation is the same whether or not the address has an account. */
function ResendVerification({ captcha }: { readonly captcha: CaptchaProvider | null }) {
  const { api, mode } = useAuth()
  const [email, setEmail] = useState('')
  const [error, setError] = useState<string>()
  const [failure, setFailure] = useState<unknown>(null)
  const [sent, setSent] = useState(false)
  const [busy, setBusy] = useState(false)

  async function submit(event: SyntheticEvent) {
    event.preventDefault()
    const parsed = emailSchema.safeParse(email)
    setError(parsed.success ? undefined : parsed.error.issues[0]?.message)
    if (!parsed.success || !captcha) return
    setBusy(true)
    setFailure(null)
    try {
      await api.resendVerification(parsed.data, await captcha.token('resend_verification'))
      setSent(true)
    } catch (e) {
      setFailure(e)
    } finally {
      setBusy(false)
    }
  }

  if (sent) {
    return (
      <p role="status" className="text-sm text-foreground">
        If that address belongs to an account that is not verified yet, a new link is on its way.
      </p>
    )
  }
  return (
    <>
      {failure ? <FormAlert>{authErrorMessage(failure)}</FormAlert> : null}
      {captcha ? null : (
        <p role="note" className="text-sm text-muted-foreground">
          {CAPTCHA_UNAVAILABLE}
        </p>
      )}
      <form noValidate className="space-y-4" onSubmit={(e) => void submit(e)}>
        <TextField
          label="Email address"
          required
          type="email"
          autoComplete="email"
          value={email}
          onValue={setEmail}
          error={error}
        />
        <Button type="submit" className="w-full" disabled={busy || !captcha || mode === 'demo'}>
          {busy ? 'Sending…' : 'Send a new link'}
        </Button>
      </form>
      <p className="text-center text-sm">
        <Link className="font-medium text-primary hover:underline" to="/login">
          Back to sign in
        </Link>
      </p>
    </>
  )
}
