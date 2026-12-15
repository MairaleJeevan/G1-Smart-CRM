import { useState, type SyntheticEvent } from 'react'
import { useNavigate } from 'react-router'
import { z } from 'zod'

import { Button } from '@/components/ui/button'
import { Dialog, DialogClose, DialogContent } from '@/components/ui/dialog'
import { Input, Textarea } from '@/components/ui/input'

import { crmApi, type OpportunityInput } from '../../api/client'
import { useCrmMutation, useStages } from '../../api/hooks'
import type { OpportunitySummary, OpportunityView, Stage } from '../../api/schemas'
import { currencyCode, toDateInput } from '../../format'
import { Field, FormGrid } from '../../ui/form'
import { CompanyPicker, ContactPicker, LeadPicker, StagePicker } from '../../ui/pickers'
import { useForm } from '../../ui/use-form'
import { requiredMoney, requiredText } from '../../ui/validation'
import { useMoveStage } from './use-move-stage'

// ------------------------------------------------------------------ create and edit

const schema = z
  .object({
    name: requiredText(120, 'Enter a deal name.'),
    value: requiredMoney,
    stage_id: z.string(),
    expected_close_date: z.string().min(1, 'Choose an expected close date.'),
    customer_id: z.string(),
    primary_contact_id: z.string(),
    associated_lead_id: z.string(),
    lost_reason: z.string().max(500, 'At most 500 characters.'),
  })
  .refine((v) => v.customer_id || v.primary_contact_id, {
    path: ['customer_id'],
    error: 'Choose a company or a primary contact: a deal needs a buyer.',
  })

interface DealFormDialogProps {
  readonly open: boolean
  readonly onOpenChange: (open: boolean) => void
  readonly deal?: OpportunityView
  readonly companyId?: string
  readonly stay?: boolean
}

export function DealFormDialog({ open, onOpenChange, ...props }: DealFormDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {open ? (
        <DealForm
          {...props}
          onDone={() => {
            onOpenChange(false)
          }}
        />
      ) : null}
    </Dialog>
  )
}

function inDays(days: number): string {
  const date = new Date()
  date.setDate(date.getDate() + days)
  return toDateInput(date)
}

function DealForm({
  deal,
  companyId,
  stay = false,
  onDone,
}: Omit<DealFormDialogProps, 'open' | 'onOpenChange'> & { readonly onDone: () => void }) {
  const navigate = useNavigate()
  const stages = useStages()
  const form = useForm(() => ({
    name: deal?.name ?? '',
    value: deal?.value ?? '',
    stage_id: deal?.stage.id ?? '',
    expected_close_date: deal?.expected_close_date ?? inDays(45),
    customer_id: deal?.customer?.id ?? companyId ?? '',
    primary_contact_id: deal?.primary_contact?.id ?? '',
    associated_lead_id: deal?.associated_lead?.id ?? '',
    lost_reason: '',
  }))
  const firstOpen = stages.data?.find((s) => s.type === 'open')?.id ?? ''
  const stageId = form.values.stage_id || firstOpen
  const stageType = stages.data?.find((s) => s.id === stageId)?.type

  const save = useCrmMutation({
    mutationFn: (input: OpportunityInput): Promise<{ data: { id: string } }> => {
      if (!deal) return crmApi.opportunities.create(input)
      return crmApi.opportunities.update(deal.id, {
        name: input.name,
        value: input.value,
        expected_close_date: input.expected_close_date,
        customer_id: input.customer_id ?? null,
        primary_contact_id: input.primary_contact_id ?? null,
        associated_lead_id: input.associated_lead_id ?? null,
        expected_updated_at: deal.updated_at,
      })
    },
    success: deal ? 'Deal updated' : 'Deal created',
    onSuccess: (result) => {
      onDone()
      if (!deal && !stay) void navigate(`/deals/${result.data.id}`)
    },
  })

  function submit(event: SyntheticEvent) {
    event.preventDefault()
    const v = form.validate(schema)
    if (!v) return
    if (!deal && !stageId) {
      form.setErrors({ stage_id: 'Choose a stage.' })
      return
    }
    if (!deal && stageType === 'lost' && !v.lost_reason.trim()) {
      form.setErrors({ lost_reason: 'Enter why the deal was lost.' })
      return
    }
    save.mutate(
      {
        name: v.name,
        value: v.value.trim(),
        stage_id: stageId,
        expected_close_date: v.expected_close_date,
        customer_id: v.customer_id || null,
        primary_contact_id: v.primary_contact_id || null,
        associated_lead_id: v.associated_lead_id || null,
        ...(stageType === 'lost' ? { lost_reason: v.lost_reason.trim() } : {}),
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
      size="lg"
      title={deal ? `Edit ${deal.name}` : 'New deal'}
      description={
        deal
          ? 'Change the stage from the deal page or the board.'
          : 'A deal needs a company or a primary contact as its buyer.'
      }
      footer={
        <>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button type="submit" form="deal-form" disabled={save.isPending}>
            {save.isPending ? 'Saving…' : deal ? 'Save changes' : 'Create deal'}
          </Button>
        </>
      }
    >
      <form id="deal-form" noValidate onSubmit={submit} className="space-y-4">
        <Field label="Deal name" required error={form.errors['name']}>
          {(p) => <Input {...p} {...form.text('name')} maxLength={120} />}
        </Field>
        <FormGrid>
          <Field label={`Value (${currencyCode()})`} required error={form.errors['value']}>
            {(p) => <Input {...p} inputMode="decimal" {...form.text('value')} />}
          </Field>
          <Field label="Expected close date" required error={form.errors['expected_close_date']}>
            {(p) => <Input {...p} type="date" {...form.text('expected_close_date')} />}
          </Field>
          {deal ? null : (
            <Field label="Stage" required error={form.errors['stage_id']}>
              {(p) => (
                <StagePicker
                  {...p}
                  value={stageId}
                  onChange={(value) => {
                    form.set('stage_id', value)
                  }}
                />
              )}
            </Field>
          )}
          <Field label="Company" error={form.errors['customer_id']}>
            {(p) => (
              <CompanyPicker
                {...p}
                emptyLabel="No company (individual buyer)"
                value={form.values.customer_id}
                onChange={(value) => {
                  form.setValues((current) => ({
                    ...current,
                    customer_id: value,
                    primary_contact_id: '',
                  }))
                }}
              />
            )}
          </Field>
          <Field
            label="Primary contact"
            error={form.errors['primary_contact_id']}
            hint={form.values.customer_id ? 'Contacts of the chosen company.' : undefined}
          >
            {(p) => (
              <ContactPicker
                {...p}
                emptyLabel="No primary contact"
                {...(form.values.customer_id ? { companyId: form.values.customer_id } : {})}
                value={form.values.primary_contact_id}
                onChange={(value) => {
                  form.set('primary_contact_id', value)
                }}
              />
            )}
          </Field>
          <Field label="Associated lead" error={form.errors['associated_lead_id']}>
            {(p) => (
              <LeadPicker
                {...p}
                emptyLabel="None"
                value={form.values.associated_lead_id}
                onChange={(value) => {
                  form.set('associated_lead_id', value)
                }}
              />
            )}
          </Field>
        </FormGrid>
        {!deal && stageType === 'lost' ? (
          <Field label="Lost reason" required error={form.errors['lost_reason']}>
            {(p) => <Textarea {...p} {...form.text('lost_reason')} rows={2} maxLength={500} />}
          </Field>
        ) : null}
      </form>
    </DialogContent>
  )
}

// ------------------------------------------------------------------ stage move

/** Asks for the lost reason (OPP-12) before moving a deal to a Lost stage. */
export function LostReasonDialog({
  deal,
  stage,
  onClose,
}: {
  readonly deal: Pick<OpportunitySummary, 'id' | 'updated_at' | 'name'> | null
  readonly stage: Stage | null
  readonly onClose: () => void
}) {
  const open = deal !== null && stage !== null
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (!next) onClose()
      }}
    >
      {open ? <LostReasonForm deal={deal} stage={stage} onClose={onClose} /> : null}
    </Dialog>
  )
}

function LostReasonForm({
  deal,
  stage,
  onClose,
}: {
  readonly deal: Pick<OpportunitySummary, 'id' | 'updated_at' | 'name'>
  readonly stage: Stage
  readonly onClose: () => void
}) {
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | undefined>()
  const move = useMoveStage()

  function submit(event: SyntheticEvent) {
    event.preventDefault()
    if (!reason.trim()) {
      setError('Enter why the deal was lost.')
      return
    }
    move.mutate({ deal, stage, lostReason: reason.trim() }, { onSuccess: onClose })
  }

  return (
    <DialogContent
      size="sm"
      title={`Mark ${deal.name} as lost`}
      description="The lost reason is required and appears in the won/lost report."
      footer={
        <>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button type="submit" form="lost-form" variant="destructive" disabled={move.isPending}>
            {move.isPending ? 'Saving…' : 'Mark as lost'}
          </Button>
        </>
      }
    >
      <form id="lost-form" noValidate onSubmit={submit}>
        <Field label="Lost reason" required error={error}>
          {(p) => (
            <Textarea
              {...p}
              value={reason}
              rows={3}
              maxLength={500}
              onChange={(event) => {
                setReason(event.target.value)
                setError(undefined)
              }}
            />
          )}
        </Field>
      </form>
    </DialogContent>
  )
}
