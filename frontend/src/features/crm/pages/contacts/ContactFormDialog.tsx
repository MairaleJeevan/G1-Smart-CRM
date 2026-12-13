import type { SyntheticEvent } from 'react'
import { useNavigate } from 'react-router'
import { z } from 'zod'

import { Button } from '@/components/ui/button'
import { Dialog, DialogClose, DialogContent } from '@/components/ui/dialog'
import { Input, Textarea } from '@/components/ui/input'

import { crmApi, type ContactInput } from '../../api/client'
import { useCrmMutation, useDemoInfo } from '../../api/hooks'
import type { ContactView } from '../../api/schemas'
import { fullName, nullable } from '../../format'
import { Field, FormGrid } from '../../ui/form'
import { CompanyPicker, UserPicker } from '../../ui/pickers'
import { useForm } from '../../ui/use-form'
import { optionalEmail, optionalPhone, optionalText, requiredText } from '../../ui/validation'

const schema = z
  .object({
    first_name: requiredText(60, 'Enter a first name.'),
    last_name: requiredText(60, 'Enter a last name.'),
    email: optionalEmail,
    phone: optionalPhone,
    designation: optionalText(100),
    customer_id: z.string(),
    notes: optionalText(5000),
    owner_id: z.string(),
  })
  .refine((v) => v.email.trim() !== '' || v.phone.trim() !== '', {
    path: ['email'],
    error: 'Enter an email or a phone.',
  })

interface ContactFormDialogProps {
  readonly open: boolean
  readonly onOpenChange: (open: boolean) => void
  readonly contact?: ContactView
  /** Preselects the company (from a company page). */
  readonly companyId?: string
  /** Stay on the current page after creating, instead of opening the new contact. */
  readonly stay?: boolean
}

export function ContactFormDialog({ open, onOpenChange, ...props }: ContactFormDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {open ? (
        <ContactForm
          {...props}
          onDone={() => {
            onOpenChange(false)
          }}
        />
      ) : null}
    </Dialog>
  )
}

function ContactForm({
  contact,
  companyId,
  stay = false,
  onDone,
}: Omit<ContactFormDialogProps, 'open' | 'onOpenChange'> & { readonly onDone: () => void }) {
  const navigate = useNavigate()
  const info = useDemoInfo()
  const form = useForm(() => ({
    first_name: contact?.first_name ?? '',
    last_name: contact?.last_name ?? '',
    email: contact?.email ?? '',
    phone: contact?.phone ?? '',
    designation: contact?.designation ?? '',
    customer_id: contact?.customer?.id ?? companyId ?? '',
    notes: contact?.notes ?? '',
    owner_id: '',
  }))

  const save = useCrmMutation({
    mutationFn: (input: ContactInput) =>
      contact
        ? crmApi.contacts.update(contact.id, { ...input, expected_updated_at: contact.updated_at })
        : crmApi.contacts.create(input),
    success: (result) =>
      [
        contact ? 'Contact updated' : 'Contact created',
        ...result.warnings.map((w) => w.message),
      ].join('. '),
    onSuccess: (result) => {
      onDone()
      if (!contact && !stay) void navigate(`/contacts/${result.data.id}`)
    },
  })

  function submit(event: SyntheticEvent) {
    event.preventDefault()
    const v = form.validate(schema)
    if (!v) return
    const input: ContactInput = {
      first_name: v.first_name,
      last_name: v.last_name,
      email: nullable(v.email),
      phone: nullable(v.phone),
      designation: nullable(v.designation),
      customer_id: v.customer_id || null,
      notes: nullable(v.notes),
    }
    if (!contact && v.owner_id) input.owner_id = v.owner_id
    save.mutate(input, {
      onError: (error) => {
        form.serverErrors(error)
      },
    })
  }

  return (
    <DialogContent
      size="lg"
      title={contact ? `Edit ${fullName(contact)}` : 'New contact'}
      description="Fictional demo data only: do not enter real personal information."
      footer={
        <>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button type="submit" form="contact-form" disabled={save.isPending}>
            {save.isPending ? 'Saving…' : contact ? 'Save changes' : 'Create contact'}
          </Button>
        </>
      }
    >
      <form id="contact-form" noValidate onSubmit={submit} className="space-y-4">
        <FormGrid>
          <Field label="First name" required error={form.errors['first_name']}>
            {(p) => <Input {...p} {...form.text('first_name')} maxLength={60} autoComplete="off" />}
          </Field>
          <Field label="Last name" required error={form.errors['last_name']}>
            {(p) => <Input {...p} {...form.text('last_name')} maxLength={60} autoComplete="off" />}
          </Field>
          <Field label="Email" error={form.errors['email']}>
            {(p) => <Input {...p} type="email" {...form.text('email')} autoComplete="off" />}
          </Field>
          <Field label="Phone" error={form.errors['phone']}>
            {(p) => <Input {...p} type="tel" {...form.text('phone')} autoComplete="off" />}
          </Field>
          <Field label="Designation" error={form.errors['designation']}>
            {(p) => <Input {...p} {...form.text('designation')} maxLength={100} />}
          </Field>
          <Field
            label="Company"
            error={form.errors['customer_id']}
            hint="Leave empty for an individual buyer."
          >
            {(p) => (
              <CompanyPicker
                {...p}
                emptyLabel="No company (individual)"
                value={form.values.customer_id}
                onChange={(value) => {
                  form.set('customer_id', value)
                }}
              />
            )}
          </Field>
          {!contact && info.data?.acting_user.role === 'org_admin' ? (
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
        <Field label="Notes" error={form.errors['notes']}>
          {(p) => <Textarea {...p} {...form.text('notes')} rows={3} />}
        </Field>
      </form>
    </DialogContent>
  )
}
