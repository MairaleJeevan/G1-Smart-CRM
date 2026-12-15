import { useQueryClient } from '@tanstack/react-query'
import { CircleAlert, CircleCheck, RefreshCw, UserCog, X } from 'lucide-react'
import { useRef, useState, type SyntheticEvent } from 'react'

import { Button } from '@/components/ui/button'
import { Dialog, DialogClose, DialogContent } from '@/components/ui/dialog'
import { Input, Select } from '@/components/ui/input'

import { crmApi } from '../../api/client'
import { crmKeys, errorMessage, useActingUser } from '../../api/hooks'
import { LEAD_STATUSES, type LeadStatus, type LeadSummary, type LeadView } from '../../api/schemas'
import { LEAD_STATUS_LABELS, fullName } from '../../format'
import { Field } from '../../ui/form'
import { UserPicker } from '../../ui/pickers'
import { LEAD_TRANSITIONS } from './transitions'

type Change =
  | { readonly kind: 'assign'; readonly ownerId: string | null }
  | { readonly kind: 'status'; readonly status: LeadStatus; readonly lostReason: string | null }

interface Outcome {
  readonly id: string
  readonly name: string
  /** Why the lead was not changed; null when it was. */
  readonly problem: string | null
}

/**
 * Changes one lead exactly as its own page does: read it, check what the API allows, then
 * write with the version just read. A refusal is reported for that lead only.
 */
async function changeLead(lead: LeadSummary, change: Change): Promise<Outcome> {
  const outcome = (problem: string | null): Outcome => ({
    id: lead.id,
    name: fullName(lead),
    problem,
  })
  try {
    const current: LeadView = (await crmApi.leads.get(lead.id)).data
    const expected_updated_at = current.updated_at
    if (change.kind === 'assign') {
      if (!current.allowed_actions.includes('assign')) return outcome('You may not assign it.')
      if ((current.owner?.id ?? null) === change.ownerId) return outcome(null)
      await crmApi.leads.assign(lead.id, { owner_id: change.ownerId, expected_updated_at })
      return outcome(null)
    }
    if (current.status === change.status) return outcome(null)
    if (
      !current.allowed_actions.includes('change_status') ||
      !LEAD_TRANSITIONS[current.status].includes(change.status)
    ) {
      return outcome(
        `It is ${LEAD_STATUS_LABELS[current.status]} and cannot become ${LEAD_STATUS_LABELS[change.status]}.`,
      )
    }
    await crmApi.leads.changeStatus(lead.id, {
      status: change.status,
      lost_reason: change.lostReason,
      expected_updated_at,
    })
    return outcome(null)
  } catch (error) {
    return outcome(errorMessage(error))
  }
}

/**
 * LEAD-15 for the leads selected on the page (Org Admin and Sales Manager). The backend does
 * not serve the bulk endpoint (LEAD-API-09) yet, so leads are changed one after another with
 * the single-lead endpoints, and each result is shown.
 */
export function BulkLeadActions({
  leads,
  onClear,
}: {
  readonly leads: readonly LeadSummary[]
  readonly onClear: () => void
}) {
  // The dialog keeps the leads it was opened for: the list reloads under it.
  const [dialog, setDialog] = useState<{
    readonly kind: Change['kind']
    readonly leads: readonly LeadSummary[]
  } | null>(null)
  const open = (kind: Change['kind']) => () => {
    setDialog({ kind, leads })
  }
  return (
    <>
      {leads.length ? (
        <div
          role="region"
          aria-label="Bulk actions"
          className="mb-4 flex flex-wrap items-center gap-2 rounded-xl border border-primary/30 bg-accent px-4 py-2.5"
        >
          <p aria-live="polite" className="mr-2 text-sm font-medium text-accent-foreground">
            {leads.length} selected
          </p>
          <Button variant="outline" size="sm" onClick={open('assign')}>
            <UserCog aria-hidden="true" />
            Assign
          </Button>
          <Button variant="outline" size="sm" onClick={open('status')}>
            <RefreshCw aria-hidden="true" />
            Change status
          </Button>
          <Button variant="ghost" size="sm" className="ml-auto" onClick={onClear}>
            <X aria-hidden="true" />
            Clear selection
          </Button>
        </div>
      ) : null}
      {dialog ? (
        <BulkDialog
          {...dialog}
          onClose={() => {
            setDialog(null)
          }}
          onDone={onClear}
        />
      ) : null}
    </>
  )
}

function BulkDialog({
  kind,
  leads,
  onClose,
  onDone,
}: {
  readonly kind: Change['kind']
  readonly leads: readonly LeadSummary[]
  readonly onClose: () => void
  readonly onDone: () => void
}) {
  const queryClient = useQueryClient()
  const isAdmin = useActingUser()?.role === 'org_admin'
  const [ownerId, setOwnerId] = useState('')
  const [status, setStatus] = useState<LeadStatus | ''>('')
  const [reason, setReason] = useState('')
  const [errors, setErrors] = useState<Readonly<Record<string, string>>>({})
  const [outcomes, setOutcomes] = useState<readonly Outcome[]>([])
  const [state, setState] = useState<'form' | 'running' | 'done'>('form')
  const stopped = useRef(false)
  const count = `${String(leads.length)} ${leads.length === 1 ? 'lead' : 'leads'}`

  function chosen(): Change | null {
    if (kind === 'assign') {
      if (ownerId || isAdmin) return { kind, ownerId: ownerId || null }
      setErrors({ owner: 'Choose the new owner.' })
      return null
    }
    if (!status) {
      setErrors({ status: 'Choose the new status.' })
      return null
    }
    if (status === 'lost' && !reason.trim()) {
      setErrors({ reason: 'Enter why the leads were lost.' })
      return null
    }
    return { kind, status, lostReason: status === 'lost' ? reason.trim() : null }
  }

  async function run(event: SyntheticEvent) {
    event.preventDefault()
    const change = chosen()
    if (!change) return
    setErrors({})
    setState('running')
    const results: Outcome[] = []
    for (const lead of leads) {
      if (stopped.current) break
      results.push(await changeLead(lead, change))
      setOutcomes([...results])
    }
    await queryClient.invalidateQueries({ queryKey: crmKeys.all })
    setState('done')
  }

  const failed = outcomes.filter((o) => o.problem !== null)
  const changed = outcomes.length - failed.length

  return (
    <Dialog
      open
      onOpenChange={(open) => {
        if (open) return
        stopped.current = true // Closing stops before the next lead.
        if (state !== 'form') onDone()
        onClose()
      }}
    >
      <DialogContent
        size="sm"
        title={kind === 'assign' ? `Assign ${count}` : `Change the status of ${count}`}
        description="Each lead is checked and changed on its own."
        footer={
          state === 'form' ? (
            <>
              <DialogClose asChild>
                <Button variant="outline">Cancel</Button>
              </DialogClose>
              <Button type="submit" form="bulk-form">
                {kind === 'assign' ? `Assign ${count}` : `Change ${count}`}
              </Button>
            </>
          ) : (
            <DialogClose asChild>
              <Button variant={state === 'done' ? 'default' : 'outline'}>
                {state === 'done' ? 'Done' : 'Stop'}
              </Button>
            </DialogClose>
          )
        }
      >
        {state === 'form' ? (
          <form
            id="bulk-form"
            noValidate
            onSubmit={(event) => void run(event)}
            className="space-y-4"
          >
            {kind === 'assign' ? (
              <Field label="New owner" required={!isAdmin} error={errors['owner']}>
                {(props) => (
                  <UserPicker
                    {...props}
                    value={ownerId}
                    emptyLabel={isAdmin ? 'Unassigned' : 'Choose a user'}
                    onChange={setOwnerId}
                  />
                )}
              </Field>
            ) : (
              <>
                <Field
                  label="New status"
                  required
                  error={errors['status']}
                  hint="Leads that cannot move to this status are left as they are."
                >
                  {(props) => (
                    <Select
                      {...props}
                      value={status}
                      onChange={(event) => {
                        setStatus(event.target.value as LeadStatus | '')
                      }}
                    >
                      <option value="">Choose a status</option>
                      {LEAD_STATUSES.filter((s) => s !== 'converted').map((s) => (
                        <option key={s} value={s}>
                          {LEAD_STATUS_LABELS[s]}
                        </option>
                      ))}
                    </Select>
                  )}
                </Field>
                {status === 'lost' ? (
                  <Field label="Lost reason" required error={errors['reason']}>
                    {(props) => (
                      <Input
                        {...props}
                        value={reason}
                        maxLength={500}
                        onChange={(event) => {
                          setReason(event.target.value)
                        }}
                      />
                    )}
                  </Field>
                ) : null}
              </>
            )}
          </form>
        ) : (
          <div className="space-y-3 text-sm">
            <p role="status" className="flex items-center gap-2 font-medium text-foreground">
              {state === 'running' ? (
                `Changing ${String(outcomes.length)} of ${count}…`
              ) : (
                <>
                  {failed.length ? (
                    <CircleAlert aria-hidden="true" className="size-4 text-amber-700" />
                  ) : (
                    <CircleCheck aria-hidden="true" className="size-4 text-emerald-700" />
                  )}
                  {failed.length
                    ? `${String(changed)} done, ${String(failed.length)} not changed`
                    : `All ${String(changed)} done`}
                </>
              )}
            </p>
            {failed.length ? (
              <ul aria-label="Leads not changed" className="divide-y divide-border">
                {failed.map((o) => (
                  <li key={o.id} className="py-2">
                    <span className="font-medium text-foreground">{o.name}</span>
                    <span className="block text-xs text-muted-foreground">{o.problem}</span>
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
        )}
      </DialogContent>
    </Dialog>
  )
}
