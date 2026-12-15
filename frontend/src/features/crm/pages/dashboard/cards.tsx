import { ArrowRight } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { Card, CardBody, CardHeader } from '@/components/ui/card'

import { NotificationRow } from '@/features/auth/NotificationRow'
import { useMarkRead, useNotifications } from '@/features/auth/notifications'
import { QueryError, Skeleton } from '@/features/demo/components'

import type { RangeParams } from '../../api/client'
import {
  useLeads,
  useMyTasks,
  usePerformanceReport,
  useRecentActivities,
  useTasks,
} from '../../api/hooks'
import type { Dashboard, Task } from '../../api/schemas'
import {
  LEAD_SOURCE_LABELS,
  formatDate,
  formatDateTime,
  formatMoney,
  formatPercent,
  fullName,
} from '../../format'
import { LeadStatusBadge, PriorityBadge, StageBadge } from '../../ui/badges'
import { BarList } from '../../ui/charts'
import { EmptyState } from '../../ui/list'
import { ActivityItem } from '../shared/RecordPanels'

const viewAll =
  'inline-flex shrink-0 items-center gap-1 rounded-sm text-xs font-medium whitespace-nowrap text-primary hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none'
const titleLink =
  'block truncate text-sm font-medium text-foreground hover:text-primary hover:underline focus-visible:rounded-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none'
const CARD_ROWS = 5

export function MoreLink({ to, children }: { readonly to: string; readonly children: ReactNode }) {
  return (
    <Link to={to} className={viewAll}>
      {children} <ArrowRight aria-hidden="true" className="size-3.5" />
    </Link>
  )
}

interface QueryState {
  readonly isPending: boolean
  readonly error: unknown
  readonly refetch: () => unknown
}

/** A dashboard card around one query: its loading, error and empty states, then its rows. */
function ListCard({
  title,
  description,
  action,
  query,
  empty,
  className,
  children,
}: {
  readonly title: string
  readonly description?: string
  readonly action?: ReactNode
  readonly query: QueryState
  /** Set when there is nothing to list. */
  readonly empty: ReactNode
  readonly className?: string
  readonly children: ReactNode
}) {
  return (
    <Card {...(className ? { className } : {})}>
      <CardHeader title={title} {...(description ? { description } : {})} action={action} />
      <CardBody>
        {query.isPending ? (
          <Skeleton className="h-40" />
        ) : query.error ? (
          <QueryError error={query.error} onRetry={() => void query.refetch()} />
        ) : (
          (empty ?? children)
        )}
      </CardBody>
    </Card>
  )
}

/** Leads created in the period, and how many of them are now qualified and converted. */
export function ConversionCard({ metrics: m }: { readonly metrics: Dashboard['metrics'] }) {
  const converted = m.lead_status.converted
  const share = (n: number) =>
    m.total_leads ? `${formatPercent(n / m.total_leads)} of created` : ''
  return (
    <Card>
      <CardHeader title="Lead conversion" description="Where the leads created in the period are" />
      <CardBody>
        {m.total_leads === 0 ? (
          <EmptyState title="No leads in this period" />
        ) : (
          <BarList
            label="Lead conversion steps"
            data={[
              { key: 'created', label: 'Created', value: m.total_leads },
              {
                key: 'qualified',
                label: 'Qualified or converted',
                value: m.qualified_leads,
                sub: share(m.qualified_leads),
              },
              { key: 'converted', label: 'Converted', value: converted, sub: share(converted) },
            ]}
          />
        )}
      </CardBody>
    </Card>
  )
}

export function SourcesCard({ metrics: m }: { readonly metrics: Dashboard['metrics'] }) {
  return (
    <Card>
      <CardHeader title="Leads by source" description="Created in the period, with conversions" />
      <CardBody>
        {m.leads_by_source.length ? (
          <BarList
            label="Leads by source"
            data={m.leads_by_source.map((s) => ({
              key: s.source,
              label: LEAD_SOURCE_LABELS[s.source],
              value: s.created,
              sub: `${String(s.converted)} converted`,
            }))}
          />
        ) : (
          <EmptyState title="No leads in this period" />
        )}
      </CardBody>
    </Card>
  )
}

export function UpcomingClosesCard({
  closes,
}: {
  readonly closes: Dashboard['metrics']['upcoming_closes']
}) {
  return (
    <Card>
      <CardHeader
        title="Upcoming deals"
        description={`${String(closes.count)} open deals close in the next 30 days · ${formatMoney(closes.value, true)}`}
        action={<MoreLink to="/deals?view=list&status=open">All deals</MoreLink>}
      />
      <CardBody>
        {closes.next.length ? (
          <ul className="divide-y divide-border">
            {closes.next.map((deal) => (
              <li
                key={deal.id}
                className="flex items-center justify-between gap-3 py-2.5 first:pt-0 last:pb-0"
              >
                <div className="min-w-0">
                  <Link to={`/deals/${deal.id}`} className={titleLink}>
                    {deal.name}
                  </Link>
                  <p className="mt-0.5 flex items-center gap-1.5 text-xs text-muted-foreground">
                    {formatDate(deal.expected_close_date)} <StageBadge stage={deal.stage} />
                  </p>
                </div>
                <span className="shrink-0 text-sm font-medium tabular-nums">
                  {formatMoney(deal.value, true)}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState title="No deals closing soon" />
        )}
      </CardBody>
    </Card>
  )
}

export function RecentLeadsCard({ userId }: { readonly userId: string }) {
  const leads = useLeads({
    sort: '-created_at',
    page_size: CARD_ROWS,
    ...(userId ? { owner_id: userId } : {}),
  })
  const rows = leads.data?.data ?? []
  return (
    <ListCard
      title="Recent leads"
      description="Newest first"
      action={<MoreLink to="/leads">All leads</MoreLink>}
      query={leads}
      empty={rows.length ? null : <EmptyState title="No leads yet" />}
    >
      <ul className="divide-y divide-border">
        {rows.map((lead) => (
          <li
            key={lead.id}
            className="flex items-center justify-between gap-3 py-2.5 first:pt-0 last:pb-0"
          >
            <div className="min-w-0">
              <Link to={`/leads/${lead.id}`} className={titleLink}>
                {fullName(lead)}
              </Link>
              <p className="truncate text-xs text-muted-foreground">
                {[lead.company_name, formatDate(lead.created_at)].filter(Boolean).join(' · ')}
              </p>
            </div>
            <LeadStatusBadge status={lead.status} />
          </li>
        ))}
      </ul>
    </ListCard>
  )
}

function TaskRows({
  tasks,
  showAssignee = false,
}: {
  readonly tasks: readonly Task[]
  readonly showAssignee?: boolean
}) {
  return (
    <ul className="divide-y divide-border">
      {tasks.map((task) => (
        <li key={task.id} className="py-2.5 first:pt-0 last:pb-0">
          <Link to={`/tasks/${task.id}`} className={titleLink}>
            {task.title}
          </Link>
          <p className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
            <span className={task.is_overdue ? 'font-medium text-red-700' : undefined}>
              Due {formatDateTime(task.due_at)}
            </span>
            {showAssignee ? <span>· {task.assignee.full_name}</span> : null}
            <PriorityBadge priority={task.priority} />
          </p>
        </li>
      ))}
    </ul>
  )
}

/** Every overdue task the user can see, not only their own. */
export function OverdueCard({ userId }: { readonly userId: string }) {
  const tasks = useTasks({
    overdue: true,
    sort: 'due_at',
    page_size: CARD_ROWS,
    ...(userId ? { assignee_id: userId } : {}),
  })
  const rows = tasks.data?.data ?? []
  return (
    <ListCard
      title="Overdue follow-ups"
      description="Longest overdue first"
      action={
        <MoreLink
          to={`/tasks?view=all&overdue=true${userId ? `&assignee=${encodeURIComponent(userId)}` : ''}`}
        >
          All overdue
        </MoreLink>
      }
      query={tasks}
      empty={
        rows.length ? null : (
          <EmptyState title="Nothing overdue" description="Every follow-up is on time." />
        )
      }
    >
      <TaskRows tasks={rows} showAssignee />
    </ListCard>
  )
}

export function MyTasksCard() {
  const today = useMyTasks('today')
  const upcoming = useMyTasks('upcoming')
  const rows = [
    ...new Map([...(today.data ?? []), ...(upcoming.data ?? [])].map((t) => [t.id, t])).values(),
  ].slice(0, CARD_ROWS)
  return (
    <ListCard
      title="My upcoming tasks"
      description="Due today, then upcoming"
      action={<MoreLink to="/tasks?group=upcoming">My tasks</MoreLink>}
      query={{
        isPending: today.isPending || upcoming.isPending,
        error: today.error ?? upcoming.error,
        refetch: () => Promise.all([today.refetch(), upcoming.refetch()]),
      }}
      empty={
        rows.length ? null : (
          <EmptyState title="No upcoming tasks" description="Nothing is due today or later." />
        )
      }
    >
      <TaskRows tasks={rows} />
    </ListCard>
  )
}

export function RecentActivitiesCard({ className }: { readonly className?: string }) {
  const activities = useRecentActivities(6)
  return (
    <ListCard
      title="Recent activities"
      action={<MoreLink to="/activities">All activities</MoreLink>}
      query={activities}
      empty={activities.data?.length ? null : <EmptyState title="No activities yet" />}
      {...(className ? { className } : {})}
    >
      <ol aria-label="Recent activities">
        {(activities.data ?? []).map((a) => (
          <ActivityItem key={a.id} activity={a} showRelated />
        ))}
      </ol>
    </ListCard>
  )
}

/** The report has no user filter, so a chosen salesperson's row is picked from its rows. */
export function SalesPerformanceCard({
  params,
  userId,
}: {
  readonly params: RangeParams
  readonly userId: string
}) {
  const report = usePerformanceReport({ ...params, sort: '-won_value' })
  const rows = (report.data?.rows ?? []).filter((r) => !userId || r.user.id === userId).slice(0, 6)
  return (
    <ListCard
      title="Salesperson performance"
      description="Won value in the period, by owner at close"
      action={<MoreLink to="/reports">Reports</MoreLink>}
      query={report}
      empty={rows.length ? null : <EmptyState title="No results in this period" />}
    >
      <BarList
        label="Won value by salesperson"
        data={rows.map((r) => ({
          key: r.user.id,
          label: r.user.full_name,
          value: Number(r.won_value),
          display: formatMoney(r.won_value, true),
          sub: `${String(r.won_count)} won · ${formatPercent(r.win_rate)} win rate`,
        }))}
      />
    </ListCard>
  )
}

/** Session mode only: the demo has no notifications endpoint. */
export function RecentNotificationsCard() {
  const list = useNotifications({ unreadOnly: false, page: 1 })
  const markRead = useMarkRead()
  const rows = (list.data?.data ?? []).slice(0, CARD_ROWS)
  return (
    <ListCard
      title="Recent notifications"
      action={<MoreLink to="/notifications">All notifications</MoreLink>}
      query={list}
      empty={rows.length ? null : <EmptyState title="No notifications" />}
    >
      <ul className="-mx-4 divide-y divide-border">
        {rows.map((n) => (
          <li key={n.id}>
            <NotificationRow
              notification={n}
              onOpen={() => {
                if (!n.read_at) markRead.mutate(n.id)
              }}
            />
          </li>
        ))}
      </ul>
    </ListCard>
  )
}
