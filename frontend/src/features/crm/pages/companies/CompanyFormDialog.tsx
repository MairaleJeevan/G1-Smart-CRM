import type { SyntheticEvent } from 'react'
import { useNavigate } from 'react-router'
import { z } from 'zod'

import { Button } from '@/components/ui/button'
import { Dialog, DialogClose, DialogContent } from '@/components/ui/dialog'
import { Input, Select, Textarea } from '@/components/ui/input'

import { crmApi, type CustomerInput } from '../../api/client'
import { useCrmMutation, useDemoInfo } from '../../api/hooks'
import { COMPANY_SIZES, type CompanySize, type CustomerView } from '../../api/schemas'
import { COMPANY_SIZE_LABELS, labelled, nullable } from '../../format'
import { Field, FormGrid } from '../../ui/form'
import { UserPicker } from '../../ui/pickers'
import { useForm } from '../../ui/use-form'
import {
  optionalEmail,
  optionalPhone,
  optionalText,
  optionalUrl,
  requiredText,
} from '../../ui/validation'

const schema = z.object({
  name: requiredText(120, 'Enter the company name.'),
  industry: optionalText(60),
  website: optionalUrl,
  business_email: optionalEmail,
  phone: optionalPhone,
  address: optionalText(300),
  company_size: z.string(),
  notes: optionalText(5000),
  owner_id: z.string(),
})

export function CompanyFormDialog({
  open,
  onOpenChange,
  company,
}: {
  readonly open: boolean
  readonly onOpenChange: (open: boolean) => void
  readonly company?: CustomerView
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {open ? (
        <CompanyForm
          {...(company ? { company } : {})}
          onDone={() => {
            onOpenChange(false)
          }}
        />
      ) : null}
    </Dialog>
  )
}

function CompanyForm({
  company,
  onDone,
}: {
  readonly company?: CustomerView
  readonly onDone: () => void
}) {
  const navigate = useNavigate()
  const info = useDemoInfo()
  const form = useForm(() => ({
    name: company?.name ?? '',
    industry: company?.industry ?? '',
    website: company?.website ?? '',
    business_email: company?.business_email ?? '',
    phone: company?.phone ?? '',
    address: company?.address ?? '',
    company_size: company?.company_size ?? '',
    notes: company?.notes ?? '',
    owner_id: '',
  }))

  const save = useCrmMutation({
    mutationFn: (input: CustomerInput) =>
      company
        ? crmApi.customers.update(company.id, { ...input, expected_updated_at: company.updated_at })
        : crmApi.customers.create(input),
    success: (result) =>
      [
        company ? 'Company updated' : 'Company created',
        ...result.warnings.map((w) => w.message),
      ].join('. '),
    onSuccess: (result) => {
      onDone()
      if (!company) void navigate(`/companies/${result.data.id}`)
    },
  })

  function submit(event: SyntheticEvent) {
    event.preventDefault()
    const v = form.validate(schema)
    if (!v) return
    const input: CustomerInput = {
      name: v.name,
      industry: nullable(v.industry),
      website: nullable(v.website),
      business_email: nullable(v.business_email),
      phone: nullable(v.phone),
      address: nullable(v.address),
      company_size: (v.company_size || null) as CompanySize | null,
      notes: nullable(v.notes),
    }
    if (!company && v.owner_id) input.owner_id = v.owner_id
    save.mutate(input, {
      onError: (error) => {
        form.serverErrors(error)
      },
    })
  }

  return (
    <DialogContent
      size="lg"
      title={company ? `Edit ${company.name}` : 'New company'}
      description="Fictional demo data only. Mark demo company names with “(demo)”."
      footer={
        <>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button type="submit" form="company-form" disabled={save.isPending}>
            {save.isPending ? 'Saving…' : company ? 'Save changes' : 'Create company'}
          </Button>
        </>
      }
    >
      <form id="company-form" noValidate onSubmit={submit} className="space-y-4">
        <Field label="Name" required error={form.errors['name']}>
          {(p) => <Input {...p} {...form.text('name')} maxLength={120} />}
        </Field>
        <FormGrid>
          <Field label="Industry" error={form.errors['industry']}>
            {(p) => <Input {...p} {...form.text('industry')} maxLength={60} />}
          </Field>
          <Field label="Company size" error={form.errors['company_size']}>
            {(p) => (
              <Select {...p} {...form.text('company_size')}>
                <option value="">Not known</option>
                {labelled(COMPANY_SIZES, COMPANY_SIZE_LABELS).map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field label="Website" error={form.errors['website']}>
            {(p) => <Input {...p} {...form.text('website')} placeholder="example.com" />}
          </Field>
          <Field label="Business email" error={form.errors['business_email']}>
            {(p) => <Input {...p} type="email" {...form.text('business_email')} />}
          </Field>
          <Field label="Phone" error={form.errors['phone']}>
            {(p) => <Input {...p} type="tel" {...form.text('phone')} />}
          </Field>
          {!company && info.data?.acting_user.role === 'org_admin' ? (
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
          ) : null}
        </FormGrid>
        <Field label="Address" error={form.errors['address']}>
          {(p) => <Textarea {...p} {...form.text('address')} rows={2} maxLength={300} />}
        </Field>
        <Field label="Notes" error={form.errors['notes']}>
          {(p) => <Textarea {...p} {...form.text('notes')} rows={3} />}
        </Field>
      </form>
    </DialogContent>
  )
}
