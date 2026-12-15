import type { SyntheticEvent } from 'react'

import { Button } from '@/components/ui/button'
import { Card, CardBody, CardHeader } from '@/components/ui/card'
import { Input, Select } from '@/components/ui/input'

import { useAuth } from '@/features/auth/auth-context'
import { TimeZoneField } from '@/features/auth/pages/fields'
import { signupOrganizationSchema } from '@/features/auth/schemas'
import { QueryError, Skeleton } from '@/features/demo/components'
import { orgApi, type OrganizationPatch } from '@/features/org/api'
import { useOrganizationSettings } from '@/features/org/hooks'
import { VIEWER_SCOPES, type OrganizationView } from '@/features/org/schemas'

import { useCrmMutation } from '../../api/hooks'
import { Field, FormGrid } from '../../ui/form'
import { useForm } from '../../ui/use-form'

const VIEWER_SCOPE_LABELS = {
  organization: 'The whole organization',
  team: 'Only their team',
} as const

/** Organization settings (ORG-API-01 and 02, ORG-01). Org Admin only. */
export function OrganizationSection() {
  const settings = useOrganizationSettings()
  if (settings.isError)
    return <QueryError error={settings.error} onRetry={() => void settings.refetch()} />
  if (settings.isPending) return <Skeleton className="h-80" />
  // A new version (a save, or another admin's change) starts the form again from it.
  return <SettingsForm key={settings.data.updated_at} organization={settings.data} />
}

function SettingsForm({ organization }: { readonly organization: OrganizationView }) {
  const { api } = useAuth()
  const form = useForm({
    name: organization.name,
    business_email: organization.business_email,
    contact_number: organization.contact_number,
    default_country: organization.default_country,
    currency: organization.currency,
    default_timezone: organization.default_timezone,
    viewer_scope: organization.viewer_scope,
  })
  const save = useCrmMutation({
    mutationFn: (patch: OrganizationPatch) => orgApi.updateOrganization(patch),
    success: 'Organization settings saved',
    // The name and currency are part of the session.
    onSuccess: () => void api.reloadOrganization(),
  })

  function submit(event: SyntheticEvent) {
    event.preventDefault()
    const v = form.validate(signupOrganizationSchema)
    if (!v) return
    const scope = VIEWER_SCOPES.find((s) => s === form.values.viewer_scope)
    const next = { ...v, viewer_scope: scope ?? organization.viewer_scope }
    // Only what changed is sent: an unchanged currency must not meet `currency_locked`.
    const changed = Object.fromEntries(
      Object.entries(next).filter(
        ([key, value]) => organization[key as keyof typeof next] !== value,
      ),
    )
    if (Object.keys(changed).length === 0) return
    save.mutate(
      { ...changed, expected_updated_at: organization.updated_at },
      {
        onError: (error) => {
          form.serverErrors(error)
        },
      },
    )
  }

  return (
    <Card className="max-w-3xl">
      <CardHeader title="Organization settings" description="Visible to every member." />
      <CardBody>
        <form noValidate onSubmit={submit} className="space-y-4">
          <Field label="Organization name" required error={form.errors['name']}>
            {(p) => <Input {...p} maxLength={100} {...form.text('name')} />}
          </Field>
          <FormGrid>
            <Field label="Business email" required error={form.errors['business_email']}>
              {(p) => <Input {...p} type="email" {...form.text('business_email')} />}
            </Field>
            <Field label="Contact number" required error={form.errors['contact_number']}>
              {(p) => <Input {...p} type="tel" maxLength={20} {...form.text('contact_number')} />}
            </Field>
            <Field
              label="Country"
              required
              hint="Two-letter code, used to read phone numbers."
              error={form.errors['default_country']}
            >
              {(p) => <Input {...p} maxLength={2} {...form.text('default_country')} />}
            </Field>
            <Field
              label="Currency"
              required
              hint="Locked once a deal or a lead budget exists."
              error={form.errors['currency']}
            >
              {(p) => <Input {...p} maxLength={3} {...form.text('currency')} />}
            </Field>
            <TimeZoneField
              label="Default time zone"
              value={form.values.default_timezone}
              error={form.errors['default_timezone']}
              onValue={(value) => {
                form.set('default_timezone', value)
              }}
            />
            <Field
              label="Viewers can see"
              hint="A Viewer without a team sees nothing when this is limited to teams."
            >
              {(p) => (
                <Select {...p} {...form.text('viewer_scope')}>
                  {VIEWER_SCOPES.map((scope) => (
                    <option key={scope} value={scope}>
                      {VIEWER_SCOPE_LABELS[scope]}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          </FormGrid>
          <div className="flex justify-end">
            <Button type="submit" disabled={save.isPending}>
              {save.isPending ? 'Saving…' : 'Save settings'}
            </Button>
          </div>
        </form>
      </CardBody>
    </Card>
  )
}
