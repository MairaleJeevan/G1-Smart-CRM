import {
  AlarmClock,
  CalendarCheck,
  CircleDollarSign,
  ListTodo,
  Percent,
  Target,
  ThumbsDown,
  TrendingUp,
  Trophy,
  UserCheck,
} from 'lucide-react'

import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { Card, CardBody, CardHeader } from '@/components/ui/card'

import { env } from '@/config/env'
import { useCan } from '@/features/auth/auth-context'
import { QueryError, Skeleton } from '@/features/demo/components'
import { cn } from '@/lib/utils'

import { useActingUser, useDashboard, useIsTeamLead, useOwnerOptions } from '../../api/hooks'
import { LEAD_STATUSES, type Dashboard } from '../../api/schemas'
import {
  LEAD_STATUS_FILLS,
  LEAD_STATUS_LABELS,
  formatMoney,
  formatPercent,
  roleLabel,
} from '../../format'
import { BarList, SegmentBar, StatTile } from '../../ui/charts'
import { EmptyState, FilterSelect } from '../../ui/list'
import { RangeFilter } from '../../ui/RangeFilter'
import { useRangeParams } from '../../ui/range-params'
import { RevenueTrendCard } from '../shared/Trend'
import {
  ConversionCard,
  MoreLink,
  MyTasksCard,
  OverdueCard,
  RecentActivitiesCard,
  RecentLeadsCard,
  RecentNotificationsCard,
  SalesPerformanceCard,
  SourcesCard,
  UpcomingClosesCard,
} from './cards'

export function DashboardPage() {
  const acting = useActingUser()
  const people = useOwnerOptions()
  const teamLead = useIsTeamLead()
  const { range, from, to, params, change, url } = useRangeParams()
  // The API accepts user_id from Org Admins and Sales Managers only (DASH-API-01).
  const userId = teamLead ? url.get('user') : ''
  const dashboard = useDashboard({ ...params, ...(userId ? { user_id: userId } : {}) })
  // DASH-10: the performance report needs report.performance (LLD 3.5.4, 7.9.2).
  const canSeePerformance = useCan('report.performance')
  const m = dashboard.data?.metrics

  return (
    <PageContainer>
      <PageHeader
        title="Dashboard"
        description={
          env.authMode === 'session'
            ? 'Sales metrics for the records you can see.'
            : acting
              ? `Viewing as ${acting.full_name} (${roleLabel(acting.role)}). All figures are computed live from the fictional demo records.`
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
        >
          {teamLead ? (
            <FilterSelect
              label="Salesperson"
              value={userId}
              options={people}
              allLabel="Everyone"
              onChange={(value) => {
                url.set({ user: value })
              }}
            />
          ) : null}
        </RangeFilter>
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
          className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-5"
        >
          <span className="sr-only">Loading dashboard…</span>
          {Array.from({ length: 10 }, (_, i) => (
            <Skeleton key={i} className="h-24" />
          ))}
        </div>
      ) : (
        <div
          className={cn(
            'space-y-6 transition-opacity',
            dashboard.isPlaceholderData && 'opacity-60',
          )}
        >
          <KeyFigures metrics={m} />
          <div className="grid gap-6 xl:grid-cols-3">
            <RevenueTrendCard months={6} userId={userId} className="xl:col-span-2" />
            <ConversionCard metrics={m} />
          </div>
          <div className="grid gap-6 xl:grid-cols-3">
            <Card className="xl:col-span-2">
              <CardHeader
                title="Pipeline by stage"
                description="Open deals now, by value"
                action={<MoreLink to="/deals">Open board</MoreLink>}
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
          <div className="grid gap-6 lg:grid-cols-2">
            <SourcesCard metrics={m} />
            {canSeePerformance ? (
              <SalesPerformanceCard params={params} userId={userId} />
            ) : (
              <UpcomingClosesCard closes={m.upcoming_closes} />
            )}
          </div>
          <div className="grid gap-6 lg:grid-cols-2 xl:grid-cols-3">
            <OverdueCard userId={userId} />
            <MyTasksCard />
            {canSeePerformance ? <UpcomingClosesCard closes={m.upcoming_closes} /> : null}
          </div>
          <div className="grid gap-6 xl:grid-cols-3">
            <RecentActivitiesCard className="xl:col-span-2" />
            <div className="space-y-6">
              <RecentLeadsCard userId={userId} />
              {env.authMode === 'session' ? <RecentNotificationsCard /> : null}
            </div>
          </div>
        </div>
      )}
    </PageContainer>
  )
}

function KeyFigures({ metrics: m }: { readonly metrics: Dashboard['metrics'] }) {
  return (
    <section aria-label="Key figures" className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-5">
      <StatTile
        label="Total leads"
        value={String(m.total_leads)}
        icon={Target}
        detail="Created in the period"
      />
      <StatTile
        label="Qualified leads"
        value={String(m.qualified_leads)}
        icon={UserCheck}
        detail="Of the leads created"
      />
      <StatTile
        label="Conversion rate"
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
        label="Upcoming closes"
        value={formatMoney(m.upcoming_closes.value, true)}
        icon={CalendarCheck}
        detail={`${String(m.upcoming_closes.count)} deals in 30 days`}
      />
      <StatTile
        label="Won revenue"
        value={formatMoney(m.won.value, true)}
        icon={Trophy}
        tone="good"
        detail={`${String(m.won.count)} deals closed won`}
      />
      <StatTile
        label="Lost deals"
        value={String(m.lost.count)}
        icon={ThumbsDown}
        detail={`${formatMoney(m.lost.value, true)} lost value`}
      />
      <StatTile
        label="Win rate"
        value={formatPercent(m.win_rate)}
        icon={TrendingUp}
        detail="Won ÷ won and lost"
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
  )
}
