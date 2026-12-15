import { useMutation } from '@tanstack/react-query'
import { Download } from 'lucide-react'

import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { Button } from '@/components/ui/button'
import { Card, CardBody, CardHeader } from '@/components/ui/card'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

import { QueryError } from '@/features/demo/components'

import { env } from '@/config/env'

import { crmApi, type RangeParams, type ScopedRangeParams } from '../../api/client'
import {
  errorMessage,
  useDashboard,
  useLeadReport,
  useOwnerOptions,
  usePerformanceReport,
  usePipelineReport,
} from '../../api/hooks'
import { LEAD_STATUSES, type PerformanceReport } from '../../api/schemas'
import {
  LEAD_SOURCE_LABELS,
  LEAD_STATUS_FILLS,
  LEAD_STATUS_LABELS,
  formatMoney,
  formatPercent,
} from '../../format'
import { BarList, SegmentBar, StatTile } from '../../ui/charts'
import { DataTable, EmptyState, FilterSelect, TableSkeleton } from '../../ui/list'
import { RangeFilter } from '../../ui/RangeFilter'
import { useRangeParams } from '../../ui/range-params'
import { useToast } from '../../ui/toast-context'
import { saveFile } from '../../ui/save-file'
import { RevenueTrendCard } from '../shared/Trend'

const TABS = ['performance', 'revenue', 'pipeline', 'leads', 'tasks'] as const
type Tab = (typeof TABS)[number]

export function ReportsPage() {
  const { range, from, to, params, change, url } = useRangeParams()
  const tab: Tab = (TABS as readonly string[]).includes(url.get('tab'))
    ? (url.get('tab') as Tab)
    : 'performance'
  const people = useOwnerOptions()
  // The performance report has no user filter in the API: it always lists everyone.
  const perPerson = tab === 'performance' || tab === 'tasks'
  const userId = perPerson ? '' : url.get('user')
  const scoped: ScopedRangeParams = { ...params, ...(userId ? { user_id: userId } : {}) }

  return (
    <PageContainer>
      <PageHeader
        title="Reports"
        description={
          env.authMode === 'demo'
            ? 'Sales, revenue, pipeline, lead and task results, computed live from the fictional demo records.'
            : 'Sales, revenue, pipeline, lead and task results for the records you can see.'
        }
      />
      <div className="mb-6 rounded-xl border border-border bg-card p-4 shadow-surface">
        <RangeFilter range={range} from={from} to={to} onChange={change}>
          {perPerson ? null : (
            <FilterSelect
              label="Salesperson"
              value={userId}
              options={people}
              allLabel="Everyone"
              onChange={(value) => {
                url.set({ user: value })
              }}
            />
          )}
        </RangeFilter>
      </div>
      <Tabs
        value={tab}
        onValueChange={(value) => {
          url.set({ tab: value === 'performance' ? '' : value, sort: '' })
        }}
      >
        <TabsList aria-label="Reports">
          <TabsTrigger value="performance">Sales &amp; team performance</TabsTrigger>
          <TabsTrigger value="revenue">Revenue</TabsTrigger>
          <TabsTrigger value="pipeline">Pipeline &amp; won/lost</TabsTrigger>
          <TabsTrigger value="leads">Lead sources &amp; conversion</TabsTrigger>
          <TabsTrigger value="tasks">Tasks</TabsTrigger>
        </TabsList>
        <TabsContent value="performance">
          <PerformanceTab params={params} />
        </TabsContent>
        <TabsContent value="revenue">
          <RevenueTab params={scoped} userId={userId} />
        </TabsContent>
        <TabsContent value="tasks">
          <TasksTab params={params} />
        </TabsContent>
        <TabsContent value="leads">
          <LeadsTab params={scoped} />
        </TabsContent>
        <TabsContent value="pipeline">
          <PipelineTab params={scoped} />
        </TabsContent>
      </Tabs>
    </PageContainer>
  )
}

/** DASH-API-03; it needs `report.performance`, like the report itself. */
function PerformanceCsvButton({
  params,
}: {
  readonly params: RangeParams & { readonly sort: string }
}) {
  const { notify } = useToast()
  const download = useMutation({
    mutationFn: () => crmApi.reports.performanceCsv(params),
    onSuccess: (file) => {
      const period = [params.range, params.from, params.to].filter(Boolean).join('_')
      saveFile(file, `sales-performance_${period}.csv`)
    },
    onError: (error) => {
      notify('error', 'The report was not downloaded', errorMessage(error))
    },
  })
  return (
    <Button
      variant="outline"
      size="sm"
      disabled={download.isPending}
      onClick={() => {
        download.mutate()
      }}
    >
      <Download aria-hidden="true" />
      {download.isPending ? 'Preparing…' : 'Download CSV'}
    </Button>
  )
}

type Row = PerformanceReport['rows'][number] & { readonly id: string }
type TeamRow = PerformanceReport['teams'][number] & { readonly id: string }

function PerformanceTab({ params }: { readonly params: RangeParams }) {
  const { url } = useRangeParams()
  const sort = url.get('sort', '-won_value')
  const report = usePerformanceReport({ ...params, sort })
  if (report.isError)
    return <QueryError error={report.error} onRetry={() => void report.refetch()} />
  const rows: Row[] | undefined = report.data?.rows.map((r) => ({ ...r, id: r.user.id }))
  const teams: TeamRow[] | undefined = report.data?.teams.map((t) => ({ ...t, id: t.team_id }))

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted-foreground">
          Won and lost deals are credited to the owner at close. Select a column header to sort.
        </p>
        <PerformanceCsvButton params={{ ...params, sort }} />
      </div>
      <DataTable
        label="Sales performance by salesperson"
        rows={rows}
        loading={report.isPending}
        refreshing={report.isPlaceholderData}
        sort={sort}
        onSort={(value) => {
          url.set({ sort: value })
        }}
        columns={[
          {
            key: 'user',
            header: 'Salesperson',
            sortKey: 'user',
            cell: (r) => <span className="font-medium">{r.user.full_name}</span>,
          },
          {
            key: 'leads',
            header: 'Leads owned',
            sortKey: 'leads_owned',
            cell: (r) => r.leads_owned,
            className: 'text-right tabular-nums',
          },
          {
            key: 'converted',
            header: 'Converted',
            sortKey: 'leads_converted',
            cell: (r) => r.leads_converted,
            className: 'text-right tabular-nums',
          },
          {
            key: 'won',
            header: 'Won',
            sortKey: 'won_count',
            cell: (r) => r.won_count,
            className: 'text-right tabular-nums',
          },
          {
            key: 'won_value',
            header: 'Won value',
            sortKey: 'won_value',
            cell: (r) => formatMoney(r.won_value),
            className: 'text-right tabular-nums whitespace-nowrap',
          },
          {
            key: 'lost',
            header: 'Lost',
            sortKey: 'lost_count',
            cell: (r) => r.lost_count,
            className: 'text-right tabular-nums',
          },
          {
            key: 'rate',
            header: 'Win rate',
            sortKey: 'win_rate',
            cell: (r) => formatPercent(r.win_rate),
            className: 'text-right tabular-nums',
          },
          {
            key: 'tasks',
            header: 'Tasks done',
            sortKey: 'tasks_completed',
            cell: (r) => r.tasks_completed,
            className: 'hidden md:table-cell text-right tabular-nums',
          },
          {
            key: 'ontime',
            header: 'On time',
            sortKey: 'tasks_on_time_ratio',
            cell: (r) => formatPercent(r.tasks_on_time_ratio),
            className: 'hidden md:table-cell text-right tabular-nums',
          },
        ]}
      />
      <Card>
        <CardHeader title="Team performance" description="Totals of each team's members" />
        <CardBody>
          <DataTable
            label="Team performance"
            rows={teams}
            loading={report.isPending}
            columns={[
              {
                key: 'team',
                header: 'Team',
                cell: (t) => <span className="font-medium">{t.team_name}</span>,
              },
              {
                key: 'members',
                header: 'Members',
                cell: (t) => t.members,
                className: 'text-right tabular-nums',
              },
              {
                key: 'leads',
                header: 'Leads owned',
                cell: (t) => t.leads_owned,
                className: 'text-right tabular-nums',
              },
              {
                key: 'converted',
                header: 'Converted',
                cell: (t) => t.leads_converted,
                className: 'text-right tabular-nums',
              },
              {
                key: 'won',
                header: 'Won',
                cell: (t) => t.won_count,
                className: 'text-right tabular-nums',
              },
              {
                key: 'won_value',
                header: 'Won value',
                cell: (t) => formatMoney(t.won_value),
                className: 'text-right tabular-nums whitespace-nowrap',
              },
              {
                key: 'lost',
                header: 'Lost',
                cell: (t) => t.lost_count,
                className: 'text-right tabular-nums',
              },
              {
                key: 'rate',
                header: 'Win rate',
                cell: (t) => formatPercent(t.win_rate),
                className: 'text-right tabular-nums',
              },
            ]}
          />
        </CardBody>
      </Card>
    </div>
  )
}

function LeadsTab({ params }: { readonly params: ScopedRangeParams }) {
  const report = useLeadReport(params)
  if (report.isError)
    return <QueryError error={report.error} onRetry={() => void report.refetch()} />
  if (!report.data) return <TableSkeleton columns={4} rows={5} />
  const r = report.data
  const sources = r.sources.map((s) => ({ ...s, id: s.source }))
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <StatTile label="Leads created" value={String(r.total)} />
        <StatTile label="Qualified" value={String(r.qualified)} />
        <StatTile label="Converted" value={String(r.converted)} tone="good" />
        <StatTile label="Conversion rate" value={formatPercent(r.conversion_rate)} />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader
            title="Lead status"
            description="Current status of the leads created in the period"
          />
          <CardBody>
            <SegmentBar
              label="Leads by status"
              segments={LEAD_STATUSES.map((s) => ({
                key: s,
                label: LEAD_STATUS_LABELS[s],
                value: r.status[s],
                className: LEAD_STATUS_FILLS[s],
              }))}
            />
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Conversion rate by source" />
          <CardBody>
            <BarList
              label="Conversion rate by source"
              barClassName="bg-emerald-600"
              data={r.sources.map((s) => ({
                key: s.source,
                label: LEAD_SOURCE_LABELS[s.source],
                value: s.conversion_rate ?? 0,
                display: formatPercent(s.conversion_rate),
                sub: `${String(s.converted)} of ${String(s.created)}`,
              }))}
            />
          </CardBody>
        </Card>
      </div>
      <DataTable
        label="Leads by source"
        rows={sources}
        refreshing={report.isPlaceholderData}
        columns={[
          {
            key: 'source',
            header: 'Source',
            cell: (s) => <span className="font-medium">{LEAD_SOURCE_LABELS[s.source]}</span>,
          },
          {
            key: 'created',
            header: 'Created',
            cell: (s) => s.created,
            className: 'text-right tabular-nums',
          },
          {
            key: 'converted',
            header: 'Converted',
            cell: (s) => s.converted,
            className: 'text-right tabular-nums',
          },
          {
            key: 'rate',
            header: 'Conversion rate',
            cell: (s) => formatPercent(s.conversion_rate),
            className: 'text-right tabular-nums',
          },
        ]}
      />
    </div>
  )
}

function PipelineTab({ params }: { readonly params: ScopedRangeParams }) {
  const report = usePipelineReport(params)
  if (report.isError)
    return <QueryError error={report.error} onRetry={() => void report.refetch()} />
  if (!report.data) return <TableSkeleton columns={4} rows={5} />
  const r = report.data
  const owners = r.by_owner.map((o) => ({ ...o, id: o.user.id }))
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <StatTile
          label="Active pipeline"
          value={formatMoney(r.active.value, true)}
          detail={`${String(r.active.count)} open deals (now)`}
        />
        <StatTile
          label="Won in period"
          value={formatMoney(r.won.value, true)}
          tone="good"
          detail={`${String(r.won.count)} deals`}
        />
        <StatTile
          label="Lost in period"
          value={formatMoney(r.lost.value, true)}
          tone="bad"
          detail={`${String(r.lost.count)} deals`}
        />
        <StatTile
          label="Win rate"
          value={formatPercent(r.win_rate)}
          detail={`Average won deal ${formatMoney(r.average_won_value, true)}`}
        />
      </div>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Open pipeline by stage" description="Current, by value" />
          <CardBody>
            <BarList
              label="Open pipeline by stage"
              data={r.stages.map((s) => ({
                key: s.stage.id,
                label: s.stage.name,
                value: Number(s.value),
                display: formatMoney(s.value),
                sub: `${String(s.count)} deals`,
              }))}
            />
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Won vs lost value" description="Deals closed in the period" />
          <CardBody>
            <BarList
              label="Won and lost value"
              barClassName="bg-slate-500"
              data={[
                {
                  key: 'won',
                  label: 'Won',
                  value: Number(r.won.value),
                  display: formatMoney(r.won.value),
                  sub: `${String(r.won.count)} deals`,
                },
                {
                  key: 'lost',
                  label: 'Lost',
                  value: Number(r.lost.value),
                  display: formatMoney(r.lost.value),
                  sub: `${String(r.lost.count)} deals`,
                },
              ]}
            />
          </CardBody>
        </Card>
      </div>
      <DataTable
        label="Won and lost by salesperson"
        rows={owners}
        refreshing={report.isPlaceholderData}
        columns={[
          {
            key: 'user',
            header: 'Owner at close',
            cell: (o) => <span className="font-medium">{o.user.full_name}</span>,
          },
          {
            key: 'won',
            header: 'Won',
            cell: (o) => o.won_count,
            className: 'text-right tabular-nums',
          },
          {
            key: 'won_value',
            header: 'Won value',
            cell: (o) => formatMoney(o.won_value),
            className: 'text-right tabular-nums whitespace-nowrap',
          },
          {
            key: 'lost',
            header: 'Lost',
            cell: (o) => o.lost_count,
            className: 'text-right tabular-nums',
          },
          {
            key: 'lost_value',
            header: 'Lost value',
            cell: (o) => formatMoney(o.lost_value),
            className: 'text-right tabular-nums whitespace-nowrap',
          },
          {
            key: 'rate',
            header: 'Win rate',
            cell: (o) => formatPercent(o.win_rate),
            className: 'text-right tabular-nums',
          },
        ]}
      />
    </div>
  )
}

/** Won value: the monthly trend, then the chosen period by salesperson. */
function RevenueTab({
  params,
  userId,
}: {
  readonly params: ScopedRangeParams
  readonly userId: string
}) {
  const report = usePipelineReport(params)
  if (report.isError)
    return <QueryError error={report.error} onRetry={() => void report.refetch()} />
  if (!report.data) return <TableSkeleton columns={4} rows={5} />
  const r = report.data
  const winners = r.by_owner
    .filter((o) => o.won_count > 0)
    .sort((a, b) => Number(b.won_value) - Number(a.won_value))
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <StatTile label="Won revenue" value={formatMoney(r.won.value, true)} tone="good" />
        <StatTile label="Deals won" value={String(r.won.count)} />
        <StatTile label="Average won deal" value={formatMoney(r.average_won_value, true)} />
        <StatTile label="Win rate" value={formatPercent(r.win_rate)} />
      </div>
      <RevenueTrendCard months={12} userId={userId} />
      <Card>
        <CardHeader
          title="Won revenue by salesperson"
          description="In the period, by owner at close"
        />
        <CardBody>
          {winners.length ? (
            <BarList
              label="Won revenue by salesperson"
              data={winners.map((o) => ({
                key: o.user.id,
                label: o.user.full_name,
                value: Number(o.won_value),
                display: formatMoney(o.won_value),
                sub: `${String(o.won_count)} ${o.won_count === 1 ? 'deal' : 'deals'}`,
              }))}
            />
          ) : (
            <EmptyState title="No deals won in this period" />
          )}
        </CardBody>
      </Card>
    </div>
  )
}

/** Task results from the performance report; tasks open now come from the dashboard. */
function TasksTab({ params }: { readonly params: RangeParams }) {
  const report = usePerformanceReport({ ...params, sort: '-tasks_completed' })
  const now = useDashboard(params)
  const error = report.error ?? now.error
  if (error) {
    return (
      <QueryError
        error={error}
        onRetry={() => {
          void report.refetch()
          void now.refetch()
        }}
      />
    )
  }
  if (!report.data || !now.data) return <TableSkeleton columns={3} rows={5} />
  const rows: Row[] = report.data.rows.map((r) => ({ ...r, id: r.user.id }))
  const done = rows.reduce((sum, r) => sum + r.tasks_completed, 0)
  return (
    <div className="space-y-6">
      <div className="grid gap-4 sm:grid-cols-3">
        <StatTile
          label="Tasks completed"
          value={String(done)}
          tone="good"
          detail="In the period, by the people below"
        />
        <StatTile
          label="Pending tasks"
          value={String(now.data.metrics.pending_tasks)}
          detail="Now, not yet due"
        />
        <StatTile
          label="Overdue follow-ups"
          value={String(now.data.metrics.overdue_follow_ups)}
          tone={now.data.metrics.overdue_follow_ups > 0 ? 'bad' : 'default'}
          detail="Now, past due"
        />
      </div>
      <Card>
        <CardHeader title="Completed tasks by salesperson" description="In the period" />
        <CardBody>
          {done ? (
            <BarList
              label="Completed tasks by salesperson"
              data={rows
                .filter((r) => r.tasks_completed > 0)
                .map((r) => ({
                  key: r.id,
                  label: r.user.full_name,
                  value: r.tasks_completed,
                  sub: `${formatPercent(r.tasks_on_time_ratio)} on time`,
                }))}
            />
          ) : (
            <EmptyState title="No tasks completed in this period" />
          )}
        </CardBody>
      </Card>
    </div>
  )
}
