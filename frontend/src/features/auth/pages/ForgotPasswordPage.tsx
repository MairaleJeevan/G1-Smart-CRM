import { useState, type SyntheticEvent } from 'react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Field, FormAlert } from '@/features/crm/ui/form'

import { useAuth } from '../auth-context'
import { CAPTCHA_UNAVAILABLE, captchaProvider, type CaptchaProvider } from '../captcha'
import { emailSchema } from '../schemas'
import { AuthLayout } from './AuthLayout'
import { authErrorMessage } from './messages'

/**
 * AUTH-API-08. The answer never says whether the account exists (AUTH-08), so the page
 * shows the same confirmation in every case.
 */
export function ForgotPasswordPage({
  captcha = captchaProvider,
}: {
  readonly captcha?: CaptchaProvider | null
}) {
  const { api, mode } = useAuth()
  const [email, setEmail] = useState('')
  const [error, setError] = useState<string>()
  const [failure, setFailure] = useState<string | null>(null)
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
      await api.forgotPassword(parsed.data, await captcha.token('forgot_password'))
      setSent(true)
    } catch (e) {
      setFailure(authErrorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthLayout
      title="Reset your password"
      description="We will email you a link to choose a new password."
    >
      {sent ? (
        <p role="status" className="text-sm text-foreground">
          If an account exists for that address, a reset link is on its way. The link works once.
        </p>
      ) : (
        <>
          {failure ? <FormAlert>{failure}</FormAlert> : null}
          {captcha ? null : (
            <p role="note" className="text-sm text-muted-foreground">
              {CAPTCHA_UNAVAILABLE}
            </p>
          )}
          <form noValidate className="space-y-4" onSubmit={(e) => void submit(e)}>
            <Field label="Email address" required error={error}>
              {(props) => (
                <Input
                  {...props}
                  type="email"
                  autoComplete="email"
                  value={email}
                  onChange={(e) => {
                    setEmail(e.target.value)
                  }}
                />
              )}
            </Field>
            <Button type="submit" className="w-full" disabled={busy || !captcha || mode === 'demo'}>
              {busy ? 'Sending…' : 'Send reset link'}
            </Button>
          </form>
        </>
      )}
      <p className="text-center text-sm">
        <Link className="font-medium text-primary hover:underline" to="/login">
          Back to sign in
        </Link>
      </p>
    </AuthLayout>
  )
}
