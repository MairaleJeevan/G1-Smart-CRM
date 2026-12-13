import type { LeadSource, LeadStatus } from './api'

export const STATUS_LABELS: Readonly<Record<LeadStatus, string>> = {
  new: 'New',
  contacted: 'Contacted',
  qualified: 'Qualified',
  unqualified: 'Unqualified',
  lost: 'Lost',
  converted: 'Converted',
}

export const SOURCE_LABELS: Readonly<Record<LeadSource, string>> = {
  website: 'Website',
  referral: 'Referral',
  event: 'Event',
  cold_call: 'Cold call',
  social_media: 'Social media',
  advertisement: 'Advertisement',
  import: 'Import',
  other: 'Other',
}

const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })
const dateOnly = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' })

/** A backend timestamp in the viewer's locale and time zone; the raw value if unparsable. */
export function formatDateTime(value: string, withTime = true): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return (withTime ? dateTime : dateOnly).format(date)
}

export function fullName(lead: { readonly first_name: string; readonly last_name: string }) {
  return `${lead.first_name} ${lead.last_name}`
}
