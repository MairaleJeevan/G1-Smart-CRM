import { ChevronLeft, ChevronRight } from 'lucide-react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { cn } from '@/lib/utils'

import { QueryError } from '@/features/demo/components'

import { MAX_PAGE_SIZE } from '../../api/client'
import { useActingUser, useOwnerOptions, useTasks, useTimeZone } from '../../api/hooks'
import type { Task } from '../../api/schemas'
import { TASK_STATUS_LABELS, formatDate } from '../../format'
import {
  dayIn,
  monthGrid,
  monthTitle,
  shiftMonth,
  startOfMonth,
  weekdayName,
} from '../../ui/calendar'
import { FilterSelect, TableSkeleton } from '../../ui/list'
import { useUrlState } from '../../ui/url-state'

const EVERYONE = 'all'
const MONTH = /^\d{4}-(0[1-9]|1[0-2])$/

/**
 * Tasks by due date, one month at a time (`month=YYYY-MM` in the URL). Days are in the time
 * zone the API filters by. On small screens it is an agenda: days without tasks are hidden.
 */
export function TaskCalendar() {
  const url = useUrlState()
  const timeZone = useTimeZone()
  const acting = useActingUser()
  const people = useOwnerOptions()
  const today = dayIn(timeZone)
  const wanted = url.get('month')
  const month = MONTH.test(wanted) ? `${wanted}-01` : startOfMonth(today)
  const chosen = url.get('assignee')
  const person = chosen ? chosen : (acting?.id ?? '')
  const days = monthGrid(month)
  const tasks = useTasks({
    due_from: days[0] ?? month,
    due_to: days.at(-1) ?? month,
    sort: 'due_at',
    page_size: MAX_PAGE_SIZE,
    ...(person && person !== EVERYONE ? { assignee_id: person } : {}),
  })

  const byDay = new Map<string, Task[]>()
  for (const task of tasks.data?.data ?? []) {
    const day = dayIn(timeZone, new Date(task.due_at))
    byDay.set(day, [...(byDay.get(day) ?? []), task])
  }
  const total = tasks.data?.meta?.total_items ?? 0
  const go = (to: string) => {
    url.set({ month: to === startOfMonth(today) ? '' : to.slice(0, 7) })
  }

  return (
    <section aria-label="Task calendar">
      <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
        <div className="flex items-center gap-2">
          <Button
            variant="outline"
            size="icon"
            aria-label="Previous month"
            onClick={() => {
              go(shiftMonth(month, -1))
            }}
          >
            <ChevronLeft aria-hidden="true" />
          </Button>
          <Button
            variant="outline"
            size="icon"
            aria-label="Next month"
            onClick={() => {
              go(shiftMonth(month, 1))
            }}
          >
            <ChevronRight aria-hidden="true" />
          </Button>
          <Button
            variant="ghost"
            onClick={() => {
              go(startOfMonth(today))
            }}
          >
            Today
          </Button>
          <h2 aria-live="polite" className="text-base font-semibold text-foreground">
            {monthTitle(month)}
          </h2>
        </div>
        <FilterSelect
          label="Assignee"
          value={url.get('assignee')}
          allLabel="Me"
          options={[{ value: EVERYONE, label: 'Everyone I can see' }, ...people]}
          onChange={(value) => {
            url.set({ assignee: value })
          }}
        />
      </div>
      {total > MAX_PAGE_SIZE ? (
        <p className="mb-3 text-sm text-muted-foreground">
          Showing the first {MAX_PAGE_SIZE} of {total} tasks in this period. Choose an assignee to
          see the rest.
        </p>
      ) : null}
      {tasks.isError ? (
        <QueryError error={tasks.error} onRetry={() => void tasks.refetch()} />
      ) : tasks.isPending ? (
        <TableSkeleton columns={7} rows={5} />
      ) : (
        <>
          {byDay.size === 0 ? (
            <p className="mb-3 text-sm text-muted-foreground">No tasks due in this period.</p>
          ) : null}
          <div
            className={cn(
              'overflow-hidden rounded-xl border border-border bg-card shadow-surface transition-opacity',
              tasks.isPlaceholderData && 'opacity-60',
            )}
          >
            <div
              aria-hidden="true"
              className="hidden grid-cols-7 border-b border-border bg-muted/50 md:grid"
            >
              {days.slice(0, 7).map((day) => (
                <span key={day} className="px-2 py-2 text-xs font-medium text-muted-foreground">
                  {weekdayName(day)}
                </span>
              ))}
            </div>
            <ol className="grid gap-px bg-border md:grid-cols-7">
              {days.map((day) => {
                const due = byDay.get(day) ?? []
                return (
                  <li
                    key={day}
                    aria-label={formatDate(day)}
                    {...(day === today ? { 'aria-current': 'date' as const } : {})}
                    className={cn(
                      'min-w-0 bg-card p-2 md:min-h-28',
                      due.length === 0 && 'hidden md:block',
                      day.slice(0, 7) !== month.slice(0, 7) && 'bg-muted/60',
                    )}
                  >
                    <span
                      aria-hidden="true"
                      className={cn(
                        'mb-1 inline-grid h-6 min-w-6 place-items-center rounded-full px-1 text-xs font-medium text-muted-foreground tabular-nums',
                        day === today && 'bg-primary text-primary-foreground',
                      )}
                    >
                      <span className="md:hidden">{formatDate(day)}</span>
                      <span className="hidden md:inline">{Number(day.slice(8))}</span>
                    </span>
                    <ul className="space-y-1">
                      {due.map((task) => (
                        <li key={task.id}>
                          <CalendarTask task={task} />
                        </li>
                      ))}
                    </ul>
                  </li>
                )
              })}
            </ol>
          </div>
        </>
      )}
    </section>
  )
}

function CalendarTask({ task }: { readonly task: Task }) {
  const closed = task.status === 'completed' || task.status === 'cancelled'
  const state = task.is_overdue ? 'Overdue' : TASK_STATUS_LABELS[task.status]
  return (
    <Link
      to={`/tasks/${task.id}`}
      title={`${task.title} · ${state} · ${task.assignee.full_name}`}
      className={cn(
        'block truncate rounded border-l-2 px-1.5 py-1 text-xs focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
        task.is_overdue
          ? 'border-red-600 bg-red-50 text-red-900 hover:bg-red-100'
          : closed
            ? 'border-slate-300 bg-muted text-muted-foreground line-through hover:bg-slate-200'
            : 'border-primary bg-accent text-accent-foreground hover:bg-accent/70',
      )}
    >
      {task.title}
      <span className="sr-only"> ({state})</span>
    </Link>
  )
}
