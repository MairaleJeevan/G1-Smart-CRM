import { Select } from '@/components/ui/input'

import {
  useAssignableUsers,
  useContacts,
  useCustomers,
  useLeads,
  useOpportunities,
  useStages,
} from '../api/hooks'
import type { RelatedType, StageType } from '../api/schemas'
import { RECORD_TYPE_LABELS, ROLE_LABELS, fullName } from '../format'
import { Field, FormGrid, type ControlProps } from './form'

interface PickerProps extends ControlProps {
  readonly value: string
  readonly onChange: (value: string) => void
  /** Label of the empty choice; omit to require a value. */
  readonly emptyLabel?: string
  readonly disabled?: boolean
}

function bind(props: PickerProps) {
  const { value, onChange } = props
  return {
    id: props.id,
    'aria-invalid': props['aria-invalid'],
    'aria-describedby': props['aria-describedby'],
    required: props.required,
    value,
    onChange: (event: { target: { value: string } }) => {
      onChange(event.target.value)
    },
  }
}

/** Users the acting user may assign records (or tasks) to (LLD 3.8.4 assignable). */
export function UserPicker(props: PickerProps & { readonly purpose?: 'record' | 'task' }) {
  const { purpose = 'record', ...rest } = props
  const users = useAssignableUsers(purpose)
  return (
    <Select {...bind(rest)} disabled={rest.disabled === true || users.isPending}>
      <option value="">
        {rest.emptyLabel ?? (users.isPending ? 'Loading users…' : 'Choose a user')}
      </option>
      {(users.data ?? []).map((user) => (
        <option key={user.id} value={user.id}>
          {user.full_name} · {ROLE_LABELS[user.role]}
        </option>
      ))}
    </Select>
  )
}

export function CompanyPicker(props: PickerProps) {
  const companies = useCustomers({ page_size: 100, sort: 'name' })
  return (
    <Select {...bind(props)} disabled={props.disabled === true || companies.isPending}>
      <option value="">{props.emptyLabel ?? 'Choose a company'}</option>
      {(companies.data?.data ?? []).map((company) => (
        <option key={company.id} value={company.id}>
          {company.name}
        </option>
      ))}
    </Select>
  )
}

export function ContactPicker(props: PickerProps & { readonly companyId?: string }) {
  const { companyId, ...rest } = props
  const contacts = useContacts({
    page_size: 100,
    sort: 'name',
    ...(companyId ? { customer_id: companyId } : {}),
  })
  return (
    <Select {...bind(rest)} disabled={rest.disabled === true || contacts.isPending}>
      <option value="">{rest.emptyLabel ?? 'Choose a contact'}</option>
      {(contacts.data?.data ?? []).map((contact) => (
        <option key={contact.id} value={contact.id}>
          {fullName(contact)}
          {contact.customer ? ` · ${contact.customer.label}` : ''}
        </option>
      ))}
    </Select>
  )
}

export function LeadPicker(props: PickerProps) {
  const leads = useLeads({ page_size: 100, sort: 'name' })
  return (
    <Select {...bind(props)} disabled={props.disabled === true || leads.isPending}>
      <option value="">{props.emptyLabel ?? 'Choose a lead'}</option>
      {(leads.data?.data ?? []).map((lead) => (
        <option key={lead.id} value={lead.id}>
          {fullName(lead)}
          {lead.company_name ? ` · ${lead.company_name}` : ''}
        </option>
      ))}
    </Select>
  )
}

/** Pipeline stages in order, optionally limited to some stage types. */
export function StagePicker(props: PickerProps & { readonly types?: readonly StageType[] }) {
  const { types, ...rest } = props
  const stages = useStages()
  const shown = (stages.data ?? []).filter((stage) => !types || types.includes(stage.type))
  return (
    <Select {...bind(rest)} disabled={rest.disabled === true || stages.isPending}>
      <option value="">{rest.emptyLabel ?? 'Choose a stage'}</option>
      {shown.map((stage) => (
        <option key={stage.id} value={stage.id}>
          {stage.name}
        </option>
      ))}
    </Select>
  )
}

export function DealPicker(props: PickerProps) {
  const deals = useOpportunities({ page_size: 100, sort: 'name' })
  return (
    <Select {...bind(props)} disabled={props.disabled === true || deals.isPending}>
      <option value="">{props.emptyLabel ?? 'Choose a deal'}</option>
      {(deals.data?.data ?? []).map((deal) => (
        <option key={deal.id} value={deal.id}>
          {deal.name}
        </option>
      ))}
    </Select>
  )
}

const RELATED_TYPES: readonly RelatedType[] = ['lead', 'contact', 'customer', 'opportunity']

const RELATED_PICKERS = {
  lead: LeadPicker,
  contact: ContactPicker,
  customer: CompanyPicker,
  opportunity: DealPicker,
} as const

/** Chooses the record a task or activity belongs to: its type, then the record. */
export function RelatedFields({
  type,
  id,
  onChange,
  errors,
  required = false,
}: {
  readonly type: RelatedType | ''
  readonly id: string
  readonly onChange: (type: RelatedType | '', id: string) => void
  readonly errors: Readonly<Record<string, string>>
  readonly required?: boolean
}) {
  const Picker = type ? RELATED_PICKERS[type] : null
  return (
    <FormGrid>
      <Field
        label="Related to"
        required={required}
        error={errors['related_type'] ?? errors['related.type']}
      >
        {(props) => (
          <Select
            {...props}
            value={type}
            onChange={(event) => {
              onChange(event.target.value as RelatedType | '', '')
            }}
          >
            <option value="">{required ? 'Choose a record type' : 'None'}</option>
            {RELATED_TYPES.map((t) => (
              <option key={t} value={t}>
                {RECORD_TYPE_LABELS[t]}
              </option>
            ))}
          </Select>
        )}
      </Field>
      {type && Picker ? (
        <Field
          label={RECORD_TYPE_LABELS[type]}
          required
          error={errors['related_id'] ?? errors['related.id'] ?? errors['related']}
        >
          {(props) => (
            <Picker
              {...props}
              value={id}
              onChange={(value) => {
                onChange(type, value)
              }}
            />
          )}
        </Field>
      ) : null}
    </FormGrid>
  )
}
