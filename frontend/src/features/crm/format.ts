/** Labels and formatting for the demo CRM. Every enum shown to people has a label here. */
import type {
  ActivityType,
  CompanySize,
  DecisionMaker,
  LeadSource,
  LeadStatus,
  LeadTimeline,
  RangeName,
  RecordType,
  Role,
  StageType,
  TaskPriority,
  TaskStatus,
} from './api/schemas'
import { env } from '@/config/env'
import { sessionStore } from '@/features/auth/session-store'

import { ROLES } from './api/schemas'

export const LEAD_STATUS_LABELS: Readonly<Record<LeadStatus, string>> = {
  new: 'New',
  contacted: 'Contacted',
  qualified: 'Qualified',
  unqualified: 'Unqualified',
  lost: 'Lost',
  converted: 'Converted',
}

export const LEAD_SOURCE_LABELS: Readonly<Record<LeadSource, string>> = {
  website: 'Website',
  referral: 'Referral',
  event: 'Event',
  cold_call: 'Cold call',
  social_media: 'Social media',
  advertisement: 'Advertisement',
  import: 'Import',
  other: 'Other',
}

export const COMPANY_SIZE_LABELS: Readonly<Record<CompanySize, string>> = {
  '1-10': '1–10 employees',
  '11-50': '11–50 employees',
  '51-200': '51–200 employees',
  '201-1000': '201–1,000 employees',
  '1000+': 'More than 1,000 employees',
}

export const TIMELINE_LABELS: Readonly<Record<LeadTimeline, string>> = {
  within_1_month: 'Within 1 month',
  '1_3_months': '1–3 months',
  '3_6_months': '3–6 months',
  '6_plus_months': 'More than 6 months',
  unknown: 'Unknown',
}

export const DECISION_MAKER_LABELS: Readonly<Record<DecisionMaker, string>> = {
  yes: 'Yes',
  no: 'No',
  unknown: 'Unknown',
}

export const RECORD_TYPE_LABELS: Readonly<Record<RecordType, string>> = {
  lead: 'Lead',
  contact: 'Contact',
  customer: 'Company',
  opportunity: 'Deal',
  task: 'Task',
}

export const RECORD_PATHS: Readonly<Record<RecordType, string>> = {
  lead: '/leads',
  contact: '/contacts',
  customer: '/companies',
  opportunity: '/deals',
  task: '/tasks',
}

export const STAGE_TYPE_LABELS: Readonly<Record<StageType, string>> = {
  open: 'Open',
  won: 'Won',
  lost: 'Lost',
}

export const TASK_PRIORITY_LABELS: Readonly<Record<TaskPriority, string>> = {
  low: 'Low',
  medium: 'Medium',
  high: 'High',
  urgent: 'Urgent',
}

export const TASK_STATUS_LABELS: Readonly<Record<TaskStatus, string>> = {
  pending: 'Pending',
  in_progress: 'In progress',
  completed: 'Completed',
  cancelled: 'Cancelled',
}

export const ACTIVITY_TYPE_LABELS: Readonly<Record<ActivityType, string>> = {
  call: 'Call',
  meeting: 'Meeting',
  email: 'Email',
  note: 'Note',
  other: 'Other',
}

export const ROLE_LABELS: Readonly<Record<Role, string>> = {
  org_admin: 'Org Admin',
  sales_manager: 'Sales Manager',
  sales_executive: 'Sales Executive',
  viewer: 'Viewer',
}

export const RANGE_LABELS: Readonly<Record<RangeName, string>> = {
  this_month: 'This month',
  last_month: 'Last month',
  this_quarter: 'This quarter',
  this_year: 'This year',
  custom: 'Custom range',
}

export const AUDIT_ACTION_LABELS: Readonly<Record<string, string>> = {
  created: 'Created',
  updated: 'Updated',
  status_changed: 'Status changed',
  stage_changed: 'Stage changed',
  assigned: 'Owner changed',
  converted: 'Converted',
  archived: 'Archived',
  restored: 'Restored',
}

/** Labels for audit field names; others are shown with underscores as spaces. */
export function fieldLabel(field: string): string {
  const name = field.replace(/_id$/, '').replace(/_/g, ' ')
  return name.charAt(0).toUpperCase() + name.slice(1)
}

const dateTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })
const dateOnly = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' })

/** A backend timestamp in the viewer's locale and time zone; the raw value if unparsable. */
export function formatDateTime(value: string | null | undefined): string {
  if (!value) return '—'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : dateTime.format(date)
}

/** A date (`YYYY-MM-DD`) or timestamp as a calendar date. Dates are not shifted by time zone. */
export function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  const plain = /^\d{4}-\d{2}-\d{2}$/.exec(value)
  const date = plain ? new Date(`${value}T00:00:00`) : new Date(value)
  return Number.isNaN(date.getTime()) ? value : dateOnly.format(date)
}

const DEMO_CURRENCY = 'INR'

/** The line under a create form's title; the demo warns against real personal data. */
export function formHint(session: string): string {
  return env.authMode === 'demo'
    ? 'Fictional demo data only: do not enter real personal information.'
    : session
}

/** The organization's currency: amounts never carry one (LLD 3.3.3). */
export function currencyCode(): string {
  if (env.authMode === 'demo') return DEMO_CURRENCY
  return sessionStore.getState().organization?.currency ?? DEMO_CURRENCY
}

const moneyFormats = new Map<string, Intl.NumberFormat>()

function moneyFormat(compact: boolean): Intl.NumberFormat {
  const currency = currencyCode()
  const key = `${currency}:${String(compact)}`
  const known = moneyFormats.get(key)
  if (known) return known
  // Rupees are grouped in lakh and crore; other currencies follow the viewer's locale.
  const created = new Intl.NumberFormat(currency === 'INR' ? 'en-IN' : undefined, {
    style: 'currency',
    currency,
    maximumFractionDigits: compact ? 1 : 0,
    ...(compact ? { notation: 'compact' as const } : {}),
  })
  moneyFormats.set(key, created)
  return created
}

/** A decimal money string in the organization's currency. */
export function formatMoney(value: string | number | null | undefined, compact = false): string {
  if (value === null || value === undefined || value === '') return '—'
  const amount = typeof value === 'number' ? value : Number(value)
  if (Number.isNaN(amount)) return String(value)
  return moneyFormat(compact).format(amount)
}

/** A 0–1 ratio as a percentage; "—" when there is nothing to divide. */
export function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined) return '—'
  return `${String(Math.round(value * 1000) / 10)}%`
}

export function fullName(person: { readonly first_name: string; readonly last_name: string }) {
  return `${person.first_name} ${person.last_name}`
}

/** Initials for an avatar: the first letter of the first two words. */
export function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((word) => word.charAt(0).toUpperCase())
    .join('')
}

/** `YYYY-MM-DD` for a date input, in local time. */
export function toDateInput(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${String(date.getFullYear())}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

/** `YYYY-MM-DDTHH:mm` for a datetime-local input, in local time. */
export function toDateTimeInput(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${toDateInput(date)}T${pad(date.getHours())}:${pad(date.getMinutes())}`
}

/** A datetime-local value (local time) as an ISO timestamp with offset, for the API. */
export function fromDateTimeInput(value: string): string {
  return new Date(value).toISOString()
}

/** Empty or whitespace-only text becomes `null`, as the API expects for "no value". */
export function nullable(value: string): string | null {
  const trimmed = value.trim()
  return trimmed ? trimmed : null
}

/** Select options for an enum, in its declared order. */
export function labelled<T extends string>(
  values: readonly T[],
  labels: Readonly<Record<T, string>>,
): { readonly value: T; readonly label: string }[] {
  return values.map((value) => ({ value, label: labels[value] }))
}

/** A role name from the API, labelled; unknown values are shown as they are. */
export function roleLabel(role: string): string {
  return (ROLES as readonly string[]).includes(role) ? ROLE_LABELS[role as Role] : role
}

/** Chart fills for lead statuses (the legend always carries the label and count). */
export const LEAD_STATUS_FILLS: Readonly<Record<LeadStatus, string>> = {
  new: 'bg-blue-500',
  contacted: 'bg-violet-500',
  qualified: 'bg-amber-500',
  unqualified: 'bg-slate-400',
  lost: 'bg-red-500',
  converted: 'bg-emerald-600',
}
