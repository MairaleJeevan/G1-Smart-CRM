import { useId, type ReactNode } from 'react'

import { Select } from '@/components/ui/input'

import {
  useAssignableUsers,
  useContacts,
  useCustomers,
  useLeads,
  useOpportunities,
  useStages,
} from '../api/hooks'
import type { StageType } from '../api/schemas'
import { ROLE_LABELS, fullName } from '../format'
import type { ControlProps } from './form'
import { OptionsLoadError } from './load-state'
import { describedBy, optionsPlaceholder, type OptionsQuery } from './options'

interface PickerProps extends ControlProps {
  readonly value: string
  readonly onChange: (value: string) => void
  /** Label of the empty choice; omit to require a value. */
  readonly emptyLabel?: string
  readonly disabled?: boolean
}

interface PickerSelectProps {
  readonly props: PickerProps
  readonly query: OptionsQuery
  /** Plural noun for the loading and error texts, for example "users". */
  readonly what: string
  /** Empty-choice label once loaded, unless `props.emptyLabel` is given. */
  readonly choose: string
  readonly children: ReactNode
}

/**
 * The select of every picker. While its options load it is disabled and says so; if they
 * fail it stays usable and shows the failure with a retry (never an empty list).
 */
function PickerSelect({ props, query, what, choose, children }: PickerSelectProps) {
  const errorId = `${useId()}-options-error`
  const { value, onChange } = props
  return (
    <div className="flex flex-col gap-1">
      <Select
        id={props.id}
        aria-invalid={props['aria-invalid']}
        aria-describedby={describedBy(
          props['aria-describedby'],
          query.isError ? errorId : undefined,
        )}
        required={props.required}
        value={value}
        onChange={(event) => {
          onChange(event.target.value)
        }}
        disabled={props.disabled === true || query.isPending}
      >
        <option value="">{optionsPlaceholder(query, what, choose, props.emptyLabel)}</option>
        {children}
      </Select>
      {query.isError ? <OptionsLoadError id={errorId} what={what} query={query} /> : null}
    </div>
  )
}

/** Users the acting user may assign records (or tasks) to (LLD 3.8.4 assignable). */
export function UserPicker(props: PickerProps & { readonly purpose?: 'record' | 'task' }) {
  const { purpose = 'record', ...rest } = props
  const users = useAssignableUsers(purpose)
  return (
    <PickerSelect props={rest} query={users} what="users" choose="Choose a user">
      {(users.data ?? []).map((user) => (
        <option key={user.id} value={user.id}>
          {user.full_name} · {ROLE_LABELS[user.role]}
        </option>
      ))}
    </PickerSelect>
  )
}

export function CompanyPicker(props: PickerProps) {
  const companies = useCustomers({ page_size: 100, sort: 'name' })
  return (
    <PickerSelect props={props} query={companies} what="companies" choose="Choose a company">
      {(companies.data?.data ?? []).map((company) => (
        <option key={company.id} value={company.id}>
          {company.name}
        </option>
      ))}
    </PickerSelect>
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
    <PickerSelect props={rest} query={contacts} what="contacts" choose="Choose a contact">
      {(contacts.data?.data ?? []).map((contact) => (
        <option key={contact.id} value={contact.id}>
          {fullName(contact)}
          {contact.customer ? ` · ${contact.customer.label}` : ''}
        </option>
      ))}
    </PickerSelect>
  )
}

export function LeadPicker(props: PickerProps) {
  const leads = useLeads({ page_size: 100, sort: 'name' })
  return (
    <PickerSelect props={props} query={leads} what="leads" choose="Choose a lead">
      {(leads.data?.data ?? []).map((lead) => (
        <option key={lead.id} value={lead.id}>
          {fullName(lead)}
          {lead.company_name ? ` · ${lead.company_name}` : ''}
        </option>
      ))}
    </PickerSelect>
  )
}

/** Pipeline stages in order, optionally limited to some stage types. */
export function StagePicker(props: PickerProps & { readonly types?: readonly StageType[] }) {
  const { types, ...rest } = props
  const stages = useStages()
  const shown = (stages.data ?? []).filter((stage) => !types || types.includes(stage.type))
  return (
    <PickerSelect props={rest} query={stages} what="stages" choose="Choose a stage">
      {shown.map((stage) => (
        <option key={stage.id} value={stage.id}>
          {stage.name}
        </option>
      ))}
    </PickerSelect>
  )
}

export function DealPicker(props: PickerProps) {
  const deals = useOpportunities({ page_size: 100, sort: 'name' })
  return (
    <PickerSelect props={props} query={deals} what="deals" choose="Choose a deal">
      {(deals.data?.data ?? []).map((deal) => (
        <option key={deal.id} value={deal.id}>
          {deal.name}
        </option>
      ))}
    </PickerSelect>
  )
}
