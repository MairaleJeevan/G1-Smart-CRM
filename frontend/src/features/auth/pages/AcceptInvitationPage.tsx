import { useState, type SyntheticEvent } from 'react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { FormAlert } from '@/features/crm/ui/form'

import { useAuth } from '../auth-context'
import { fullNameSchema, passwordSchema } from '../schemas'
import { useFragmentToken } from '../use-fragment-token'
import { AuthLayout } from './AuthLayout'
import { TextField } from './fields'
import { authErrorMessage, fieldError } from './messages'

interface Errors {
  name?: string
  password?: string
  confirm?: string
}

/**
 * `/accept-invitation#token=…` (AUTH-API-10, FRD AUTH-09): the invited user sets a name
 * and password, then signs in. An expired or cancelled invitation answers `invalid_token`.
 */
export function AcceptInvitationPage() {
  const { api, mode } = useAuth()
  const token = useFragmentToken()
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [errors, setErrors] = useState<Errors>({})
  const [failure, setFailure] = useState<unknown>(null)
  const [done, setDone] = useState(false)
  const [busy, setBusy] = useState(false)

  async function submit(event: SyntheticEvent) {
    event.preventDefault()
    if (!token) return
    const parsedName = fullNameSchema.safeParse(name)
    const parsedPassword = passwordSchema.safeParse(password)
    const next: Errors = {}
    if (!parsedName.success) next.name = parsedName.error.issues[0]?.message ?? 'Enter your name.'
    if (!parsedPassword.success)
      next.password = parsedPassword.error.issues[0]?.message ?? 'Choose another password.'
    if (confirm !== password) next.confirm = 'The passwords do not match.'
    setErrors(next)
    if (!parsedName.success || Object.keys(next).length > 0) return
    setBusy(true)
    setFailure(null)
    try {
      await api.acceptInvitation(token, parsedName.data, password)
      setDone(true)
    } catch (e) {
      setFailure(e)
    } finally {
      setBusy(false)
      setPassword('')
      setConfirm('')
    }
  }

  if (!token) {
    return (
      <AuthLayout title="Accept your invitation">
        <FormAlert>
          This invitation link is incomplete or invalid. Ask your organization admin to send it
          again.
        </FormAlert>
      </AuthLayout>
    )
  }
  if (done) {
    return (
      <AuthLayout title="Welcome">
        <p role="status" className="text-sm text-foreground">
          Your account is ready. Sign in with your email address and the new password.
        </p>
        <Button asChild className="w-full">
          <Link to="/login">Sign in</Link>
        </Button>
      </AuthLayout>
    )
  }
  return (
    <AuthLayout
      title="Accept your invitation"
      description="Set your name and a password to join your organization."
    >
      {failure ? <FormAlert>{authErrorMessage(failure)}</FormAlert> : null}
      <form noValidate className="space-y-4" onSubmit={(e) => void submit(e)}>
        <TextField
          label="Full name"
          required
          autoComplete="name"
          value={name}
          onValue={setName}
          error={errors.name ?? fieldError(failure, 'body.full_name')}
        />
        <TextField
          label="Password"
          required
          type="password"
          autoComplete="new-password"
          hint="At least 10 characters, with a letter and a number."
          value={password}
          onValue={setPassword}
          error={errors.password ?? fieldError(failure, 'body.password')}
        />
        <TextField
          label="Repeat the password"
          required
          type="password"
          autoComplete="new-password"
          value={confirm}
          onValue={setConfirm}
          error={errors.confirm}
        />
        <Button type="submit" className="w-full" disabled={busy || mode === 'demo'}>
          {busy ? 'Saving…' : 'Join organization'}
        </Button>
      </form>
    </AuthLayout>
  )
}
