import { Archive, Link2Off } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { cn } from '@/lib/utils'

import type { LeadStatus, RecordLink, Stage, TaskPriority, TaskStatus } from '../api/schemas'
import {
  LEAD_STATUS_LABELS,
  RECORD_PATHS,
  RECORD_TYPE_LABELS,
  TASK_PRIORITY_LABELS,
  TASK_STATUS_LABELS,
  initials,
} from '../format'

/*
 * Badges always show their text: colour is never the only cue (UI-07). Each pair
 * (Tailwind *-50 background, *-800 text) is above 7:1 contrast.
 */
type Tone = 'blue' | 'violet' | 'amber' | 'slate' | 'red' | 'emerald' | 'sky' | 'orange'

const TONES: Readonly<Record<Tone, string>> = {
  blue: 'bg-blue-50 text-blue-800 ring-blue-200',
  violet: 'bg-violet-50 text-violet-800 ring-violet-200',
  amber: 'bg-amber-50 text-amber-800 ring-amber-200',
  slate: 'bg-slate-100 text-slate-700 ring-slate-200',
  red: 'bg-red-50 text-red-800 ring-red-200',
  emerald: 'bg-emerald-50 text-emerald-800 ring-emerald-200',
  sky: 'bg-sky-50 text-sky-800 ring-sky-200',
  orange: 'bg-orange-50 text-orange-800 ring-orange-200',
}

export function Pill({
  tone = 'slate',
  children,
  className,
}: {
  readonly tone?: Tone
  readonly children: ReactNode
  readonly className?: string
}) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ring-1 ring-inset',
        TONES[tone],
        className,
      )}
    >
      {children}
    </span>
  )
}

const LEAD_TONES: Readonly<Record<LeadStatus, Tone>> = {
  new: 'blue',
  contacted: 'violet',
  qualified: 'amber',
  unqualified: 'slate',
  lost: 'red',
  converted: 'emerald',
}

export function LeadStatusBadge({ status }: { readonly status: LeadStatus }) {
  return <Pill tone={LEAD_TONES[status]}>{LEAD_STATUS_LABELS[status]}</Pill>
}

const SCORE_TONES: Readonly<Record<string, Tone>> = {
  high: 'emerald',
  medium: 'amber',
  low: 'slate',
}

/** An AI lead score (0–100) with its category; "Not scored" when there is none. */
export function LeadScore({
  score,
  category,
}: {
  readonly score: number | null | undefined
  readonly category: string | null | undefined
}) {
  if (score === null || score === undefined) {
    return <span className="text-xs whitespace-nowrap text-muted-foreground">Not scored</span>
  }
  const words = category ? category.charAt(0).toUpperCase() + category.slice(1) : null
  return (
    <Pill tone={SCORE_TONES[category?.toLowerCase() ?? ''] ?? 'slate'}>
      <span className="tabular-nums">{score}</span>
      {words ? `· ${words}` : null}
    </Pill>
  )
}

export function StageBadge({ stage }: { readonly stage: Pick<Stage, 'name' | 'type'> }) {
  const tone: Tone = stage.type === 'won' ? 'emerald' : stage.type === 'lost' ? 'red' : 'sky'
  return <Pill tone={tone}>{stage.name}</Pill>
}

const PRIORITY_TONES: Readonly<Record<TaskPriority, Tone>> = {
  low: 'slate',
  medium: 'blue',
  high: 'orange',
  urgent: 'red',
}

export function PriorityBadge({ priority }: { readonly priority: TaskPriority }) {
  return <Pill tone={PRIORITY_TONES[priority]}>{TASK_PRIORITY_LABELS[priority]}</Pill>
}

const TASK_TONES: Readonly<Record<TaskStatus, Tone>> = {
  pending: 'slate',
  in_progress: 'violet',
  completed: 'emerald',
  cancelled: 'slate',
}

export function TaskStatusBadge({
  status,
  overdue = false,
}: {
  readonly status: TaskStatus
  readonly overdue?: boolean
}) {
  return (
    <span className="inline-flex flex-wrap gap-1">
      <Pill tone={TASK_TONES[status]}>{TASK_STATUS_LABELS[status]}</Pill>
      {overdue ? <Pill tone="red">Overdue</Pill> : null}
    </span>
  )
}

export function ArchivedBadge() {
  return (
    <Pill tone="slate">
      <Archive aria-hidden="true" className="size-3" />
      Archived
    </Pill>
  )
}

/** A related record: a link when visible, otherwise a plain "not visible" marker (VIS-08). */
export function RecordLinkView({
  link,
  showType = false,
}: {
  readonly link: RecordLink | null
  readonly showType?: boolean
}) {
  if (!link) return <span className="text-muted-foreground">—</span>
  const prefix = showType ? `${RECORD_TYPE_LABELS[link.type]}: ` : ''
  if (!link.visible) {
    return (
      <span className="inline-flex items-center gap-1 text-muted-foreground">
        <Link2Off aria-hidden="true" className="size-3.5" />
        {prefix}
        Not visible to you
      </span>
    )
  }
  return (
    <Link
      to={`${RECORD_PATHS[link.type]}/${link.id}`}
      className="font-medium text-primary underline-offset-4 hover:underline focus-visible:rounded-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
    >
      {prefix}
      {link.label}
      {link.archived ? (
        <span className="font-normal text-muted-foreground"> (archived)</span>
      ) : null}
    </Link>
  )
}

export function Avatar({
  name,
  className,
}: {
  readonly name: string
  readonly className?: string
}) {
  return (
    <span
      aria-hidden="true"
      className={cn(
        'grid size-7 shrink-0 place-items-center rounded-full bg-accent text-[0.6875rem] font-semibold text-accent-foreground',
        className,
      )}
    >
      {initials(name)}
    </span>
  )
}

export function OwnerCell({ owner }: { readonly owner: { readonly full_name: string } | null }) {
  if (!owner) return <span className="text-muted-foreground">Unassigned</span>
  return (
    <span className="inline-flex items-center gap-2">
      <Avatar name={owner.full_name} className="size-6 text-[0.625rem]" />
      <span className="truncate">{owner.full_name}</span>
    </span>
  )
}
