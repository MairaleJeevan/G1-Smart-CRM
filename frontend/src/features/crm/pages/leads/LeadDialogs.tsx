import { useState, type SyntheticEvent } from 'react'
import { useNavigate } from 'react-router'
import { z } from 'zod'

import { Button } from '@/components/ui/button'
import { Dialog, DialogClose, DialogContent } from '@/components/ui/dialog'
import { Input, Select, Textarea } from '@/components/ui/input'

import { crmApi, type ConversionInput, type LeadInput } from '../../api/client'
import { useActingUser, useCrmMutation } from '../../api/hooks'
import {
  COMPANY_SIZES,
  DECISION_MAKERS,
  LEAD_SOURCES,
  LEAD_TIMELINES,
  type CompanySize,
  type LeadStatus,
  type LeadView,
} from '../../api/schemas'
import {
  currencyCode,
  formHint,
  COMPANY_SIZE_LABELS,
  DECISION_MAKER_LABELS,
  LEAD_SOURCE_LABELS,
  LEAD_STATUS_LABELS,
  TIMELINE_LABELS,
  fullName,
  labelled,
  nullable,
  toDateInput,
} from '../../format'
import { Field, FormAlert, FormGrid, FormSection } from '../../ui/form'
import { CompanyPicker, ContactPicker, StagePicker, UserPicker } from '../../ui/pickers'
import { useForm } from '../../ui/use-form'
import {
  optionalEmail,
  optionalMoney,
  optionalPhone,
  optionalText,
  requiredMoney,
  requiredText,
} from '../../ui/validation'
import { LEAD_TRANSITIONS } from './transitions'

// ------------------------------------------------------------------ create and edit

const leadSchema = z
  .object({
    first_name: requiredText(60, 'Enter a first name.'),
    last_name: requiredText(60, 'Enter a last name.'),
    email: optionalEmail,
    phone: optionalPhone,
    company_name: optionalText(120),
    job_title: optionalText(100),
    source: z.enum(LEAD_SOURCES, 'Choose a source.'),
    industry: optionalText(60),
    company_size: z.string(),
    estimated_budget: optionalMoney,
    timeline: z.enum(LEAD_TIMELINES),
    decision_maker: z.enum(DECISION_MAKERS),
    requirements: optionalText(5000),
    notes: optionalText(5000),
    owner_id: z.string(),
  })
  .refine((v) => v.email.trim() !== '' || v.phone.trim() !== '', {
    path: ['email'],
    error: 'Enter an email or a phone.',
  })

export function LeadFormDialog({
  open,
  onOpenChange,
  lead,
}: {
  readonly open: boolean
  readonly onOpenChange: (open: boolean) => void
  readonly lead?: LeadView
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {open ? (
        <LeadForm
          {...(lead ? { lead } : {})}
          onDone={() => {
            onOpenChange(false)
          }}
        />
      ) : null}
    </Dialog>
  )
}

function LeadForm({ lead, onDone }: { readonly lead?: LeadView; readonly onDone: () => void }) {
  const navigate = useNavigate()
  const isAdmin = useActingUser()?.role === 'org_admin'
  const form = useForm(() => ({
    first_name: lead?.first_name ?? '',
    last_name: lead?.last_name ?? '',
    email: lead?.email ?? '',
    phone: lead?.phone ?? '',
    company_name: lead?.company_name ?? '',
    job_title: lead?.job_title ?? '',
    source: lead?.source ?? '',
    industry: lead?.industry ?? '',
    company_size: lead?.company_size ?? '',
    estimated_budget: lead?.estimated_budget ?? '',
    timeline: lead?.timeline ?? 'unknown',
    decision_maker: lead?.decision_maker ?? 'unknown',
    requirements: lead?.requirements ?? '',
    notes: lead?.notes ?? '',
    owner_id: '',
  }))

  const save = useCrmMutation({
    mutationFn: (input: LeadInput) =>
      lead
        ? crmApi.leads.update(lead.id, { ...input, expected_updated_at: lead.updated_at })
        : crmApi.leads.create(input),
    success: (result) =>
      result.warnings.length
        ? `${lead ? 'Lead updated' : 'Lead created'}. ${result.warnings.map((w) => w.message).join(' ')}`
        : lead
          ? 'Lead updated'
          : 'Lead created',
    onSuccess: (result) => {
      onDone()
      if (!lead) void navigate(`/leads/${result.data.id}`)
    },
  })

  function submit(event: SyntheticEvent) {
    event.preventDefault()
    const v = form.validate(leadSchema)
    if (!v) return
    const input: LeadInput = {
      first_name: v.first_name,
      last_name: v.last_name,
      email: nullable(v.email),
      phone: nullable(v.phone),
      company_name: nullable(v.company_name),
      job_title: nullable(v.job_title),
      source: v.source,
      industry: nullable(v.industry),
      company_size: (v.company_size || null) as CompanySize | null,
      estimated_budget: nullable(v.estimated_budget),
      timeline: v.timeline,
      decision_maker: v.decision_maker,
      requirements: nullable(v.requirements),
      notes: nullable(v.notes),
    }
    if (!lead && v.owner_id) input.owner_id = v.owner_id
    save.mutate(input, {
      onError: (error) => {
        form.serverErrors(error)
      },
    })
  }

  const t = (name: Parameters<typeof form.text>[0]) => form.text(name)
  return (
    <DialogContent
      size="lg"
      title={lead ? `Edit ${fullName(lead)}` : 'New lead'}
      description={formHint('A name, a source, and an email or phone are required.')}
      footer={
        <>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button type="submit" form="lead-form" disabled={save.isPending}>
            {save.isPending ? 'Saving…' : lead ? 'Save changes' : 'Create lead'}
          </Button>
        </>
      }
    >
      <form id="lead-form" noValidate onSubmit={submit} className="space-y-6">
        <FormSection title="Contact details">
          <FormGrid>
            <Field label="First name" required error={form.errors['first_name']}>
              {(p) => <Input {...p} {...t('first_name')} maxLength={60} autoComplete="off" />}
            </Field>
            <Field label="Last name" required error={form.errors['last_name']}>
              {(p) => <Input {...p} {...t('last_name')} maxLength={60} autoComplete="off" />}
            </Field>
            <Field label="Email" error={form.errors['email']}>
              {(p) => <Input {...p} type="email" {...t('email')} autoComplete="off" />}
            </Field>
            <Field label="Phone" error={form.errors['phone']}>
              {(p) => <Input {...p} type="tel" {...t('phone')} autoComplete="off" />}
            </Field>
            <Field label="Company name" error={form.errors['company_name']}>
              {(p) => <Input {...p} {...t('company_name')} maxLength={120} />}
            </Field>
            <Field label="Job title" error={form.errors['job_title']}>
              {(p) => <Input {...p} {...t('job_title')} maxLength={100} />}
            </Field>
          </FormGrid>
        </FormSection>
        <FormSection title="Qualification">
          <FormGrid>
            <Field label="Source" required error={form.errors['source']}>
              {(p) => (
                <Select {...p} {...t('source')}>
                  <option value="">Choose a source</option>
                  {labelled(LEAD_SOURCES, LEAD_SOURCE_LABELS).map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label="Industry" error={form.errors['industry']}>
              {(p) => <Input {...p} {...t('industry')} maxLength={60} />}
            </Field>
            <Field label="Company size" error={form.errors['company_size']}>
              {(p) => (
                <Select {...p} {...t('company_size')}>
                  <option value="">Not known</option>
                  {labelled(COMPANY_SIZES, COMPANY_SIZE_LABELS).map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field
              label={`Estimated budget (${currencyCode()})`}
              error={form.errors['estimated_budget']}
            >
              {(p) => <Input {...p} inputMode="decimal" {...t('estimated_budget')} />}
            </Field>
            <Field label="Timeline" error={form.errors['timeline']}>
              {(p) => (
                <Select {...p} {...t('timeline')}>
                  {labelled(LEAD_TIMELINES, TIMELINE_LABELS).map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label="Decision maker" error={form.errors['decision_maker']}>
              {(p) => (
                <Select {...p} {...t('decision_maker')}>
                  {labelled(DECISION_MAKERS, DECISION_MAKER_LABELS).map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
          </FormGrid>
          <Field label="Requirements" error={form.errors['requirements']}>
            {(p) => <Textarea {...p} {...t('requirements')} rows={3} />}
          </Field>
          <Field label="Notes" error={form.errors['notes']}>
            {(p) => <Textarea {...p} {...t('notes')} rows={3} />}
          </Field>
        </FormSection>
        {!lead && isAdmin ? (
          <FormSection title="Ownership">
            <Field label="Owner" hint="Defaults to you." error={form.errors['owner_id']}>
              {(p) => (
                <UserPicker
                  {...p}
                  emptyLabel="Me"
                  value={form.values.owner_id}
                  onChange={(value) => {
                    form.set('owner_id', value)
                  }}
                />
              )}
            </Field>
          </FormSection>
        ) : null}
      </form>
    </DialogContent>
  )
}

// ------------------------------------------------------------------ status

export function StatusDialog({
  lead,
  open,
  onOpenChange,
}: {
  readonly lead: LeadView
  readonly open: boolean
  readonly onOpenChange: (open: boolean) => void
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {open ? (
        <StatusForm
          lead={lead}
          onDone={() => {
            onOpenChange(false)
          }}
        />
      ) : null}
    </Dialog>
  )
}

function StatusForm({ lead, onDone }: { readonly lead: LeadView; readonly onDone: () => void }) {
  const options = LEAD_TRANSITIONS[lead.status]
  const [status, setStatus] = useState<LeadStatus | ''>(options[0] ?? '')
  const [reason, setReason] = useState(lead.lost_reason ?? '')
  const [errors, setErrors] = useState<Readonly<Record<string, string>>>({})
  const change = useCrmMutation({
    mutationFn: () =>
      crmApi.leads.changeStatus(lead.id, {
        status: status as LeadStatus,
        lost_reason: status === 'lost' ? reason.trim() : null,
        expected_updated_at: lead.updated_at,
      }),
    success: `Status changed to ${status ? LEAD_STATUS_LABELS[status] : ''}`,
    onSuccess: onDone,
  })

  function submit(event: SyntheticEvent) {
    event.preventDefault()
    if (!status) {
      setErrors({ status: 'Choose the new status.' })
      return
    }
    if (status === 'lost' && !reason.trim()) {
      setErrors({ lost_reason: 'Enter why the lead was lost.' })
      return
    }
    change.mutate(undefined)
  }

  return (
    <DialogContent
      size="sm"
      title="Change status"
      description={`Currently ${LEAD_STATUS_LABELS[lead.status]}.`}
      footer={
        <>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button
            type="submit"
            form="status-form"
            disabled={change.isPending}
            variant={status === 'lost' ? 'destructive' : 'default'}
          >
            {change.isPending ? 'Saving…' : status === 'lost' ? 'Mark as lost' : 'Change status'}
          </Button>
        </>
      }
    >
      <form id="status-form" noValidate onSubmit={submit} className="space-y-4">
        <Field label="New status" required error={errors['status']}>
          {(p) => (
            <Select
              {...p}
              value={status}
              onChange={(event) => {
                setStatus(event.target.value as LeadStatus)
                setErrors({})
              }}
            >
              {options.map((s) => (
                <option key={s} value={s}>
                  {LEAD_STATUS_LABELS[s]}
                </option>
              ))}
            </Select>
          )}
        </Field>
        {status === 'lost' ? (
          <Field label="Lost reason" required error={errors['lost_reason']}>
            {(p) => (
              <Textarea
                {...p}
                value={reason}
                maxLength={500}
                rows={3}
                onChange={(event) => {
                  setReason(event.target.value)
                  setErrors({})
                }}
              />
            )}
          </Field>
        ) : null}
        <p className="text-xs text-muted-foreground">
          Only a Qualified lead can be converted; a lead becomes Qualified from Contacted.
        </p>
      </form>
    </DialogContent>
  )
}

// ------------------------------------------------------------------ conversion

const conversionSchema = z
  .object({
    customer_action: z.enum(['use_lead_customer', 'link', 'create', 'none']),
    customer_id: z.string(),
    customer_name: z.string().trim().max(120, 'At most 120 characters.'),
    contact_action: z.enum(['create', 'link']),
    contact_id: z.string(),
    create_deal: z.boolean(),
    deal_name: z.string().trim().max(120, 'At most 120 characters.'),
    deal_value: z.string(),
    deal_stage: z.string(),
    deal_close: z.string(),
  })
  .superRefine((v, ctx) => {
    const issue = (path: string, message: string) => {
      ctx.addIssue({ code: 'custom', path: [path], message })
    }
    if (v.customer_action === 'link' && !v.customer_id) issue('customer_id', 'Choose a company.')
    if (v.customer_action === 'create' && !v.customer_name)
      issue('customer_name', 'Enter the company name.')
    if (v.contact_action === 'link' && !v.contact_id) issue('contact_id', 'Choose a contact.')
    if (v.create_deal) {
      if (!v.deal_name) issue('deal_name', 'Enter a deal name.')
      const money = requiredMoney.safeParse(v.deal_value)
      if (!money.success) issue('deal_value', money.error.issues[0]?.message ?? 'Enter an amount.')
      if (!v.deal_stage) issue('deal_stage', 'Choose a stage.')
      if (!v.deal_close) issue('deal_close', 'Choose an expected close date.')
    }
  })

export function ConvertDialog({
  lead,
  open,
  onOpenChange,
}: {
  readonly lead: LeadView
  readonly open: boolean
  readonly onOpenChange: (open: boolean) => void
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {open ? (
        <ConvertForm
          lead={lead}
          onDone={() => {
            onOpenChange(false)
          }}
        />
      ) : null}
    </Dialog>
  )
}

function inThirtyDays(): string {
  const date = new Date()
  date.setDate(date.getDate() + 30)
  return toDateInput(date)
}

function ConvertForm({ lead, onDone }: { readonly lead: LeadView; readonly onDone: () => void }) {
  const [formError, setFormError] = useState<string | null>(null)
  const form = useForm(() => ({
    customer_action: lead.customer ? 'use_lead_customer' : lead.company_name ? 'create' : 'none',
    customer_id: '',
    customer_name: lead.company_name ?? '',
    contact_action: 'create',
    contact_id: '',
    create_deal: true,
    deal_name: `${lead.company_name ?? fullName(lead)} – new deal`,
    deal_value: lead.estimated_budget ?? '',
    deal_stage: '',
    deal_close: inThirtyDays(),
  }))

  const convert = useCrmMutation({
    mutationFn: (input: ConversionInput) => crmApi.leads.convert(lead.id, input),
    success: (result) =>
      [
        `${fullName(lead)} converted`,
        result.data.customer ? `company ${result.data.customer.label}` : null,
        `contact ${result.data.contact.label}`,
        result.data.opportunity ? `deal ${result.data.opportunity.label}` : null,
      ]
        .filter(Boolean)
        .join(' · '),
    onSuccess: onDone,
  })

  function submit(event: SyntheticEvent) {
    event.preventDefault()
    setFormError(null)
    const v = form.validate(conversionSchema)
    if (!v) return
    const input: ConversionInput = {
      customer:
        v.customer_action === 'link'
          ? { action: 'link', customer_id: v.customer_id }
          : v.customer_action === 'create'
            ? {
                action: 'create',
                new: {
                  name: v.customer_name,
                  industry: lead.industry,
                  company_size: lead.company_size,
                },
              }
            : { action: v.customer_action },
      contact:
        v.contact_action === 'link'
          ? { action: 'link', contact_id: v.contact_id }
          : {
              action: 'create',
              new: {
                first_name: lead.first_name,
                last_name: lead.last_name,
                email: lead.email,
                phone: lead.phone,
                designation: lead.job_title,
              },
            },
      opportunity: v.create_deal
        ? {
            create: true,
            name: v.deal_name,
            value: v.deal_value.trim(),
            stage_id: v.deal_stage,
            expected_close_date: v.deal_close,
          }
        : { create: false },
      expected_updated_at: lead.updated_at,
    }
    convert.mutate(input, {
      onError: (error) => {
        const mapped = {
          'customer.action': 'customer_action',
          'customer.customer_id': 'customer_id',
          'customer.new.name': 'customer_name',
          'contact.contact_id': 'contact_id',
          'opportunity.name': 'deal_name',
          'opportunity.value': 'deal_value',
          'opportunity.stage_id': 'deal_stage',
          'opportunity.expected_close_date': 'deal_close',
        } as const
        form.serverErrors(error)
        form.setErrors((current) => {
          const next: Record<string, string> = {}
          for (const [key, message] of Object.entries(current)) {
            next[(mapped as Record<string, string>)[key] ?? key] = message
          }
          return next
        })
        setFormError('Nothing was saved: the lead, company, contact and deal are unchanged.')
      },
    })
  }

  const v = form.values
  const radio = (
    name: 'customer_action' | 'contact_action',
    value: string,
    label: string,
    hint?: string,
  ) => (
    <label className="flex items-start gap-2 text-sm text-foreground">
      <input
        type="radio"
        name={name}
        value={value}
        checked={v[name] === value}
        onChange={() => {
          form.set(name, value)
        }}
        className="mt-0.5 size-4 accent-primary"
      />
      <span>
        {label}
        {hint ? <span className="block text-xs text-muted-foreground">{hint}</span> : null}
      </span>
    </label>
  )

  return (
    <DialogContent
      size="lg"
      title={`Convert ${fullName(lead)}`}
      description="Creates or links a company and a contact, and optionally a deal, in one step. If any part fails, nothing is saved."
      footer={
        <>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button type="submit" form="convert-form" disabled={convert.isPending}>
            {convert.isPending ? 'Converting…' : 'Convert lead'}
          </Button>
        </>
      }
    >
      <form id="convert-form" noValidate onSubmit={submit} className="space-y-6">
        {formError ? <FormAlert>{formError}</FormAlert> : null}
        <FormSection title="Company">
          <div className="space-y-2" role="radiogroup" aria-label="Company">
            {lead.customer
              ? radio(
                  'customer_action',
                  'use_lead_customer',
                  `Use the lead's company: ${lead.customer.label}`,
                )
              : null}
            {radio('customer_action', 'create', 'Create a new company')}
            {radio('customer_action', 'link', 'Link an existing company')}
            {radio('customer_action', 'none', 'No company', 'The contact is an individual buyer.')}
          </div>
          {v.customer_action === 'create' ? (
            <Field label="Company name" required error={form.errors['customer_name']}>
              {(p) => <Input {...p} {...form.text('customer_name')} maxLength={120} />}
            </Field>
          ) : null}
          {v.customer_action === 'link' ? (
            <Field label="Company" required error={form.errors['customer_id']}>
              {(p) => (
                <CompanyPicker
                  {...p}
                  value={v.customer_id}
                  onChange={(value) => {
                    form.set('customer_id', value)
                  }}
                />
              )}
            </Field>
          ) : null}
          {form.errors['customer_action'] ? (
            <p className="text-xs font-medium text-destructive">{form.errors['customer_action']}</p>
          ) : null}
        </FormSection>
        <FormSection title="Contact">
          <div className="space-y-2" role="radiogroup" aria-label="Contact">
            {radio(
              'contact_action',
              'create',
              `Create contact ${fullName(lead)}`,
              'Uses the lead’s name, email, phone and job title.',
            )}
            {radio('contact_action', 'link', 'Link an existing contact')}
          </div>
          {v.contact_action === 'link' ? (
            <Field label="Contact" required error={form.errors['contact_id']}>
              {(p) => (
                <ContactPicker
                  {...p}
                  value={v.contact_id}
                  onChange={(value) => {
                    form.set('contact_id', value)
                  }}
                />
              )}
            </Field>
          ) : null}
        </FormSection>
        <FormSection title="Deal">
          <label className="flex items-center gap-2 text-sm text-foreground">
            <input
              type="checkbox"
              checked={v.create_deal}
              onChange={(event) => {
                form.set('create_deal', event.target.checked)
              }}
              className="size-4 accent-primary"
            />
            Create a deal
          </label>
          {v.create_deal ? (
            <FormGrid>
              <Field label="Deal name" required error={form.errors['deal_name']}>
                {(p) => <Input {...p} {...form.text('deal_name')} maxLength={120} />}
              </Field>
              <Field label={`Value (${currencyCode()})`} required error={form.errors['deal_value']}>
                {(p) => <Input {...p} inputMode="decimal" {...form.text('deal_value')} />}
              </Field>
              <Field label="Stage" required error={form.errors['deal_stage']}>
                {(p) => (
                  <StagePicker
                    {...p}
                    types={['open']}
                    value={v.deal_stage}
                    onChange={(value) => {
                      form.set('deal_stage', value)
                    }}
                  />
                )}
              </Field>
              <Field label="Expected close date" required error={form.errors['deal_close']}>
                {(p) => <Input {...p} type="date" {...form.text('deal_close')} />}
              </Field>
            </FormGrid>
          ) : null}
        </FormSection>
      </form>
    </DialogContent>
  )
}
