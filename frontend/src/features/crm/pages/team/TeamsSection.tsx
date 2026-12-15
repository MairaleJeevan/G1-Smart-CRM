import { Pencil, Plus, Trash2, UsersRound } from 'lucide-react'
import { useState, type SyntheticEvent } from 'react'
import { z } from 'zod'

import { Button } from '@/components/ui/button'
import { Card, CardBody, CardHeader } from '@/components/ui/card'
import { ConfirmDialog, Dialog, DialogClose, DialogContent } from '@/components/ui/dialog'
import { Input, Select } from '@/components/ui/input'

import { QueryError, Skeleton } from '@/features/demo/components'
import { orgApi } from '@/features/org/api'
import { useCanAdminister } from '@/features/org/hooks'

import { useCrmMutation, useTeams, useUsers } from '../../api/hooks'
import type { TeamView } from '../../api/schemas'
import { ROLE_LABELS, formatDate } from '../../format'
import { Avatar } from '../../ui/badges'
import { Field } from '../../ui/form'
import { EmptyState } from '../../ui/list'
import { useForm } from '../../ui/use-form'

/** Teams and their members (TEAM-API-01, 03 to 05). */
export function TeamsSection() {
  const administer = useCanAdminister()
  const teams = useTeams()
  const users = useUsers()
  const [dialog, setDialog] = useState<{ readonly team?: TeamView } | null>(null)

  if (teams.isError) return <QueryError error={teams.error} onRetry={() => void teams.refetch()} />
  if (teams.isPending) return <Skeleton className="h-48" />
  return (
    <>
      {administer ? (
        <div className="mb-4 flex justify-end">
          <Button
            onClick={() => {
              setDialog({})
            }}
          >
            <Plus aria-hidden="true" />
            New team
          </Button>
        </div>
      ) : null}
      {teams.data.length === 0 ? (
        <EmptyState icon={UsersRound} title="No teams yet" />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {teams.data.map((team) => (
            <Card key={team.id}>
              <CardHeader
                title={team.name}
                description={`Manager: ${team.manager.full_name} · created ${formatDate(team.created_at)}`}
                action={
                  administer ? (
                    <TeamActions
                      team={team}
                      onRename={() => {
                        setDialog({ team })
                      }}
                    />
                  ) : undefined
                }
              />
              <CardBody>
                <p className="mb-3 text-xs text-muted-foreground">
                  {team.member_count} {team.member_count === 1 ? 'member' : 'members'}
                </p>
                <ul className="space-y-2">
                  {(users.data ?? [])
                    .filter((u) => u.team_id === team.id)
                    .map((u) => (
                      <li key={u.id} className="flex items-center gap-2.5 text-sm">
                        <Avatar name={u.full_name} />
                        <span className="flex-1">{u.full_name}</span>
                        <span className="text-xs text-muted-foreground">{ROLE_LABELS[u.role]}</span>
                      </li>
                    ))}
                </ul>
              </CardBody>
            </Card>
          ))}
        </div>
      )}
      <Dialog
        open={dialog !== null}
        onOpenChange={(open) => {
          if (!open) setDialog(null)
        }}
      >
        {dialog ? (
          <TeamForm
            {...(dialog.team ? { team: dialog.team } : {})}
            onDone={() => {
              setDialog(null)
            }}
          />
        ) : null}
      </Dialog>
    </>
  )
}

function TeamActions({
  team,
  onRename,
}: {
  readonly team: TeamView
  readonly onRename: () => void
}) {
  const [deleting, setDeleting] = useState(false)
  const remove = useCrmMutation({
    mutationFn: () => orgApi.deleteTeam(team.id),
    success: 'Team deleted',
    onSuccess: () => {
      setDeleting(false)
    },
  })
  return (
    <span className="inline-flex gap-1">
      <Button variant="ghost" size="xs" aria-label={`Rename ${team.name}`} onClick={onRename}>
        <Pencil aria-hidden="true" />
        Rename
      </Button>
      <Button
        variant="ghost"
        size="xs"
        className="text-destructive hover:text-destructive"
        aria-label={`Delete ${team.name}`}
        onClick={() => {
          setDeleting(true)
        }}
      >
        <Trash2 aria-hidden="true" />
        Delete
      </Button>
      <ConfirmDialog
        open={deleting}
        onOpenChange={setDeleting}
        title={`Delete ${team.name}?`}
        description="Only a team with no members other than its manager can be deleted. Move its members to another team first. The manager stays, without a team."
        confirmLabel="Delete team"
        pending={remove.isPending}
        onConfirm={() => {
          remove.mutate(undefined)
        }}
      />
    </span>
  )
}

const schema = z.object({
  name: z.string().trim().min(2, 'Use at least 2 characters.').max(60, 'At most 60 characters.'),
  manager_id: z.string().min(1, 'Choose a manager.'),
})

/** A new team needs a Sales Manager without one; the manager cannot be changed later. */
function TeamForm({ team, onDone }: { readonly team?: TeamView; readonly onDone: () => void }) {
  const users = useUsers()
  const managers = (users.data ?? []).filter(
    (u) => u.role === 'sales_manager' && !u.team_id && u.status === 'active',
  )
  const form = useForm({ name: team?.name ?? '', manager_id: team?.manager.id ?? '' })
  const save = useCrmMutation({
    mutationFn: (v: { name: string; manager_id: string }) =>
      team
        ? orgApi.renameTeam(team.id, {
            name: v.name,
            expected_updated_at: team.updated_at ?? team.created_at,
          })
        : orgApi.createTeam(v),
    success: team ? 'Team renamed' : 'Team created',
    onSuccess: onDone,
  })
  function submit(event: SyntheticEvent) {
    event.preventDefault()
    const v = form.validate(schema)
    if (!v) return
    save.mutate(v, {
      onError: (error) => {
        form.serverErrors(error)
      },
    })
  }
  return (
    <DialogContent
      size="sm"
      title={team ? `Rename ${team.name}` : 'New team'}
      description={
        team ? 'Members and records are not affected.' : 'Each team has one Sales Manager.'
      }
      footer={
        <>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button type="submit" form="team-form" disabled={save.isPending}>
            {save.isPending ? 'Saving…' : team ? 'Rename' : 'Create team'}
          </Button>
        </>
      }
    >
      <form id="team-form" noValidate onSubmit={submit} className="space-y-4">
        <Field label="Team name" required error={form.errors['name']}>
          {(p) => <Input {...p} maxLength={60} {...form.text('name')} />}
        </Field>
        {team ? null : (
          <Field
            label="Manager"
            required
            error={form.errors['manager_id']}
            hint="An active Sales Manager who has no team yet."
          >
            {(p) => (
              <Select {...p} {...form.text('manager_id')}>
                <option value="">
                  {managers.length ? 'Choose a manager' : 'No Sales Manager is free'}
                </option>
                {managers.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.full_name}
                  </option>
                ))}
              </Select>
            )}
          </Field>
        )}
      </form>
    </DialogContent>
  )
}
