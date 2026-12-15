import { useState, type SyntheticEvent } from 'react'

import { Button } from '@/components/ui/button'
import { Card, CardBody, CardHeader } from '@/components/ui/card'
import { ConfirmDialog, Dialog, DialogClose, DialogContent } from '@/components/ui/dialog'

import { QueryError, Skeleton } from '@/features/demo/components'
import { orgApi } from '@/features/org/api'
import { useOwnership } from '@/features/org/hooks'
import type { Member, Ownership } from '@/features/org/schemas'

import { useCrmMutation } from '../../api/hooks'
import type { RecordType } from '../../api/schemas'
import { Field } from '../../ui/form'
import { UserPicker } from '../../ui/pickers'

/** What can be reassigned (USR-API-11), with its count in USR-API-10. */
const OWNED: readonly {
  readonly type: RecordType
  readonly key: keyof Ownership
  readonly label: string
}[] = [
  { type: 'lead', key: 'leads', label: 'Leads' },
  { type: 'customer', key: 'customers', label: 'Companies' },
  { type: 'contact', key: 'contacts', label: 'Contacts' },
  { type: 'opportunity', key: 'open_opportunities', label: 'Open deals' },
  { type: 'task', key: 'open_tasks', label: 'Open tasks' },
]

type Action = 'deactivate' | 'reactivate' | 'sessions'

const CONFIRM: Readonly<
  Record<Action, { readonly title: string; readonly text: string; readonly label: string }>
> = {
  deactivate: {
    title: 'Deactivate this member?',
    text: 'They are signed out and cannot sign in. Their records stay as they are: reassign them so the work continues.',
    label: 'Deactivate',
  },
  reactivate: {
    title: 'Reactivate this member?',
    text: 'They can sign in again with their role and team.',
    label: 'Reactivate',
  },
  sessions: {
    title: 'End all sessions of this member?',
    text: 'They are signed out everywhere and have to sign in again.',
    label: 'End sessions',
  },
}

/** Records owned, reassignment, sessions and (de)activation (USR-API-08 to 12). */
export function MemberAccess({ member }: { readonly member: Member }) {
  const owned = useOwnership(member.id, true)
  const [confirming, setConfirming] = useState<Action | null>(null)
  const [reassigning, setReassigning] = useState(false)
  const active = member.status === 'active'
  const act = useCrmMutation({
    mutationFn: async (action: Action): Promise<string> => {
      if (action === 'sessions') {
        await orgApi.endSessions(member.id)
        return 'Sessions ended'
      }
      if (action === 'deactivate') {
        await orgApi.deactivate(member.id, member.updated_at)
        return 'Member deactivated'
      }
      await orgApi.reactivate(member.id, member.updated_at)
      return 'Member reactivated'
    },
    success: (message) => message,
    onSuccess: () => {
      setConfirming(null)
    },
  })
  const total = OWNED.reduce((sum, o) => sum + (owned.data?.[o.key] ?? 0), 0)
  const text = confirming ? CONFIRM[confirming] : null

  return (
    <Card>
      <CardHeader title="Access and ownership" description="Only Org Admins see this." />
      <CardBody>
        {owned.isError ? (
          <QueryError error={owned.error} onRetry={() => void owned.refetch()} />
        ) : owned.isPending ? (
          <Skeleton className="h-12" />
        ) : (
          <dl className="grid grid-cols-2 gap-4 sm:grid-cols-5">
            {OWNED.map((o) => (
              <div key={o.key}>
                <dt className="text-xs text-muted-foreground">{o.label}</dt>
                <dd className="text-lg font-semibold tabular-nums">{owned.data[o.key]}</dd>
              </div>
            ))}
          </dl>
        )}
        <div className="mt-5 flex flex-wrap gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={total === 0}
            onClick={() => {
              setReassigning(true)
            }}
          >
            Reassign records
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setConfirming('sessions')
            }}
          >
            End sessions
          </Button>
          <Button
            variant="outline"
            size="sm"
            className={active ? 'text-destructive hover:text-destructive' : ''}
            onClick={() => {
              setConfirming(active ? 'deactivate' : 'reactivate')
            }}
          >
            {active ? 'Deactivate' : 'Reactivate'}
          </Button>
        </div>
      </CardBody>
      <ConfirmDialog
        open={text !== null}
        onOpenChange={(open) => {
          if (!open) setConfirming(null)
        }}
        title={text?.title ?? ''}
        description={text?.text ?? ''}
        confirmLabel={text?.label ?? ''}
        destructive={confirming !== 'reactivate'}
        pending={act.isPending}
        onConfirm={() => {
          if (confirming) act.mutate(confirming)
        }}
      />
      {reassigning && owned.data ? (
        <ReassignDialog
          member={member}
          owned={owned.data}
          onClose={() => {
            setReassigning(false)
          }}
        />
      ) : null}
    </Card>
  )
}

function ReassignDialog({
  member,
  owned,
  onClose,
}: {
  readonly member: Member
  readonly owned: Ownership
  readonly onClose: () => void
}) {
  const available = OWNED.filter((o) => owned[o.key] > 0)
  const [types, setTypes] = useState<ReadonlySet<RecordType>>(new Set(available.map((o) => o.type)))
  const [to, setTo] = useState('')
  const [error, setError] = useState<string | undefined>()
  const reassign = useCrmMutation({
    mutationFn: () =>
      orgApi.reassignRecords(member.id, { to_user_id: to, record_types: [...types] }),
    success: 'Records reassigned',
    onSuccess: onClose,
  })
  function submit(event: SyntheticEvent) {
    event.preventDefault()
    if (!to || to === member.id) {
      setError(to ? 'Choose someone else.' : 'Choose the new owner.')
      return
    }
    reassign.mutate(undefined)
  }
  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (!open) onClose()
      }}
    >
      <DialogContent
        size="sm"
        title={`Reassign records of ${member.full_name}`}
        description="All records of the chosen kinds move at once. Closed deals keep their owner at close."
        footer={
          <>
            <DialogClose asChild>
              <Button variant="outline">Cancel</Button>
            </DialogClose>
            <Button
              type="submit"
              form="reassign-form"
              disabled={reassign.isPending || types.size === 0}
            >
              {reassign.isPending ? 'Reassigning…' : 'Reassign'}
            </Button>
          </>
        }
      >
        <form id="reassign-form" noValidate onSubmit={submit} className="space-y-4">
          <Field label="New owner" required error={error}>
            {(p) => (
              <UserPicker
                {...p}
                value={to}
                onChange={(value) => {
                  setTo(value)
                  setError(undefined)
                }}
              />
            )}
          </Field>
          <fieldset className="space-y-2">
            <legend className="mb-1.5 text-sm font-medium text-foreground">What to move</legend>
            {available.map((o) => (
              <label key={o.type} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={types.has(o.type)}
                  onChange={(event) => {
                    const next = new Set(types)
                    if (event.target.checked) next.add(o.type)
                    else next.delete(o.type)
                    setTypes(next)
                  }}
                  className="size-4 accent-primary"
                />
                {o.label} ({owned[o.key]})
              </label>
            ))}
          </fieldset>
        </form>
      </DialogContent>
    </Dialog>
  )
}
