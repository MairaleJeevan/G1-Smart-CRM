import {
  AlarmClock,
  ArrowRight,
  CircleDollarSign,
  ListTodo,
  Percent,
  Target,
  TrendingUp,
  Trophy,
  UserCheck,
} from 'lucide-react'
import { Link } from 'react-router'

import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { Card, CardBody, CardHeader } from '@/components/ui/card'

import { QueryError, Skeleton } from '@/features/demo/components'

import {
  useDashboard,
  useDemoInfo,
  useMyTasks,
  usePerformanceReport,
  useRecentActivities,
} from '../../api/hooks'
import { LEAD_STATUSES } from '../../api/schemas'
import {
  LEAD_SOURCE_LABELS,
  LEAD_STATUS_LABELS,
  LEAD_STATUS_FILLS,
  roleLabel,
  formatDate,
  formatDateTime,
  formatMoney,
  formatPercent,
} from '../../format'
import { PriorityBadge, RecordLinkView, StageBadge } from '../../ui/badges'
import { BarList, SegmentBar, StatTile } from '../../ui/charts'
import { EmptyState } from '../../ui/list'
import { RangeFilter } from '../../ui/RangeFilter'
import { useRangeParams } from '../../ui/range-params'
import { ActivityItem } from '../shared/RecordPanels'

const viewAll =
  'inline-flex items-center gap-1 rounded-sm text-xs font-medium text-primary hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none'

export function DashboardPage() {
  const info = useDemoInfo()
  const { range, from, to, params, change } = useRangeParams()
  const dashboard = useDashboard(params)
  const m = dashboard.data?.metrics
  const role = info.data?.acting_user.role

  return (
    <PageContainer>
      <PageHeader
        title="Dashboard"
        description={
          info.data
            ? `Viewing as ${info.data.acting_user.full_name} (${roleLabel(role ?? '')}), organization-wide. All figures are computed live from the fictional demo records.`
            : 'Sales metrics computed live from the fictional demo records.'
        }
      />
      <div className="mb-6 rounded-xl border border-border bg-card p-4 shadow-surface">
        <RangeFilter
          range={range}
          from={from}
          to={to}
          onChange={change}
          resolved={dashboard.data?.range}
        />
        <p className="mt-2 text-xs text-muted-foreground">
          Leads, won and lost use the period; active pipeline, tasks and upcoming closes are
          current.
        </p>
      </div>

      {dashboard.isError ? (
        <QueryError error={dashboard.error} onRetry={() => void dashboard.refetch()} />
      ) : !m ? (
        <div
          role="status"
          aria-live="polite"
          aria-busy="true"
          className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
        >
          <span className="sr-only">Loading dashboard…</span>
          {Array.from({ length: 8 }, (_, i) => (
            <Skeleton key={i} className="h-24" />
          ))}
        </div>
      ) : (
        <div
          className={
            dashboard.isPlaceholderData ? 'opacity-60 transition-opacity' : 'transition-opacity'
          }
        >
          <section aria-label="Key figures" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatTile
              label="New leads"
              value={String(m.total_leads)}
              icon={Target}
              detail="Created in the period"
            />
            <StatTile
              label="Qualified leads"
              value={String(m.qualified_leads)}
              icon={UserCheck}
              detail="Of the leads created in the period"
            />
            <StatTile
              label="Lead conversion rate"
              value={formatPercent(m.lead_conversion_rate)}
              icon={Percent}
              detail="Converted ÷ created"
            />
            <StatTile
              label="Active pipeline"
              value={formatMoney(m.active_opportunities.value, true)}
              icon={CircleDollarSign}
              detail={`${String(m.active_opportunities.count)} open deals`}
            />
            <StatTile
              label="Won"
              value={formatMoney(m.won.value, true)}
              icon={Trophy}
              tone="good"
              detail={`${String(m.won.count)} deals closed won`}
            />
            <StatTile
              label="Win rate"
              value={formatPercent(m.win_rate)}
              icon={TrendingUp}
              detail={`${String(m.won.count)} won · ${String(m.lost.count)} lost (${formatMoney(m.lost.value, true)})`}
            />
            <StatTile
              label="Pending tasks"
              value={String(m.pending_tasks)}
              icon={ListTodo}
              detail="Open and not yet due"
            />
            <StatTile
              label="Overdue follow-ups"
              value={String(m.overdue_follow_ups)}
              icon={AlarmClock}
              tone={m.overdue_follow_ups > 0 ? 'bad' : 'default'}
              detail="Past due, not completed"
            />
          </section>

          <div className="mt-6 grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader
                title="Pipeline by stage"
                description="Open deals now, by value"
                action={
                  <Link to="/deals" className={viewAll}>
                    Open board <ArrowRight aria-hidden="true" className="size-3.5" />
                  </Link>
                }
              />
              <CardBody>
                {m.pipeline_by_stage.length ? (
                  <BarList
                    label="Open pipeline value by stage"
                    data={m.pipeline_by_stage.map((s) => ({
                      key: s.stage.id,
                      label: s.stage.name,
                      value: Number(s.value),
                      display: formatMoney(s.value),
                      sub: `${String(s.count)} ${s.count === 1 ? 'deal' : 'deals'}`,
                    }))}
                  />
                ) : (
                  <EmptyState title="No open deals" />
                )}
              </CardBody>
            </Card>
            <Card>
              <CardHeader title="Lead status" description="Leads created in the period" />
              <CardBody>
                <SegmentBar
                  label="Leads by status"
                  segments={LEAD_STATUSES.map((s) => ({
                    key: s,
                    label: LEAD_STATUS_LABELS[s],
                    value: m.lead_status[s],
                    className: LEAD_STATUS_FILLS[s],
                  }))}
                />
              </CardBody>
            </Card>
          </div>

          <div className="mt-6 grid gap-6 lg:grid-cols-3">
            <Card>
              <CardHeader
                title="Leads by source"
                description="Created in the period, with conversions"
              />
              <CardBody>
                {m.leads_by_source.length ? (
                  <BarList
                    label="Leads by source"
                    barClassName="bg-sky-600"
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
            <Card>
              <CardHeader
                title="Upcoming closes"
                description={`${String(m.upcoming_closes.count)} open deals in the next 30 days · ${formatMoney(m.upcoming_closes.value, true)}`}
              />
              <CardBody>
                {m.upcoming_closes.next.length ? (
                  <ul className="divide-y divide-border">
                    {m.upcoming_closes.next.map((deal) => (
                      <li
                        key={deal.id}
                        className="flex items-center justify-between gap-3 py-2.5 first:pt-0 last:pb-0"
                      >
                        <div className="min-w-0">
                          <RecordLinkView
                            link={{
                              type: 'opportunity',
                              id: deal.id,
                              label: deal.name,
                              visible: true,
                              archived: false,
                            }}
                          />
                          <p className="text-xs text-muted-foreground">
                            {formatDate(deal.expected_close_date)} ·{' '}
                            <StageBadge stage={deal.stage} />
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
            <MyTasksCard />
          </div>

          <div className="mt-6 grid gap-6 lg:grid-cols-3">
            <RecentActivitiesCard />
            <SalesPerformanceCard />
          </div>
        </div>
      )}
    </PageContainer>
  )
}

function MyTasksCard() {
  const overdue = useMyTasks('overdue')
  const today = useMyTasks('today')
  const upcoming = useMyTasks('upcoming')
  const tasks = [
    ...new Map(
      [...(overdue.data ?? []), ...(today.data ?? []), ...(upcoming.data ?? [])].map((t) => [
        t.id,
        t,
      ]),
    ).values(),
  ].slice(0, 6)
  const loading = overdue.isPending || today.isPending || upcoming.isPending
  // One failed group would leave the list incomplete: show the failure, never "no tasks".
  const failed = [overdue, today, upcoming].find((group) => group.isError)
  return (
    <Card>
      <CardHeader
        title="My upcoming tasks"
        description="Overdue first, then due today and upcoming"
        action={
          <Link to="/tasks" className={viewAll}>
            All tasks <ArrowRight aria-hidden="true" className="size-3.5" />
          </Link>
        }
      />
      <CardBody>
        {failed ? (
          <QueryError
            error={failed.error}
            onRetry={() => {
              for (const group of [overdue, today, upcoming]) {
                if (group.isError) void group.refetch()
              }
            }}
          />
        ) : loading ? (
          <Skeleton className="h-32" />
        ) : tasks.length ? (
          <ul className="divide-y divide-border">
            {tasks.map((task) => (
              <li key={task.id} className="py-2.5 first:pt-0 last:pb-0">
                <p className="text-sm font-medium text-foreground">{task.title}</p>
                <p className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-muted-foreground">
                  <span className={task.is_overdue ? 'font-medium text-red-700' : undefined}>
                    {task.is_overdue ? 'Overdue · ' : 'Due '}
                    {formatDateTime(task.due_at)}
                  </span>
                  <PriorityBadge priority={task.priority} />
                </p>
              </li>
            ))}
          </ul>
        ) : (
          <EmptyState title="No open tasks" description="You are all caught up." />
        )}
      </CardBody>
    </Card>
  )
}

function RecentActivitiesCard() {
  const activities = useRecentActivities(6)
  return (
    <Card className="lg:col-span-2">
      <CardHeader
        title="Recent activities"
        action={
          <Link to="/activities" className={viewAll}>
            All activities <ArrowRight aria-hidden="true" className="size-3.5" />
          </Link>
        }
      />
      <CardBody>
        {activities.isPending ? (
          <Skeleton className="h-40" />
        ) : activities.isError ? (
          <QueryError error={activities.error} onRetry={() => void activities.refetch()} />
        ) : activities.data.length ? (
          <ol aria-label="Recent activities">
            {activities.data.map((a) => (
              <ActivityItem key={a.id} activity={a} showRelated />
            ))}
          </ol>
        ) : (
          <EmptyState title="No activities yet" />
        )}
      </CardBody>
    </Card>
  )
}

function SalesPerformanceCard() {
  const { params } = useRangeParams()
  const report = usePerformanceReport({ ...params, sort: '-won_value' })
  return (
    <Card>
      <CardHeader
        title="Sales performance"
        description="Won value in the period, by owner at close"
        action={
          <Link to="/reports" className={viewAll}>
            Reports <ArrowRight aria-hidden="true" className="size-3.5" />
          </Link>
        }
      />
      <CardBody>
        {report.isPending ? (
          <Skeleton className="h-40" />
        ) : report.isError ? (
          <QueryError error={report.error} onRetry={() => void report.refetch()} />
        ) : report.data.rows.length === 0 ? (
          <EmptyState title="No sales figures for this period" />
        ) : (
          <BarList
            label="Won value by salesperson"
            barClassName="bg-emerald-600"
            data={report.data.rows.slice(0, 6).map((r) => ({
              key: r.user.id,
              label: r.user.full_name,
              value: Number(r.won_value),
              display: formatMoney(r.won_value, true),
              sub: `${String(r.won_count)} won`,
            }))}
          />
        )}
      </CardBody>
    </Card>
  )
}
