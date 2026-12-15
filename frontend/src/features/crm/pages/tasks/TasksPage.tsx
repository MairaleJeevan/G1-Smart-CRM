import { ListChecks, Pencil, Plus } from 'lucide-react'
import { useCallback, useState } from 'react'
import { Link } from 'react-router'

import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { Button } from '@/components/ui/button'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { cn } from '@/lib/utils'

import { useCan } from '@/features/auth/auth-context'
import { QueryError } from '@/features/demo/components'

import type { TaskListParams } from '../../api/client'
import { useIsTeamLead, useMyTasks, useMyTasksSummary, useTasks, useUsers } from '../../api/hooks'
import {
  MY_TASK_GROUPS,
  TASK_PRIORITIES,
  TASK_STATUSES,
  type MyTaskGroup,
  type Task,
  type TaskPriority,
  type TaskStatus,
} from '../../api/schemas'
import { TASK_PRIORITY_LABELS, TASK_STATUS_LABELS, formatDateTime, labelled } from '../../format'
import { ArchivedBadge, PriorityBadge, RecordLinkView, TaskStatusBadge } from '../../ui/badges'
import {
  DataTable,
  EmptyState,
  FilterSelect,
  Pagination,
  SearchBox,
  Toolbar,
  type Column,
} from '../../ui/list'
import { useUrlState } from '../../ui/url-state'
import { TaskToggle } from '../shared/RecordPanels'
import { TaskCalendar } from './TaskCalendar'
import { TaskDialog } from './TaskDialog'

const GROUP_LABELS: Readonly<Record<MyTaskGroup, string>> = {
  overdue: 'Overdue',
  today: 'Due today',
  upcoming: 'Upcoming',
  completed: 'Completed',
}

function columns(onEdit: (task: Task) => void): readonly Column<Task>[] {
  return [
    {
      key: 'title',
      header: 'Task',
      cell: (t) => (
        <div className="min-w-0">
          <Link
            to={`/tasks/${t.id}`}
            className={cn(
              'font-medium text-foreground hover:text-primary hover:underline focus-visible:rounded-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
              t.status === 'completed' && 'text-muted-foreground line-through',
            )}
          >
            {t.title}
          </Link>
          {t.archived ? (
            <span className="ml-1.5">
              <ArchivedBadge />
            </span>
          ) : null}
          {t.description ? (
            <p className="line-clamp-1 text-xs text-muted-foreground">{t.description}</p>
          ) : null}
        </div>
      ),
    },
    {
      key: 'due',
      header: 'Due',
      sortKey: 'due_at',
      cell: (t) => (
        <span className={cn('whitespace-nowrap', t.is_overdue && 'font-medium text-red-700')}>
          {formatDateTime(t.due_at)}
        </span>
      ),
    },
    {
      key: 'status',
      header: 'Status',
      sortKey: 'status',
      cell: (t) => <TaskStatusBadge status={t.status} overdue={t.is_overdue} />,
    },
    {
      key: 'priority',
      header: 'Priority',
      sortKey: 'priority',
      cell: (t) => <PriorityBadge priority={t.priority} />,
    },
    {
      key: 'related',
      header: 'Related to',
      cell: (t) => <RecordLinkView link={t.related} showType />,
      className: 'hidden lg:table-cell',
    },
    {
      key: 'assignee',
      header: 'Assignee',
      cell: (t) => t.assignee.full_name,
      className: 'hidden md:table-cell',
    },
    {
      key: 'actions',
      header: 'Actions',
      cell: (t) => (
        <div className="flex justify-end gap-1.5">
          <TaskToggle task={t} />
          {t.allowed_actions.includes('edit') ? (
            <Button
              variant="ghost"
              size="xs"
              aria-label={`Edit task: ${t.title}`}
              onClick={() => {
                onEdit(t)
              }}
            >
              <Pencil aria-hidden="true" />
              Edit
            </Button>
          ) : null}
        </div>
      ),
      className: 'text-right',
    },
  ]
}

export function TasksPage() {
  const url = useUrlState()
  const canCreate = useCan('record.create')
  const teamLead = useIsTeamLead()
  const [dialog, setDialog] = useState<{ readonly task?: Task } | null>(null)
  const raw = url.get('view', 'my')
  const view = raw === 'all' || raw === 'calendar' ? raw : 'my'
  const onEdit = useCallback((task: Task) => {
    setDialog({ task })
  }, [])

  return (
    <PageContainer>
      <PageHeader
        title="Tasks"
        description="Follow-ups with due dates. Overdue means past due and not completed or cancelled."
        actions={
          canCreate ? (
            <Button
              onClick={() => {
                setDialog({})
              }}
            >
              <Plus aria-hidden="true" />
              New task
            </Button>
          ) : undefined
        }
      />
      <Tabs
        value={view}
        onValueChange={(value) => {
          url.set({ view: value === 'my' ? '' : value, group: '', month: '', assignee: '' })
        }}
      >
        <TabsList aria-label="Task views">
          <TabsTrigger value="my">My tasks</TabsTrigger>
          <TabsTrigger value="all">{teamLead ? 'Team tasks' : 'All tasks'}</TabsTrigger>
          <TabsTrigger value="calendar">Calendar</TabsTrigger>
        </TabsList>
        <TabsContent value="my">
          <MyTasks onEdit={onEdit} />
        </TabsContent>
        <TabsContent value="all">
          <AllTasks onEdit={onEdit} />
        </TabsContent>
        <TabsContent value="calendar">
          <TaskCalendar />
        </TabsContent>
      </Tabs>
      <TaskDialog
        open={dialog !== null}
        onOpenChange={(open) => {
          if (!open) setDialog(null)
        }}
        {...(dialog?.task ? { task: dialog.task } : {})}
      />
    </PageContainer>
  )
}

function MyTasks({ onEdit }: { readonly onEdit: (task: Task) => void }) {
  const url = useUrlState()
  const summary = useMyTasksSummary()
  const group = (MY_TASK_GROUPS as readonly string[]).includes(url.get('group'))
    ? (url.get('group') as MyTaskGroup)
    : 'overdue'
  const tasks = useMyTasks(group)

  return (
    <>
      <div role="group" aria-label="Task groups" className="mb-4 grid gap-3 sm:grid-cols-4">
        {MY_TASK_GROUPS.map((g) => (
          <button
            key={g}
            type="button"
            aria-pressed={g === group}
            onClick={() => {
              url.set({ group: g })
            }}
            className={cn(
              'rounded-xl border bg-card px-4 py-3 text-left shadow-surface transition-colors focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none',
              g === group
                ? 'border-primary ring-1 ring-primary'
                : 'border-border hover:bg-accent/40',
            )}
          >
            <span className="block text-xs font-medium text-muted-foreground">
              {GROUP_LABELS[g]}
            </span>
            <span
              className={cn(
                'mt-1 block text-2xl font-semibold tabular-nums',
                g === 'overdue' && (summary.data?.overdue ?? 0) > 0
                  ? 'text-red-700'
                  : 'text-foreground',
              )}
            >
              {summary.data ? summary.data[g] : '…'}
            </span>
          </button>
        ))}
      </div>
      {tasks.isError ? (
        <QueryError error={tasks.error} onRetry={() => void tasks.refetch()} />
      ) : (
        <DataTable
          label={`My tasks: ${GROUP_LABELS[group]}`}
          columns={columns(onEdit)}
          rows={tasks.data}
          loading={tasks.isPending}
          empty={
            <EmptyState
              icon={ListChecks}
              title={
                group === 'overdue'
                  ? 'Nothing overdue'
                  : `No ${GROUP_LABELS[group].toLowerCase()} tasks`
              }
              description="Tasks assigned to you appear here."
            />
          }
        />
      )}
    </>
  )
}

function AllTasks({ onEdit }: { readonly onEdit: (task: Task) => void }) {
  const url = useUrlState()
  const users = useUsers()
  const sort = url.get('sort', 'due_at')
  const status = url.get('status') as TaskStatus | ''
  const priority = url.get('priority') as TaskPriority | ''
  const assignee = url.get('assignee')
  const overdue = url.get('overdue') === 'true'
  const canArchive = useCan('record.archive')
  const archived = canArchive && url.get('archived') === 'only'
  const params: TaskListParams = {
    page: url.page,
    sort,
    q: url.get('q'),
    ...(status ? { status: [status] } : {}),
    ...(priority ? { priority: [priority] } : {}),
    ...(assignee ? { assignee_id: assignee } : {}),
    ...(overdue ? { overdue: true } : {}),
    ...(archived ? { archived: 'only' as const } : {}),
  }
  const tasks = useTasks(params)
  const { set } = url
  const onSearch = useCallback(
    (q: string) => {
      set({ q })
    },
    [set],
  )
  const filtered = Boolean(url.get('q') || status || priority || assignee || overdue || archived)

  return (
    <>
      <Toolbar
        onClear={
          filtered
            ? () => {
                url.set({
                  q: '',
                  status: '',
                  priority: '',
                  assignee: '',
                  overdue: '',
                  archived: '',
                })
              }
            : undefined
        }
      >
        <SearchBox label="Search tasks" value={url.get('q')} onChange={onSearch} />
        <FilterSelect
          label="Status"
          value={status}
          options={labelled(TASK_STATUSES, TASK_STATUS_LABELS)}
          onChange={(value) => {
            url.set({ status: value })
          }}
          allLabel="All statuses"
        />
        <FilterSelect
          label="Priority"
          value={priority}
          options={labelled(TASK_PRIORITIES, TASK_PRIORITY_LABELS)}
          onChange={(value) => {
            url.set({ priority: value })
          }}
          allLabel="All priorities"
        />
        <FilterSelect
          label="Assignee"
          value={assignee}
          options={(users.data ?? [])
            .filter((u) => u.role !== 'viewer')
            .map((u) => ({ value: u.id, label: u.full_name }))}
          onChange={(value) => {
            url.set({ assignee: value })
          }}
          allLabel="Everyone"
        />
        <FilterSelect
          label="Due"
          value={overdue ? 'true' : ''}
          options={[{ value: 'true', label: 'Overdue only' }]}
          onChange={(value) => {
            url.set({ overdue: value })
          }}
          allLabel="Any due date"
        />
        {canArchive ? (
          <FilterSelect
            label="Records"
            value={archived ? 'only' : ''}
            options={[{ value: 'only', label: 'Archived only' }]}
            onChange={(value) => {
              url.set({ archived: value })
            }}
            allLabel="Active"
          />
        ) : null}
      </Toolbar>
      {tasks.isError ? (
        <QueryError error={tasks.error} onRetry={() => void tasks.refetch()} />
      ) : (
        <>
          <DataTable
            label="All tasks"
            columns={columns(onEdit)}
            rows={tasks.data?.data}
            loading={tasks.isPending}
            refreshing={tasks.isPlaceholderData}
            sort={sort}
            onSort={(value) => {
              url.set({ sort: value })
            }}
            empty={
              <EmptyState
                icon={ListChecks}
                title={filtered ? 'No tasks match these filters' : 'No tasks yet'}
              />
            }
          />
          <Pagination
            meta={tasks.data?.meta}
            noun="tasks"
            onPage={(page) => {
              url.set({ page: String(page) })
            }}
          />
        </>
      )}
    </>
  )
}
