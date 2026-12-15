import { useState, type SyntheticEvent } from 'react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { FormAlert, FormGrid, FormSection } from '@/features/crm/ui/form'

import { useAuth } from '../auth-context'
import { CAPTCHA_UNAVAILABLE, captchaProvider, type CaptchaProvider } from '../captcha'
import { signupAdminSchema, signupOrganizationSchema } from '../schemas'
import { AuthLayout } from './AuthLayout'
import { TextField, TimeZoneField } from './fields'
import { authErrorMessage, fieldError } from './messages'
import { browserTimeZone } from './time-zones'

type Values = Record<
  | 'name'
  | 'business_email'
  | 'contact_number'
  | 'default_country'
  | 'currency'
  | 'default_timezone'
  | 'full_name'
  | 'email'
  | 'password',
  string
>
type Errors = Partial<Record<keyof Values | 'confirm', string>>

/** The API's ERR-01 field path of each form field (`body.organization.name`, …). */
const ORGANIZATION_FIELDS = [
  'name',
  'business_email',
  'contact_number',
  'default_country',
  'currency',
  'default_timezone',
] as const
const ADMIN_FIELDS = ['full_name', 'email', 'password'] as const

/**
 * AUTH-API-01 (FRD AUTH-01): create an organization and its Org Admin. The answer is the
 * same whether or not the email is registered (AUTH-01a), so the page always shows the
 * same "check your email" screen. A CAPTCHA token is required (AUTH-01b); while no
 * provider is chosen (OQ7-1) the form cannot be sent.
 */
export function SignupPage({
  captcha = captchaProvider,
}: {
  readonly captcha?: CaptchaProvider | null
}) {
  const { api, mode } = useAuth()
  const [values, setValues] = useState<Values>({
    name: '',
    business_email: '',
    contact_number: '',
    default_country: '',
    currency: '',
    default_timezone: browserTimeZone(),
    full_name: '',
    email: '',
    password: '',
  })
  const [confirm, setConfirm] = useState('')
  const [errors, setErrors] = useState<Errors>({})
  const [failure, setFailure] = useState<unknown>(null)
  const [sent, setSent] = useState(false)
  const [busy, setBusy] = useState(false)

  const set = (name: keyof Values) => (value: string) => {
    setValues((current) => ({ ...current, [name]: value }))
  }
  const error = (name: keyof Values) => {
    const path = (ADMIN_FIELDS as readonly string[]).includes(name)
      ? `body.admin.${name}`
      : `body.organization.${name}`
    return errors[name] ?? fieldError(failure, path)
  }

  async function submit(event: SyntheticEvent) {
    event.preventDefault()
    const organization = signupOrganizationSchema.safeParse(
      Object.fromEntries(ORGANIZATION_FIELDS.map((name) => [name, values[name]])),
    )
    const admin = signupAdminSchema.safeParse(
      Object.fromEntries(ADMIN_FIELDS.map((name) => [name, values[name]])),
    )
    const next: Errors = {}
    for (const issue of [...(organization.error?.issues ?? []), ...(admin.error?.issues ?? [])]) {
      const name = issue.path[0] as keyof Values
      next[name] ??= issue.message
    }
    if (confirm !== values.password) next.confirm = 'The passwords do not match.'
    setErrors(next)
    if (!organization.success || !admin.success || next.confirm || !captcha) return
    setBusy(true)
    setFailure(null)
    try {
      await api.signup(organization.data, admin.data, await captcha.token('signup'))
      setSent(true)
    } catch (e) {
      setFailure(e)
    } finally {
      setBusy(false)
      setValues((current) => ({ ...current, password: '' }))
      setConfirm('')
    }
  }

  if (sent) {
    return (
      <AuthLayout title="Check your email">
        <p role="status" className="text-sm text-foreground">
          We have sent a verification link to the address you entered. It works once, for 24 hours.
          Verify your address, then sign in.
        </p>
        <p className="text-center text-sm">
          <Link className="font-medium text-primary hover:underline" to="/login">
            Back to sign in
          </Link>
        </p>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout
      title="Create your organization"
      description="You will be the Org Admin of the new organization."
      wide
    >
      {failure ? <FormAlert>{authErrorMessage(failure)}</FormAlert> : null}
      {captcha ? null : (
        <p role="note" className="text-sm text-muted-foreground">
          {CAPTCHA_UNAVAILABLE}
        </p>
      )}
      <form noValidate className="space-y-6" onSubmit={(e) => void submit(e)}>
        <FormSection title="Organization">
          <TextField
            label="Organization name"
            required
            autoComplete="organization"
            value={values.name}
            onValue={set('name')}
            error={error('name')}
          />
          <FormGrid>
            <TextField
              label="Business email"
              required
              type="email"
              autoComplete="email"
              value={values.business_email}
              onValue={set('business_email')}
              error={error('business_email')}
            />
            <TextField
              label="Contact number"
              required
              type="tel"
              autoComplete="tel"
              value={values.contact_number}
              onValue={set('contact_number')}
              error={error('contact_number')}
            />
            <TextField
              label="Country"
              required
              hint="Two-letter code, for example IN."
              autoComplete="country"
              maxLength={2}
              value={values.default_country}
              onValue={set('default_country')}
              error={error('default_country')}
            />
            <TextField
              label="Currency"
              required
              hint="Three-letter code, for example INR."
              maxLength={3}
              value={values.currency}
              onValue={set('currency')}
              error={error('currency')}
            />
          </FormGrid>
          <TimeZoneField
            label="Time zone"
            value={values.default_timezone}
            onValue={set('default_timezone')}
            error={error('default_timezone')}
          />
        </FormSection>
        <FormSection title="Your account">
          <TextField
            label="Full name"
            required
            autoComplete="name"
            value={values.full_name}
            onValue={set('full_name')}
            error={error('full_name')}
          />
          <TextField
            label="Email address"
            required
            type="email"
            autoComplete="username"
            value={values.email}
            onValue={set('email')}
            error={error('email')}
          />
          <FormGrid>
            <TextField
              label="Password"
              required
              type="password"
              autoComplete="new-password"
              hint="At least 10 characters, with a letter and a number."
              value={values.password}
              onValue={set('password')}
              error={error('password')}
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
          </FormGrid>
        </FormSection>
        <Button type="submit" className="w-full" disabled={busy || !captcha || mode === 'demo'}>
          {busy ? 'Creating…' : 'Create organization'}
        </Button>
      </form>
      <p className="text-center text-sm text-muted-foreground">
        Already have an account?{' '}
        <Link className="font-medium text-primary hover:underline" to="/login">
          Sign in
        </Link>
      </p>
    </AuthLayout>
  )
}
