import { ChevronLeft, ChevronRight, Inbox, SearchX } from 'lucide-react'
import { Link, useSearchParams } from 'react-router'

import { StatusPanel } from '@/components/feedback/StatusPanel'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { Button } from '@/components/ui/button'
import type { PageMeta } from '@/lib/api/contract'
import { cn } from '@/lib/utils'

import { LEAD_STATUSES, leadStatusSchema, type LeadStatus, type LeadSummary } from './api'
import { LoadingRegion, QueryError, Skeleton, StatusBadge } from './components'
import { formatDateTime, fullName, STATUS_LABELS } from './labels'
import { useLeads } from './queries'

/** Filters live in the address (`?status=new&status=contacted&page=2`), so they can be shared. */
function readParams(params: URLSearchParams): {
  readonly statuses: readonly LeadStatus[]
  readonly page: number
} {
  const chosen = new Set(
    params.getAll('status').flatMap((value) => {
      const parsed = leadStatusSchema.safeParse(value)
      return parsed.success ? [parsed.data] : []
    }),
  )
  const page = Number(params.get('page') ?? '1')
  return {
    // Canonical order, so the same filter always uses the same cache entry.
    statuses: LEAD_STATUSES.filter((status) => chosen.has(status)),
    page: Number.isInteger(page) && page >= 1 ? page : 1,
  }
}

function writeParams(statuses: readonly LeadStatus[], page: number): URLSearchParams {
  const params = new URLSearchParams()
  for (const status of statuses) params.append('status', status)
  if (page > 1) params.set('page', String(page))
  return params
}

function StatusFilter({
  selected,
  onChange,
}: {
  readonly selected: readonly LeadStatus[]
  readonly onChange: (statuses: readonly LeadStatus[]) => void
}) {
  return (
    <div role="group" aria-label="Filter by status" className="flex flex-wrap items-center gap-2">
      {LEAD_STATUSES.map((status) => {
        const pressed = selected.includes(status)
        return (
          <button
            key={status}
            type="button"
            aria-pressed={pressed}
            onClick={() => {
              onChange(pressed ? selected.filter((s) => s !== status) : [...selected, status])
            }}
            className={cn(
              'h-8 rounded-full border px-3.5 text-sm font-medium transition-colors outline-none focus-visible:ring-2 focus-visible:ring-ring',
              pressed
                ? 'border-primary bg-primary text-primary-foreground'
                : 'border-input bg-card text-foreground hover:bg-accent hover:text-accent-foreground',
            )}
          >
            {STATUS_LABELS[status]}
          </button>
        )
      })}
      {selected.length > 0 ? (
        <Button
          variant="link"
          size="sm"
          onClick={() => {
            onChange([])
          }}
        >
          Clear filters
        </Button>
      ) : null}
    </div>
  )
}

function OwnerName({ lead }: { readonly lead: LeadSummary }) {
  return lead.owner ? (
    <span>{lead.owner.full_name}</span>
  ) : (
    <span className="text-muted-foreground">Unassigned</span>
  )
}

function LeadTable({ leads }: { readonly leads: readonly LeadSummary[] }) {
  return (
    <>
      {/* Wide screens: a table. */}
      <div className="hidden overflow-hidden rounded-xl border border-border bg-card shadow-surface md:block">
        <table className="w-full text-left text-sm">
          <caption className="sr-only">Leads</caption>
          <thead className="border-b border-border bg-muted/60 text-xs font-medium tracking-wide text-muted-foreground uppercase">
            <tr>
              <th scope="col" className="px-5 py-3 font-medium">
                Name
              </th>
              <th scope="col" className="px-5 py-3 font-medium">
                Company
              </th>
              <th scope="col" className="px-5 py-3 font-medium">
                Status
              </th>
              <th scope="col" className="px-5 py-3 font-medium">
                Owner
              </th>
              <th scope="col" className="px-5 py-3 font-medium">
                Created
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {leads.map((lead) => (
              <tr key={lead.id} className="transition-colors hover:bg-muted/40">
                <td className="px-5 py-3.5 font-medium">
                  <Link
                    to={`/leads/${lead.id}`}
                    className="text-foreground underline-offset-4 outline-none hover:text-primary hover:underline focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    {fullName(lead)}
                  </Link>
                </td>
                <td className="px-5 py-3.5 text-foreground">
                  {lead.company_name ?? <span className="text-muted-foreground">None</span>}
                </td>
                <td className="px-5 py-3.5">
                  <StatusBadge status={lead.status} />
                </td>
                <td className="px-5 py-3.5 text-foreground">
                  <OwnerName lead={lead} />
                </td>
                <td className="px-5 py-3.5 whitespace-nowrap text-muted-foreground">
                  {formatDateTime(lead.created_at, false)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* Narrow screens: a list of cards. */}
      <ul className="grid gap-3 md:hidden" aria-label="Leads">
        {leads.map((lead) => (
          <li key={lead.id}>
            <Link
              to={`/leads/${lead.id}`}
              className="block rounded-xl border border-border bg-card p-4 shadow-surface outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="truncate font-medium text-foreground">{fullName(lead)}</p>
                  <p className="truncate text-sm text-muted-foreground">
                    {lead.company_name ?? 'No company'}
                  </p>
                </div>
                <StatusBadge status={lead.status} />
              </div>
              <div className="mt-3 flex justify-between gap-3 text-xs text-muted-foreground">
                <OwnerName lead={lead} />
                <span>{formatDateTime(lead.created_at, false)}</span>
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </>
  )
}

function Pagination({
  meta,
  onPage,
}: {
  readonly meta: PageMeta
  readonly onPage: (page: number) => void
}) {
  if (meta.total_pages <= 1) return null
  return (
    <nav aria-label="Pagination" className="mt-6 flex items-center justify-between gap-4">
      <p className="text-sm text-muted-foreground">
        Page {meta.page} of {meta.total_pages}
      </p>
      <div className="flex gap-2">
        <Button
          variant="outline"
          size="sm"
          disabled={meta.page <= 1}
          onClick={() => {
            onPage(meta.page - 1)
          }}
        >
          <ChevronLeft aria-hidden="true" />
          Previous
        </Button>
        <Button
          variant="outline"
          size="sm"
          disabled={meta.page >= meta.total_pages}
          onClick={() => {
            onPage(meta.page + 1)
          }}
        >
          Next
          <ChevronRight aria-hidden="true" />
        </Button>
      </div>
    </nav>
  )
}

export function LeadsPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const { statuses, page } = readParams(searchParams)
  const query = useLeads({ statuses, page })

  const update = (nextStatuses: readonly LeadStatus[], nextPage: number) => {
    setSearchParams(writeParams(nextStatuses, nextPage))
  }

  let content
  if (query.isPending) {
    content = (
      <LoadingRegion label="Loading leads">
        <div className="grid gap-2">
          {Array.from({ length: 6 }, (_, index) => (
            <Skeleton key={index} className="h-14 rounded-lg" />
          ))}
        </div>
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
  } else if (query.data.data.length === 0) {
    const filtered = statuses.length > 0
    content = (
      <StatusPanel
        icon={filtered ? SearchX : Inbox}
        title={filtered ? 'No leads match these filters' : 'No leads yet'}
      >
        {filtered ? (
          <>
            <p>Choose other statuses, or clear the filters.</p>
            <Button
              variant="outline"
              className="mt-6"
              onClick={() => {
                update([], 1)
              }}
            >
              Clear filters
            </Button>
          </>
        ) : page > 1 ? (
          <>
            <p>This page is past the end of the list.</p>
            <Button
              variant="outline"
              className="mt-6"
              onClick={() => {
                update(statuses, 1)
              }}
            >
              Go to the first page
            </Button>
          </>
        ) : (
          <p>The demo backend has no leads. Restart it to restore the sample data.</p>
        )}
      </StatusPanel>
    )
  } else {
    const meta = query.data.meta
    content = (
      <div className={cn(query.isPlaceholderData && 'opacity-60 transition-opacity')}>
        {meta ? (
          <p className="mb-3 text-sm text-muted-foreground" aria-live="polite">
            {meta.total_items} {meta.total_items === 1 ? 'lead' : 'leads'}
          </p>
        ) : null}
        <LeadTable leads={query.data.data} />
        {meta ? (
          <Pagination
            meta={meta}
            onPage={(next) => {
              update(statuses, next)
            }}
          />
        ) : null}
      </div>
    )
  }

  return (
    <PageContainer>
      <PageHeader title="Leads" description="Leads of the demo organization, newest first." />
      <div className="mb-6">
        <StatusFilter
          selected={statuses}
          onChange={(next) => {
            update(next, 1)
          }}
        />
      </div>
      {content}
    </PageContainer>
  )
}
