import type { SyntheticEvent } from 'react'
import { z } from 'zod'

import { Button } from '@/components/ui/button'
import { Dialog, DialogClose, DialogContent } from '@/components/ui/dialog'
import { Input, Select } from '@/components/ui/input'

import { TimeZoneField } from '@/features/auth/pages/fields'
import { fullNameSchema, timeZoneSchema } from '@/features/auth/schemas'
import { orgApi, type MemberPatch } from '@/features/org/api'
import { roleTakesTeam } from '@/features/org/labels'
import type { Member } from '@/features/org/schemas'

import { useCrmMutation, useTeams } from '../../api/hooks'
import { ROLES } from '../../api/schemas'
import { ROLE_LABELS, labelled } from '../../format'
import { Field, FormGrid } from '../../ui/form'
import { useForm } from '../../ui/use-form'

const schema = z.object({
  full_name: fullNameSchema,
  role: z.enum(ROLES, 'Choose a role.'),
  team_id: z.string(),
  timezone: timeZoneSchema,
})

/** USR-API-07: name, role, team and time zone. Only what changed is sent. */
export function MemberDialog({
  member,
  onClose,
}: {
  readonly member: Member
  readonly onClose: () => void
}) {
  const teams = useTeams()
  const form = useForm({
    full_name: member.full_name,
    role: member.role,
    team_id: member.team_id ?? '',
    timezone: member.timezone,
  })
  const save = useCrmMutation({
    mutationFn: (patch: MemberPatch) => orgApi.updateUser(member.id, patch),
    success: 'Member updated',
    onSuccess: onClose,
  })

  function submit(event: SyntheticEvent) {
    event.preventDefault()
    const v = form.validate(schema)
    if (!v) return
    // A manager's team comes from the team itself, and an Org Admin has none.
    const team = roleTakesTeam(v.role)
      ? v.team_id || null
      : v.role === member.role
        ? member.team_id
        : null
    save.mutate(
      {
        ...(v.full_name === member.full_name ? {} : { full_name: v.full_name }),
        ...(v.role === member.role ? {} : { role: v.role }),
        ...(team === member.team_id ? {} : { team_id: team }),
        ...(v.timezone === member.timezone ? {} : { timezone: v.timezone }),
        expected_updated_at: member.updated_at,
      },
      {
        onError: (error) => {
          form.serverErrors(error)
        },
      },
    )
  }

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
    >
      <DialogContent
        title={`Edit ${member.full_name}`}
        description="A new role takes effect with the member's next request."
        footer={
          <>
            <DialogClose asChild>
              <Button variant="outline">Cancel</Button>
            </DialogClose>
            <Button type="submit" form="member-form" disabled={save.isPending}>
              {save.isPending ? 'Saving…' : 'Save changes'}
            </Button>
          </>
        }
      >
        <form id="member-form" noValidate onSubmit={submit} className="space-y-4">
          <Field label="Full name" required error={form.errors['full_name']}>
            {(p) => <Input {...p} maxLength={100} {...form.text('full_name')} />}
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
            <TimeZoneField
              label="Time zone"
              value={form.values.timezone}
              error={form.errors['timezone']}
              onValue={(value) => {
                form.set('timezone', value)
              }}
            />
          </FormGrid>
        </form>
      </DialogContent>
    </Dialog>
  )
}
