import { useState, type SyntheticEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Field, FormAlert } from '@/features/crm/ui/form'
import { ApiError } from '@/lib/api/errors'

import { useAuth } from '../auth-context'
import { returnPath, SIGN_OUT_PATH } from '../return-path'
import { emailSchema } from '../schemas'
import { AuthLayout } from './AuthLayout'
import { authErrorMessage } from './messages'

/** AUTH-API-04. An organization user lands on the page they asked for. */
export function LoginPage() {
  const { api, mode, session } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [errors, setErrors] = useState<{ email?: string; password?: string }>({})
  const [failure, setFailure] = useState<string | null>(null)
  const [unverified, setUnverified] = useState(false)
  const [busy, setBusy] = useState(false)

  async function submit(event: SyntheticEvent) {
    event.preventDefault()
    const parsedEmail = emailSchema.safeParse(email)
    const next: { email?: string; password?: string } = {}
    if (!parsedEmail.success)
      next.email = parsedEmail.error.issues[0]?.message ?? 'Enter a valid email address.'
    if (!password) next.password = 'Enter your password.'
    else if (password.length > 256) next.password = 'Use at most 256 characters.'
    setErrors(next)
    if (next.email ?? next.password) return
    setBusy(true)
    setFailure(null)
    setUnverified(false)
    try {
      const result = await api.login(parsedEmail.data ?? email, password)
      if ('mfa_required' in result) {
        setFailure(
          'Super Admin accounts sign in through the platform console, which is not part of this app.',
        )
        return
      }
      await navigate(returnPath(location.state), { replace: true })
    } catch (error) {
      setFailure(authErrorMessage(error))
      setUnverified(error instanceof ApiError && error.code === 'email_not_verified')
    } finally {
      setBusy(false)
      setPassword('')
    }
  }

  // Nobody signs in here while the previous session may still be open on the server.
  if (session.status === 'signing-out' || session.status === 'signout-unconfirmed') {
    return <Navigate to={SIGN_OUT_PATH} replace />
  }

  return (
    <AuthLayout title="Sign in" description="Use the email address and password of your account.">
      {failure ? (
        <FormAlert>
          {failure}
          {unverified ? (
            <>
              {' '}
              <Link className="font-medium underline" to="/verify-email">
                Send a new link
              </Link>
            </>
          ) : null}
        </FormAlert>
      ) : null}
      <form noValidate className="space-y-4" onSubmit={(e) => void submit(e)}>
        <Field label="Email address" required error={errors.email}>
          {(props) => (
            <Input
              {...props}
              type="email"
              autoComplete="username"
              value={email}
              onChange={(e) => {
                setEmail(e.target.value)
              }}
            />
          )}
        </Field>
        <Field label="Password" required error={errors.password}>
          {(props) => (
            <Input
              {...props}
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => {
                setPassword(e.target.value)
              }}
            />
          )}
        </Field>
        <Button type="submit" className="w-full" disabled={busy || mode === 'demo'}>
          {busy ? 'Signing in…' : 'Sign in'}
        </Button>
      </form>
      <div className="space-y-2 text-center text-sm">
        <p>
          <Link className="font-medium text-primary hover:underline" to="/forgot-password">
            Forgot your password?
          </Link>
        </p>
        <p className="text-muted-foreground">
          New to G1 Smart CRM?{' '}
          <Link className="font-medium text-primary hover:underline" to="/signup">
            Create an organization
          </Link>
        </p>
      </div>
    </AuthLayout>
  )
}
