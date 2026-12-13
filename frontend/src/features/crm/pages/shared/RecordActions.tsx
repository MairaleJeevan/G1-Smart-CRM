import { Archive, ArchiveRestore, UserCog } from 'lucide-react'
import { useState, type SyntheticEvent } from 'react'

import { Button } from '@/components/ui/button'
import { ConfirmDialog, Dialog, DialogClose, DialogContent } from '@/components/ui/dialog'

import { useCrmMutation } from '../../api/hooks'
import { Field } from '../../ui/form'
import { UserPicker } from '../../ui/pickers'

/** "Archive" (with confirmation) or "Restore", as the record's allowed actions permit. */
export function ArchiveAction({
  noun,
  label,
  allowedActions,
  archive,
  restore,
  onArchived,
}: {
  readonly noun: string
  readonly label: string
  readonly allowedActions: readonly string[]
  readonly archive: () => Promise<unknown>
  readonly restore: () => Promise<unknown>
  readonly onArchived?: () => void
}) {
  const [confirming, setConfirming] = useState(false)
  const archiveMutation = useCrmMutation({
    mutationFn: archive,
    success: `${capitalize(noun)} archived`,
    onSuccess: () => {
      setConfirming(false)
      onArchived?.()
    },
  })
  const restoreMutation = useCrmMutation({
    mutationFn: restore,
    success: `${capitalize(noun)} restored`,
  })

  if (allowedActions.includes('restore')) {
    return (
      <Button
        variant="outline"
        disabled={restoreMutation.isPending}
        onClick={() => {
          restoreMutation.mutate(undefined)
        }}
      >
        <ArchiveRestore aria-hidden="true" />
        Restore
      </Button>
    )
  }
  if (!allowedActions.includes('archive')) return null
  return (
    <>
      <Button
        variant="outline"
        className="text-destructive hover:text-destructive"
        onClick={() => {
          setConfirming(true)
        }}
      >
        <Archive aria-hidden="true" />
        Archive
      </Button>
      <ConfirmDialog
        open={confirming}
        onOpenChange={setConfirming}
        title={`Archive this ${noun}?`}
        description={`${label} will be hidden from lists, search and the dashboard. It is not deleted: an Org Admin can restore it from the archived list.`}
        confirmLabel={`Archive ${noun}`}
        pending={archiveMutation.isPending}
        onConfirm={() => {
          archiveMutation.mutate(undefined)
        }}
      />
    </>
  )
}

function capitalize(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** Change the owner of a record (Org Admin and Sales Manager, LLD 3.5.4). */
export function AssignAction({
  noun,
  currentOwnerId,
  allowUnassign = false,
  cascadeOption = false,
  assign,
}: {
  readonly noun: string
  readonly currentOwnerId: string | null
  readonly allowUnassign?: boolean
  /** Companies: also move their contacts and open deals (CUST-07). */
  readonly cascadeOption?: boolean
  readonly assign: (ownerId: string | null, cascade: boolean) => Promise<unknown>
}) {
  const [open, setOpen] = useState(false)
  return (
    <>
      <Button
        variant="outline"
        onClick={() => {
          setOpen(true)
        }}
      >
        <UserCog aria-hidden="true" />
        Assign
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        {open ? (
          <AssignForm
            noun={noun}
            currentOwnerId={currentOwnerId}
            allowUnassign={allowUnassign}
            cascadeOption={cascadeOption}
            assign={assign}
            onDone={() => {
              setOpen(false)
            }}
          />
        ) : null}
      </Dialog>
    </>
  )
}

function AssignForm({
  noun,
  currentOwnerId,
  allowUnassign,
  cascadeOption,
  assign,
  onDone,
}: {
  readonly noun: string
  readonly currentOwnerId: string | null
  readonly allowUnassign: boolean
  readonly cascadeOption: boolean
  readonly assign: (ownerId: string | null, cascade: boolean) => Promise<unknown>
  readonly onDone: () => void
}) {
  const [ownerId, setOwnerId] = useState(currentOwnerId ?? '')
  const [cascade, setCascade] = useState(true)
  const [error, setError] = useState<string | undefined>()
  const mutation = useCrmMutation({
    mutationFn: () => assign(ownerId || null, cascade),
    success: ownerId ? 'Owner changed' : `${noun} unassigned`,
    onSuccess: onDone,
  })

  function submit(event: SyntheticEvent) {
    event.preventDefault()
    if (!ownerId && !allowUnassign) {
      setError('Choose the new owner.')
      return
    }
    mutation.mutate(undefined)
  }

  return (
    <DialogContent
      size="sm"
      title={`Assign ${noun}`}
      description="The owner is responsible for the record and sees it in their lists."
      footer={
        <>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button type="submit" form="assign-form" disabled={mutation.isPending}>
            {mutation.isPending ? 'Saving…' : 'Assign'}
          </Button>
        </>
      }
    >
      <form id="assign-form" noValidate onSubmit={submit} className="space-y-4">
        <Field label="Owner" required={!allowUnassign} error={error}>
          {(props) => (
            <UserPicker
              {...props}
              value={ownerId}
              emptyLabel={allowUnassign ? 'Unassigned' : 'Choose a user'}
              onChange={(value) => {
                setOwnerId(value)
                setError(undefined)
              }}
            />
          )}
        </Field>
        {cascadeOption ? (
          <label className="flex items-start gap-2 text-sm text-foreground">
            <input
              type="checkbox"
              checked={cascade}
              onChange={(event) => {
                setCascade(event.target.checked)
              }}
              className="mt-0.5 size-4 accent-primary"
            />
            <span>
              Also reassign linked records
              <span className="block text-xs text-muted-foreground">
                Contacts and open deals of this company that the previous owner held move to the new
                owner.
              </span>
            </span>
          </label>
        ) : null}
      </form>
    </DialogContent>
  )
}
