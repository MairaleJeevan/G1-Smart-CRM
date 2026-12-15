import {
  CalendarClock,
  CheckCircle2,
  FileText,
  History,
  ListChecks,
  Mail,
  MessageSquare,
  Pencil,
  Phone,
  Plus,
  RotateCcw,
  Users,
} from 'lucide-react'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { Select } from '@/components/ui/input'

import { useCan } from '@/features/auth/auth-context'
import { QueryError } from '@/features/demo/components'

import { crmApi, type RelatedInput } from '../../api/client'
import { useCrmMutation, useHistory, useTasks, useTimeline, useUsers } from '../../api/hooks'
import {
  ACTIVITY_TYPES,
  type Activity,
  type ActivityType,
  type RelatedType,
  type Task,
} from '../../api/schemas'
import { ACTIVITY_TYPE_LABELS, AUDIT_ACTION_LABELS, fieldLabel, formatDateTime } from '../../format'
import { PriorityBadge, RecordLinkView, TaskStatusBadge } from '../../ui/badges'
import { EmptyState, TableSkeleton } from '../../ui/list'
import { ActivityDialog } from '../activities/ActivityDialog'
import { TaskDialog } from '../tasks/TaskDialog'

type Related = RelatedInput & { readonly label: string }

const ACTIVITY_ICONS: Readonly<Record<ActivityType, typeof Phone>> = {
  call: Phone,
  meeting: Users,
  email: Mail,
  note: FileText,
  other: MessageSquare,
}

/** One activity in a timeline. */
export function ActivityItem({
  activity,
  showRelated = false,
  onEdit,
}: {
  readonly activity: Activity
  readonly showRelated?: boolean
  readonly onEdit?: (() => void) | undefined
}) {
  const Icon = ACTIVITY_ICONS[activity.type]
  return (
    <li className="group relative flex gap-3 pb-6 last:pb-0">
      <span
        aria-hidden="true"
        className="absolute top-8 bottom-0 left-4 w-px bg-border group-last:hidden"
      />
      <span
        aria-hidden="true"
        className="relative grid size-8 shrink-0 place-items-center rounded-full bg-accent text-accent-foreground"
      >
        <Icon className="size-4" />
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
          <p className="text-sm font-medium text-foreground">
            <span className="sr-only">{ACTIVITY_TYPE_LABELS[activity.type]}: </span>
            {activity.subject}
          </p>
          <time dateTime={activity.occurred_at} className="text-xs text-muted-foreground">
            {formatDateTime(activity.occurred_at)}
          </time>
        </div>
        <p className="mt-0.5 text-xs text-muted-foreground">
          {ACTIVITY_TYPE_LABELS[activity.type]}
          {activity.duration_minutes ? ` · ${String(activity.duration_minutes)} min` : ''} · by{' '}
          {activity.created_by.full_name}
          {showRelated ? (
            <>
              {' · '}
              <RecordLinkView link={activity.related} showType />
            </>
          ) : null}
        </p>
        {activity.body ? (
          <p className="mt-2 rounded-md bg-muted/60 px-3 py-2 text-sm whitespace-pre-line text-foreground">
            {activity.body}
          </p>
        ) : null}
        {onEdit && activity.allowed_actions.includes('edit') ? (
          <Button variant="link" size="xs" className="mt-1 h-auto px-0" onClick={onEdit}>
            <Pencil aria-hidden="true" />
            Edit
          </Button>
        ) : null}
      </div>
    </li>
  )
}

/** The activity timeline of a record, with a type filter and "Log activity". */
export function ActivityTimeline({
  related,
  combined = false,
  canLog = true,
}: {
  readonly related: Related
  /** Companies: include activities of their contacts and deals (CUST-02). */
  readonly combined?: boolean
  readonly canLog?: boolean
}) {
  // "Create tasks and activities" needs record.create (LLD 3.5.4; UI-01).
  const mayCreate = useCan('record.create')
  const [type, setType] = useState<ActivityType | ''>('')
  const [dialog, setDialog] = useState<{ readonly activity?: Activity } | null>(null)
  const timeline = useTimeline({
    record_type: related.type,
    record_id: related.id,
    ...(type ? { type } : {}),
    ...(combined ? { combined: true } : {}),
  })

  return (
    <section aria-label="Activity timeline">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <label className="flex items-center gap-2 text-sm text-muted-foreground">
          Show
          <Select
            value={type}
            onChange={(event) => {
              setType(event.target.value as ActivityType | '')
            }}
            className="w-40"
          >
            <option value="">All activity types</option>
            {ACTIVITY_TYPES.map((t) => (
              <option key={t} value={t}>
                {ACTIVITY_TYPE_LABELS[t]}
              </option>
            ))}
          </Select>
        </label>
        {canLog && mayCreate ? (
          <Button
            size="sm"
            onClick={() => {
              setDialog({})
            }}
          >
            <Plus aria-hidden="true" />
            Log activity
          </Button>
        ) : null}
      </div>
      {timeline.isPending ? (
        <TableSkeleton columns={1} rows={4} />
      ) : timeline.isError ? (
        <QueryError error={timeline.error} onRetry={() => void timeline.refetch()} />
      ) : timeline.data.data.length === 0 ? (
        <EmptyState
          icon={CalendarClock}
          title="No activities yet"
          description="Calls, meetings, emails and notes logged here build the record's history."
        />
      ) : (
        <ol className="rounded-xl border border-border bg-card p-5 shadow-surface">
          {timeline.data.data.map((activity) => (
            <ActivityItem
              key={activity.id}
              activity={activity}
              showRelated={combined || activity.related.id !== related.id}
              onEdit={() => {
                setDialog({ activity })
              }}
            />
          ))}
        </ol>
      )}
      <ActivityDialog
        open={dialog !== null}
        onOpenChange={(open) => {
          if (!open) setDialog(null)
        }}
        related={related}
        {...(dialog?.activity ? { activity: dialog.activity } : {})}
      />
    </section>
  )
}

/** Completes or reopens a task. */
export function TaskToggle({ task }: { readonly task: Task }) {
  const complete = task.status !== 'completed'
  const toggle = useCrmMutation({
    mutationFn: () =>
      crmApi.tasks.update(task.id, {
        status: complete ? 'completed' : 'pending',
        expected_updated_at: task.updated_at,
      }),
    success: complete ? 'Task completed' : 'Task reopened',
  })
  if (!task.allowed_actions.includes(complete ? 'complete' : 'reopen')) return null
  return (
    <Button
      variant="outline"
      size="xs"
      disabled={toggle.isPending}
      onClick={() => {
        toggle.mutate(undefined)
      }}
      aria-label={`${complete ? 'Complete' : 'Reopen'} task: ${task.title}`}
    >
      {complete ? <CheckCircle2 aria-hidden="true" /> : <RotateCcw aria-hidden="true" />}
      {complete ? 'Complete' : 'Reopen'}
    </Button>
  )
}

/** Tasks related to a record, with "New task". */
export function TasksPanel({
  related,
  canCreate = true,
}: {
  readonly related: Related
  readonly canCreate?: boolean
}) {
  const mayCreate = useCan('record.create')
  const [dialog, setDialog] = useState<{ readonly task?: Task } | null>(null)
  const tasks = useTasks({
    related_type: related.type,
    related_id: related.id,
    sort: 'due_at',
    page_size: 100,
  })

  return (
    <section aria-label="Related tasks">
      <div className="mb-4 flex justify-end">
        {canCreate && mayCreate ? (
          <Button
            size="sm"
            onClick={() => {
              setDialog({})
            }}
          >
            <Plus aria-hidden="true" />
            New task
          </Button>
        ) : null}
      </div>
      {tasks.isPending ? (
        <TableSkeleton columns={3} rows={3} />
      ) : tasks.isError ? (
        <QueryError error={tasks.error} onRetry={() => void tasks.refetch()} />
      ) : tasks.data.data.length === 0 ? (
        <EmptyState
          icon={ListChecks}
          title="No tasks"
          description="Create a follow-up task for this record."
        />
      ) : (
        <ul className="divide-y divide-border rounded-xl border border-border bg-card shadow-surface">
          {tasks.data.data.map((task) => (
            <li
              key={task.id}
              className="flex flex-col gap-2 p-4 sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="min-w-0">
                <p className="text-sm font-medium text-foreground">{task.title}</p>
                <p className="mt-0.5 text-xs text-muted-foreground">
                  Due {formatDateTime(task.due_at)} · {task.assignee.full_name}
                </p>
                <div className="mt-1.5 flex flex-wrap gap-1">
                  <TaskStatusBadge status={task.status} overdue={task.is_overdue} />
                  <PriorityBadge priority={task.priority} />
                </div>
              </div>
              <div className="flex shrink-0 gap-2">
                <TaskToggle task={task} />
                {task.allowed_actions.includes('edit') ? (
                  <Button
                    variant="ghost"
                    size="xs"
                    aria-label={`Edit task: ${task.title}`}
                    onClick={() => {
                      setDialog({ task })
                    }}
                  >
                    <Pencil aria-hidden="true" />
                    Edit
                  </Button>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      )}
      <TaskDialog
        open={dialog !== null}
        onOpenChange={(open) => {
          if (!open) setDialog(null)
        }}
        {...(dialog?.task ? { task: dialog.task } : { related })}
      />
    </section>
  )
}

/** The audit history of a record (who changed what, when). */
export function HistoryPanel({
  type,
  recordId,
}: {
  readonly type: RelatedType
  readonly recordId: string
}) {
  const history = useHistory(type, recordId)
  const users = useUsers()
  const names = new Map((users.data ?? []).map((u) => [u.id, u.full_name]))

  if (history.isPending) return <TableSkeleton columns={2} rows={4} />
  if (history.isError)
    return <QueryError error={history.error} onRetry={() => void history.refetch()} />
  if (history.data.length === 0) return <EmptyState icon={History} title="No history yet" />

  return (
    <ol
      className="divide-y divide-border rounded-xl border border-border bg-card shadow-surface"
      aria-label="Record history"
    >
      {history.data.map((entry) => (
        <li key={entry.id} className="p-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <p className="text-sm font-medium text-foreground">
              {AUDIT_ACTION_LABELS[entry.action] ?? entry.action}
              <span className="font-normal text-muted-foreground">
                {' '}
                by {entry.actor_id ? (names.get(entry.actor_id) ?? 'a user') : 'the system'}
              </span>
            </p>
            <time dateTime={entry.occurred_at} className="text-xs text-muted-foreground">
              {formatDateTime(entry.occurred_at)}
            </time>
          </div>
          {entry.changes.length ? (
            <ul className="mt-2 space-y-1 text-xs text-muted-foreground">
              {entry.changes.map((change) => (
                <li key={change.field}>
                  <span className="font-medium text-foreground">{fieldLabel(change.field)}</span>:{' '}
                  {displayChange(change.old, names)} → {displayChange(change.new, names)}
                </li>
              ))}
            </ul>
          ) : null}
        </li>
      ))}
    </ol>
  )
}

function displayChange(value: string | null, names: ReadonlyMap<string, string>): string {
  if (value === null || value === '') return '—'
  return names.get(value) ?? value
}
