import { Info } from 'lucide-react'
import { useState, type SyntheticEvent } from 'react'

import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { Button } from '@/components/ui/button'
import { Card, CardBody, CardHeader } from '@/components/ui/card'
import { FormAlert } from '@/features/crm/ui/form'

import { useAuth } from '../auth-context'
import {
  emailSchema,
  fullNameSchema,
  passwordSchema,
  timeZoneSchema,
  type MeView,
} from '../schemas'
import { TextField, TimeZoneField } from './fields'
import { authErrorMessage, currentPasswordError, fieldError } from './messages'

/**
 * `/profile` (FRD AUTH-11, AUTH-13; LLD 3.8.2): the signed-in user's name, time zone,
 * password and login email. Every user may use it, Viewers included.
 */
export function ProfilePage() {
  const { mode, session } = useAuth()
  const user = session.user
  return (
    <PageContainer className="max-w-3xl">
      <PageHeader title="Your profile" description="Your name, time zone, password and email." />
      {mode === 'demo' || !user ? (
        <div
          role="note"
          className="flex items-start gap-3 rounded-xl border border-border bg-card p-4 text-sm text-muted-foreground shadow-surface"
        >
          <Info aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-primary" />
          <p>
            The demo has no sign-in, so there is no profile to edit. The profile is available when
            the app runs with real accounts.
          </p>
        </div>
      ) : (
        <div className="space-y-6">
          <ProfileForm key={user.id} user={user} />
          <PasswordForm />
          <EmailForm currentEmail={user.email} />
        </div>
      )}
    </PageContainer>
  )
}

/** ME-API-02: only the fields that changed are sent. */
function ProfileForm({ user }: { readonly user: MeView }) {
  const { api } = useAuth()
  const [name, setName] = useState(user.full_name)
  const [timezone, setTimezone] = useState(user.timezone)
  const [errors, setErrors] = useState<{ name?: string; timezone?: string }>({})
  const [failure, setFailure] = useState<unknown>(null)
  const [saved, setSaved] = useState(false)
  const [busy, setBusy] = useState(false)

  async function submit(event: SyntheticEvent) {
    event.preventDefault()
    const parsedName = fullNameSchema.safeParse(name)
    const parsedZone = timeZoneSchema.safeParse(timezone)
    const next: { name?: string; timezone?: string } = {}
    if (!parsedName.success) next.name = parsedName.error.issues[0]?.message ?? 'Enter your name.'
    if (!parsedZone.success)
      next.timezone = parsedZone.error.issues[0]?.message ?? 'Choose a time zone.'
    setErrors(next)
    setSaved(false)
    if (!parsedName.success || !parsedZone.success) return
    const changes = {
      ...(parsedName.data !== user.full_name ? { full_name: parsedName.data } : {}),
      ...(parsedZone.data !== user.timezone ? { timezone: parsedZone.data } : {}),
    }
    if (Object.keys(changes).length === 0) {
      setSaved(true)
      return
    }
    setBusy(true)
    setFailure(null)
    try {
      await api.updateProfile(changes)
      setSaved(true)
    } catch (e) {
      setFailure(e)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card aria-labelledby="profile-details">
      <CardHeader id="profile-details" title="Details" />
      <CardBody>
        <form noValidate className="space-y-4" onSubmit={(e) => void submit(e)}>
          {failure ? <FormAlert>{authErrorMessage(failure)}</FormAlert> : null}
          <TextField
            label="Full name"
            required
            autoComplete="name"
            value={name}
            onValue={setName}
            error={errors.name ?? fieldError(failure, 'body.full_name')}
          />
          <TimeZoneField
            label="Time zone"
            value={timezone}
            onValue={setTimezone}
            error={errors.timezone ?? fieldError(failure, 'body.timezone')}
          />
          <div className="flex items-center gap-3">
            <Button type="submit" disabled={busy}>
              {busy ? 'Saving…' : 'Save details'}
            </Button>
            {saved ? (
              <p role="status" className="text-sm text-muted-foreground">
                Saved.
              </p>
            ) : null}
          </div>
        </form>
      </CardBody>
    </Card>
  )
}

/** ME-API-03: the user's other sessions end (AUTH-11). */
function PasswordForm() {
  const { api } = useAuth()
  const [current, setCurrent] = useState('')
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [errors, setErrors] = useState<{ current?: string; password?: string; confirm?: string }>(
    {},
  )
  const [failure, setFailure] = useState<unknown>(null)
  const [done, setDone] = useState(false)
  const [busy, setBusy] = useState(false)

  async function submit(event: SyntheticEvent) {
    event.preventDefault()
    const parsed = passwordSchema.safeParse(password)
    const next: { current?: string; password?: string; confirm?: string } = {}
    if (!current) next.current = 'Enter your current password.'
    if (!parsed.success) next.password = parsed.error.issues[0]?.message ?? 'Choose another one.'
    else if (password === current) next.password = 'Choose a password you are not using now.'
    if (confirm !== password) next.confirm = 'The passwords do not match.'
    setErrors(next)
    setDone(false)
    if (Object.keys(next).length > 0) return
    setBusy(true)
    setFailure(null)
    try {
      await api.changePassword(current, password)
      setDone(true)
    } catch (e) {
      setFailure(e)
    } finally {
      setBusy(false)
      setCurrent('')
      setPassword('')
      setConfirm('')
    }
  }

  const currentError = errors.current ?? currentPasswordError(failure)

  return (
    <Card aria-labelledby="profile-password">
      <CardHeader
        id="profile-password"
        title="Password"
        description="Changing it signs you out everywhere else."
      />
      <CardBody>
        <form noValidate className="space-y-4" onSubmit={(e) => void submit(e)}>
          {failure && !currentError ? <FormAlert>{authErrorMessage(failure)}</FormAlert> : null}
          <TextField
            label="Current password"
            required
            type="password"
            autoComplete="current-password"
            value={current}
            onValue={setCurrent}
            error={currentError}
          />
          <TextField
            label="New password"
            required
            type="password"
            autoComplete="new-password"
            hint="At least 10 characters, with a letter and a number."
            value={password}
            onValue={setPassword}
            error={errors.password ?? fieldError(failure, 'body.new_password')}
          />
          <TextField
            label="Repeat the new password"
            required
            type="password"
            autoComplete="new-password"
            value={confirm}
            onValue={setConfirm}
            error={errors.confirm}
          />
          <div className="flex items-center gap-3">
            <Button type="submit" disabled={busy}>
              {busy ? 'Saving…' : 'Change password'}
            </Button>
            {done ? (
              <p role="status" className="text-sm text-muted-foreground">
                Password changed. Your other sessions have ended.
              </p>
            ) : null}
          </div>
        </form>
      </CardBody>
    </Card>
  )
}

/** AUTH-API-11: the change takes effect when the new address is confirmed (AUTH-13). */
function EmailForm({ currentEmail }: { readonly currentEmail: string }) {
  const { api } = useAuth()
  const [current, setCurrent] = useState('')
  const [email, setEmail] = useState('')
  const [errors, setErrors] = useState<{ current?: string; email?: string }>({})
  const [failure, setFailure] = useState<unknown>(null)
  const [sent, setSent] = useState(false)
  const [busy, setBusy] = useState(false)

  async function submit(event: SyntheticEvent) {
    event.preventDefault()
    const parsed = emailSchema.safeParse(email)
    const next: { current?: string; email?: string } = {}
    if (!current) next.current = 'Enter your current password.'
    if (!parsed.success) next.email = parsed.error.issues[0]?.message ?? 'Enter an email address.'
    else if (parsed.data.toLowerCase() === currentEmail.toLowerCase())
      next.email = 'This is already your email address.'
    setErrors(next)
    setSent(false)
    if (!parsed.success || Object.keys(next).length > 0) return
    setBusy(true)
    setFailure(null)
    try {
      await api.requestEmailChange(current, parsed.data)
      setSent(true)
      setEmail('')
    } catch (e) {
      setFailure(e)
    } finally {
      setBusy(false)
      setCurrent('')
    }
  }

  const currentError = errors.current ?? currentPasswordError(failure)

  return (
    <Card aria-labelledby="profile-email">
      <CardHeader
        id="profile-email"
        title="Email address"
        description={`You sign in with ${currentEmail}. A new address takes effect once you confirm it from the link we send there.`}
      />
      <CardBody>
        {sent ? (
          <p role="status" className="mb-4 text-sm text-foreground">
            Check the new address for a confirmation link. Your current address stays in use until
            then.
          </p>
        ) : null}
        <form noValidate className="space-y-4" onSubmit={(e) => void submit(e)}>
          {failure && !currentError ? <FormAlert>{authErrorMessage(failure)}</FormAlert> : null}
          <TextField
            label="New email address"
            required
            type="email"
            autoComplete="email"
            value={email}
            onValue={setEmail}
            error={errors.email ?? fieldError(failure, 'body.new_email')}
          />
          <TextField
            label="Current password"
            required
            type="password"
            autoComplete="current-password"
            value={current}
            onValue={setCurrent}
            error={currentError}
          />
          <Button type="submit" disabled={busy}>
            {busy ? 'Sending…' : 'Change email'}
          </Button>
        </form>
      </CardBody>
    </Card>
  )
}
