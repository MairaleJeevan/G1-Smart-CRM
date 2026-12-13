import { ArrowRight, Inbox } from 'lucide-react'
import { Link } from 'react-router'

import { StatusPanel } from '@/components/feedback/StatusPanel'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { Button } from '@/components/ui/button'

import { LEAD_STATUSES, type LeadStatus, type LeadStatusCounts } from './api'
import { LoadingRegion, QueryError, Skeleton } from './components'
import { STATUS_LABELS } from './labels'
import { useDashboardCounts, useDemoInfo } from './queries'

/** The headline tiles: total plus the four stages of the main funnel. */
const TILES: readonly { readonly key: keyof LeadStatusCounts; readonly label: string }[] = [
  { key: 'total', label: 'Total leads' },
  { key: 'new', label: 'New' },
  { key: 'contacted', label: 'Contacted' },
  { key: 'qualified', label: 'Qualified' },
  { key: 'converted', label: 'Converted' },
]

function leadsLink(key: keyof LeadStatusCounts): string {
  return key === 'total' ? '/leads' : `/leads?status=${key}`
}

function StatTiles({ counts }: { readonly counts: LeadStatusCounts }) {
  return (
    <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3 xl:grid-cols-5">
      {TILES.map((tile) => (
        <li key={tile.key} className={tile.key === 'total' ? 'col-span-2 sm:col-span-1' : ''}>
          <Link
            to={leadsLink(tile.key)}
            className="group flex h-full flex-col rounded-xl border border-border bg-card p-5 shadow-surface transition-shadow outline-none hover:shadow-raised focus-visible:ring-2 focus-visible:ring-ring"
          >
            <span className="text-sm font-medium text-muted-foreground">{tile.label}</span>
            <span className="mt-2 text-3xl font-semibold tracking-tight text-foreground tabular-nums">
              {counts[tile.key]}
            </span>
            <span className="mt-3 inline-flex items-center gap-1 text-xs font-medium text-primary opacity-80 group-hover:opacity-100">
              View leads
              <ArrowRight aria-hidden="true" className="size-3" />
            </span>
          </Link>
        </li>
      ))}
    </ul>
  )
}

/**
 * Leads by status: one series, so one hue and no legend. Every row names its status and
 * prints its count, so the list is its own table view and needs no tooltip.
 */
function StatusBreakdown({ counts }: { readonly counts: LeadStatusCounts }) {
  const max = Math.max(1, ...LEAD_STATUSES.map((status) => counts[status]))
  return (
    <section
      aria-labelledby="status-breakdown"
      className="rounded-xl border border-border bg-card p-6 shadow-surface"
    >
      <h2 id="status-breakdown" className="text-sm font-semibold text-foreground">
        Leads by status
      </h2>
      <ul className="mt-5 grid gap-3.5">
        {LEAD_STATUSES.map((status: LeadStatus) => {
          const value = counts[status]
          const share = counts.total > 0 ? Math.round((value / counts.total) * 100) : 0
          return (
            <li key={status} className="grid grid-cols-[6.5rem_1fr_4.5rem] items-center gap-3">
              <Link
                to={`/leads?status=${status}`}
                className="truncate text-sm text-foreground underline-offset-4 outline-none hover:underline focus-visible:ring-2 focus-visible:ring-ring"
              >
                {STATUS_LABELS[status]}
              </Link>
              <div className="h-2 rounded-full bg-muted" aria-hidden="true">
                <div
                  className="h-2 rounded-full bg-primary"
                  style={{ width: `${String((value / max) * 100)}%` }}
                />
              </div>
              <span className="text-right text-sm text-foreground tabular-nums">
                {value}
                <span className="ml-1.5 text-xs text-muted-foreground">{share}%</span>
              </span>
            </li>
          )
        })}
      </ul>
    </section>
  )
}

function AboutDemo() {
  const info = useDemoInfo()
  return (
    <section
      aria-labelledby="about-demo"
      className="rounded-xl border border-border bg-card p-6 shadow-surface"
    >
      <h2 id="about-demo" className="text-sm font-semibold text-foreground">
        About this demo
      </h2>
      {info.isSuccess ? (
        <dl className="mt-4 grid gap-3 text-sm">
          <div>
            <dt className="text-muted-foreground">Acting as</dt>
            <dd className="text-foreground">{info.data.data.acting_user.full_name}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Storage</dt>
            <dd className="text-foreground">{info.data.data.storage}</dd>
          </div>
          <div>
            <dt className="text-muted-foreground">Sign-in</dt>
            <dd className="text-foreground">{info.data.data.authentication}</dd>
          </div>
        </dl>
      ) : info.isError ? (
        <p className="mt-4 text-sm text-muted-foreground">Demo details are not available.</p>
      ) : (
        <div className="mt-4 grid gap-3" aria-hidden="true">
          <Skeleton className="h-9" />
          <Skeleton className="h-9" />
          <Skeleton className="h-9" />
        </div>
      )}
    </section>
  )
}

export function DashboardPage() {
  const query = useDashboardCounts()

  let content
  if (query.isPending) {
    content = (
      <LoadingRegion label="Loading dashboard">
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 xl:grid-cols-5">
          {TILES.map((tile) => (
            <Skeleton key={tile.key} className="h-32 rounded-xl" />
          ))}
        </div>
        <Skeleton className="mt-6 h-64 rounded-xl" />
      </LoadingRegion>
    )
  } else if (query.isError) {
    content = (
      <QueryError
        error={query.error}
        onRetry={() => {
          void query.refetch()
        }}
      />
    )
  } else if (query.data.data.total === 0) {
    content = (
      <StatusPanel icon={Inbox} title="No leads yet">
        <p>The demo backend has no leads. Restart it to restore the sample data.</p>
      </StatusPanel>
    )
  } else {
    const counts = query.data.data
    content = (
      <>
        <StatTiles counts={counts} />
        <div className="mt-6 grid gap-6 lg:grid-cols-[2fr_1fr]">
          <StatusBreakdown counts={counts} />
          <AboutDemo />
        </div>
      </>
    )
  }

  return (
    <PageContainer>
      <PageHeader
        title="Dashboard"
        description="Lead counts by status for the demo organization."
        actions={
          <Button asChild variant="outline">
            <Link to="/leads">
              All leads
              <ArrowRight aria-hidden="true" />
            </Link>
          </Button>
        }
      />
      {content}
    </PageContainer>
  )
}
