import { useMemo, useState, type SyntheticEvent } from 'react'
import { Link, useLocation } from 'react-router'

import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Field, FormAlert } from '@/features/crm/ui/form'

import { tokenFromFragment } from '../api'
import { useAuth } from '../auth-context'
import { passwordSchema } from '../schemas'
import { AuthLayout } from './AuthLayout'
import { authErrorMessage, fieldError } from './messages'

/**
 * AUTH-API-09. The token arrives in the URL fragment (`#token=…`), which browsers never
 * send to a server (LLD 3.8.1); the page posts it in the body. Every session ends.
 */
export function ResetPasswordPage() {
  const { api, mode } = useAuth()
  const { hash } = useLocation()
  const token = useMemo(() => tokenFromFragment(hash), [hash])
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [errors, setErrors] = useState<{ password?: string; confirm?: string }>({})
  const [failure, setFailure] = useState<unknown>(null)
  const [done, setDone] = useState(false)
  const [busy, setBusy] = useState(false)

  async function submit(event: SyntheticEvent) {
    event.preventDefault()
    if (!token) return
    const parsed = passwordSchema.safeParse(password)
    const next: { password?: string; confirm?: string } = {}
    if (!parsed.success)
      next.password = parsed.error.issues[0]?.message ?? 'Choose another password.'
    if (confirm !== password) next.confirm = 'The passwords do not match.'
    setErrors(next)
    if (next.password ?? next.confirm) return
    setBusy(true)
    setFailure(null)
    try {
      await api.resetPassword(token, password)
      setDone(true)
    } catch (e) {
      setFailure(e)
    } finally {
      setBusy(false)
    }
  }

  if (!token) {
    return (
      <AuthLayout title="Choose a new password">
        <FormAlert>This reset link is incomplete or invalid. Ask for a new one.</FormAlert>
        <p className="text-center text-sm">
          <Link className="font-medium text-primary hover:underline" to="/forgot-password">
            Ask for a new link
          </Link>
        </p>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout
      title="Choose a new password"
      description="At least 10 characters, with a letter and a digit."
    >
      {done ? (
        <>
          <p role="status" className="text-sm text-foreground">
            Your password has been changed. Every session of your account has ended.
          </p>
          <Button asChild className="w-full">
            <Link to="/login">Sign in</Link>
          </Button>
        </>
      ) : (
        <>
          {failure ? <FormAlert>{authErrorMessage(failure)}</FormAlert> : null}
          <form noValidate className="space-y-4" onSubmit={(e) => void submit(e)}>
            <Field
              label="New password"
              required
              error={errors.password ?? fieldError(failure, 'body.new_password')}
            >
              {(props) => (
                <Input
                  {...props}
                  type="password"
                  autoComplete="new-password"
                  value={password}
                  onChange={(e) => {
                    setPassword(e.target.value)
                  }}
                />
              )}
            </Field>
            <Field label="Repeat the new password" required error={errors.confirm}>
              {(props) => (
                <Input
                  {...props}
                  type="password"
                  autoComplete="new-password"
                  value={confirm}
                  onChange={(e) => {
                    setConfirm(e.target.value)
                  }}
                />
              )}
            </Field>
            <Button type="submit" className="w-full" disabled={busy || mode === 'demo'}>
              {busy ? 'Saving…' : 'Set new password'}
            </Button>
          </form>
        </>
      )}
    </AuthLayout>
  )
}
