import type { SyntheticEvent } from 'react'
import { z } from 'zod'

import { Button } from '@/components/ui/button'
import { Dialog, DialogClose, DialogContent } from '@/components/ui/dialog'
import { Input, Select } from '@/components/ui/input'

import { emailSchema, fullNameSchema } from '@/features/auth/schemas'
import { orgApi } from '@/features/org/api'
import { roleTakesTeam } from '@/features/org/labels'
import { ApiError } from '@/lib/api/errors'

import { useCrmMutation, useTeams } from '../../api/hooks'
import { ROLES, type Role } from '../../api/schemas'
import { ROLE_LABELS, labelled } from '../../format'
import { Field, FormAlert, FormGrid } from '../../ui/form'
import { useForm } from '../../ui/use-form'

const schema = z.object({
  email: emailSchema,
  full_name: fullNameSchema,
  role: z.enum(ROLES, 'Choose a role.'),
  team_id: z.string(),
})

/** USR-API-04: the person gets an email with a link to set their password. */
export function InviteDialog({
  open,
  onOpenChange,
}: {
  readonly open: boolean
  readonly onOpenChange: (open: boolean) => void
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {open ? (
        <InviteForm
          onDone={() => {
            onOpenChange(false)
          }}
        />
      ) : null}
    </Dialog>
  )
}

function InviteForm({ onDone }: { readonly onDone: () => void }) {
  const teams = useTeams()
  const form = useForm({ email: '', full_name: '', role: 'sales_executive', team_id: '' })
  const invite = useCrmMutation({
    mutationFn: (body: { email: string; full_name: string; role: Role; team_id?: string }) =>
      orgApi.invite(body),
    success: ({ data }) => `Invitation sent to ${data.email}`,
    onSuccess: onDone,
  })
  // The API gives no reason on purpose: it would reveal accounts of other organizations.
  const refused = invite.error instanceof ApiError && invite.error.code === 'cannot_invite'

  function submit(event: SyntheticEvent) {
    event.preventDefault()
    const v = form.validate(schema)
    if (!v) return
    invite.mutate(
      {
        email: v.email,
        full_name: v.full_name,
        role: v.role,
        ...(roleTakesTeam(v.role) && v.team_id ? { team_id: v.team_id } : {}),
      },
      {
        onError: (error) => {
          form.serverErrors(error)
        },
      },
    )
  }

  return (
    <DialogContent
      title="Invite member"
      description="They get an email with a link, valid for 7 days, to set a password and join."
      footer={
        <>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button type="submit" form="invite-form" disabled={invite.isPending}>
            {invite.isPending ? 'Sending…' : 'Send invitation'}
          </Button>
        </>
      }
    >
      <form id="invite-form" noValidate onSubmit={submit} className="space-y-4">
        {refused ? <FormAlert>This email address cannot be invited.</FormAlert> : null}
        <Field label="Email" required error={form.errors['email']}>
          {(p) => <Input {...p} type="email" autoComplete="off" {...form.text('email')} />}
        </Field>
        <Field
          label="Full name"
          required
          error={form.errors['full_name']}
          hint="They can change it when they join."
        >
          {(p) => <Input {...p} autoComplete="off" maxLength={100} {...form.text('full_name')} />}
        </Field>
        <FormGrid>
          <Field label="Role" required error={form.errors['role']}>
            {(p) => (
              <Select {...p} {...form.text('role')}>
                {labelled(ROLES, ROLE_LABELS).map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          {roleTakesTeam(form.values.role) ? (
            <Field label="Team" error={form.errors['team_id']}>
              {(p) => (
                <Select {...p} {...form.text('team_id')}>
                  <option value="">No team</option>
                  {(teams.data ?? []).map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          ) : null}
        </FormGrid>
      </form>
    </DialogContent>
  )
}
