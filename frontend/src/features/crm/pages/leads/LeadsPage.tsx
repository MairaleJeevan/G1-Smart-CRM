import { Plus, Target } from 'lucide-react'
import { useCallback, useState } from 'react'
import { Link } from 'react-router'

import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { Button } from '@/components/ui/button'

import { useCan } from '@/features/auth/auth-context'
import { QueryError } from '@/features/demo/components'

import type { LeadListParams } from '../../api/client'
import { useLeads, useUsers } from '../../api/hooks'
import {
  LEAD_SOURCES,
  LEAD_STATUSES,
  type LeadSource,
  type LeadStatus,
  type LeadSummary,
} from '../../api/schemas'
import {
  LEAD_SOURCE_LABELS,
  LEAD_STATUS_LABELS,
  formatDate,
  fullName,
  labelled,
} from '../../format'
import { ArchivedBadge, LeadStatusBadge, OwnerCell } from '../../ui/badges'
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
import { LeadFormDialog } from './LeadDialogs'

const UNASSIGNED = 'unassigned'

const COLUMNS: readonly Column<LeadSummary>[] = [
  {
    key: 'name',
    header: 'Name',
    sortKey: 'name',
    cell: (lead) => (
      <div className="min-w-0">
        <Link
          to={`/leads/${lead.id}`}
          className="font-medium text-foreground hover:text-primary hover:underline focus-visible:rounded-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
        >
          {fullName(lead)}
        </Link>
        <p className="truncate text-xs text-muted-foreground">{lead.email ?? lead.phone ?? '—'}</p>
      </div>
    ),
  },
  {
    key: 'company',
    header: 'Company',
    cell: (lead) => lead.company_name ?? <span className="text-muted-foreground">—</span>,
    className: 'hidden md:table-cell',
  },
  {
    key: 'status',
    header: 'Status',
    sortKey: 'status',
    cell: (lead) => (
      <span className="inline-flex gap-1">
        <LeadStatusBadge status={lead.status} />
        {lead.archived ? <ArchivedBadge /> : null}
      </span>
    ),
  },
  {
    key: 'source',
    header: 'Source',
    cell: (lead) => LEAD_SOURCE_LABELS[lead.source],
    className: 'hidden lg:table-cell',
  },
  {
    key: 'owner',
    header: 'Owner',
    sortKey: 'owner',
    cell: (lead) => <OwnerCell owner={lead.owner} />,
  },
  {
    key: 'created',
    header: 'Created',
    sortKey: 'created_at',
    cell: (lead) => formatDate(lead.created_at),
    className: 'hidden sm:table-cell whitespace-nowrap',
  },
]

export function LeadsPage() {
  const url = useUrlState()
  const canCreate = useCan('record.create')
  const [creating, setCreating] = useState(false)
  const users = useUsers()
  const owner = url.get('owner')
  const sort = url.get('sort', '-created_at')
  const status = url.get('status') as LeadStatus | ''
  const source = url.get('source') as LeadSource | ''
  const canArchive = useCan('record.archive')
  const archived = canArchive && url.get('archived') === 'only'

  const params: LeadListParams = {
    page: url.page,
    sort,
    q: url.get('q'),
    ...(status ? { status: [status] } : {}),
    ...(source ? { source: [source] } : {}),
    ...(owner === UNASSIGNED ? { unassigned: true } : owner ? { owner_id: owner } : {}),
    ...(archived ? { archived: 'only' as const } : {}),
  }
  const leads = useLeads(params)
  const { set } = url
  const onSearch = useCallback(
    (q: string) => {
      set({ q })
    },
    [set],
  )
  const filtered = Boolean(url.get('q') || status || source || owner || archived)

  return (
    <PageContainer>
      <PageHeader
        title="Leads"
        description="Prospects before they become customers. Filter, sort and open a lead to work it through to conversion."
        actions={
          canCreate ? (
            <Button
              onClick={() => {
                setCreating(true)
              }}
            >
              <Plus aria-hidden="true" />
              New lead
            </Button>
          ) : undefined
        }
      />
      <Toolbar
        onClear={
          filtered
            ? () => {
                url.set({ q: '', status: '', source: '', owner: '', archived: '' })
              }
            : undefined
        }
      >
        <SearchBox label="Search leads" value={url.get('q')} onChange={onSearch} />
        <FilterSelect
          label="Status"
          value={status}
          options={labelled(LEAD_STATUSES, LEAD_STATUS_LABELS)}
          onChange={(value) => {
            url.set({ status: value })
          }}
          allLabel="All statuses"
        />
        <FilterSelect
          label="Source"
          value={source}
          options={labelled(LEAD_SOURCES, LEAD_SOURCE_LABELS)}
          onChange={(value) => {
            url.set({ source: value })
          }}
          allLabel="All sources"
        />
        <FilterSelect
          label="Owner"
          value={owner}
          options={[
            { value: UNASSIGNED, label: 'Unassigned' },
            ...(users.data ?? [])
              .filter((u) => u.role !== 'viewer')
              .map((u) => ({ value: u.id, label: u.full_name })),
          ]}
          onChange={(value) => {
            url.set({ owner: value })
          }}
          allLabel="All owners"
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
      {leads.isError ? (
        <QueryError error={leads.error} onRetry={() => void leads.refetch()} />
      ) : (
        <>
          <DataTable
            label="Leads"
            columns={COLUMNS}
            rows={leads.data?.data}
            loading={leads.isPending}
            refreshing={leads.isPlaceholderData}
            rowHref={(lead) => `/leads/${lead.id}`}
            sort={sort}
            onSort={(value) => {
              url.set({ sort: value })
            }}
            empty={
              <EmptyState
                icon={Target}
                title={filtered ? 'No leads match these filters' : 'No leads yet'}
                description={
                  filtered
                    ? 'Try a different search or clear the filters.'
                    : 'Create the first lead to start the pipeline.'
                }
              />
            }
          />
          <Pagination
            meta={leads.data?.meta}
            noun="leads"
            onPage={(page) => {
              url.set({ page: String(page) })
            }}
          />
        </>
      )}
      <LeadFormDialog open={creating} onOpenChange={setCreating} />
    </PageContainer>
  )
}
