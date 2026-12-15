import { Plus, Target } from 'lucide-react'
import { useCallback, useState } from 'react'
import { Link } from 'react-router'

import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { Button } from '@/components/ui/button'

import { useCan } from '@/features/auth/auth-context'
import { QueryError } from '@/features/demo/components'

import type { LeadListParams } from '../../api/client'
import { useIsTeamLead, useLeads, useOwnerOptions } from '../../api/hooks'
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
import { ArchivedBadge, LeadScore, LeadStatusBadge, OwnerCell } from '../../ui/badges'
import {
  DataTable,
  EmptyState,
  FilterDates,
  FilterSelect,
  Pagination,
  SearchBox,
  Toolbar,
  type Column,
} from '../../ui/list'
import { useUrlState } from '../../ui/url-state'
import { BulkLeadActions } from './BulkLeadActions'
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
        <p className="truncate text-xs text-muted-foreground">{lead.email ?? '—'}</p>
      </div>
    ),
  },
  {
    key: 'phone',
    header: 'Phone',
    cell: (lead) => lead.phone ?? <span className="text-muted-foreground">—</span>,
    className: 'hidden 2xl:table-cell whitespace-nowrap tabular-nums',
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
    key: 'score',
    header: 'AI score',
    cell: (lead) => <LeadScore score={lead.ai_score} category={lead.ai_category} />,
    className: 'hidden lg:table-cell',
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
  const people = useOwnerOptions()
  // LEAD-15: bulk changes are for Org Admins and Sales Managers.
  const canBulk = useIsTeamLead()
  const [selected, setSelected] = useState<ReadonlySet<string>>(new Set())
  const owner = url.get('owner')
  const sort = url.get('sort', '-created_at')
  const status = url.get('status') as LeadStatus | ''
  const source = url.get('source') as LeadSource | ''
  const canArchive = useCan('record.archive')
  const archived = canArchive && url.get('archived') === 'only'

  const createdFrom = url.get('created_from')
  const createdTo = url.get('created_to')

  const params: LeadListParams = {
    page: url.page,
    sort,
    q: url.get('q'),
    ...(status ? { status: [status] } : {}),
    ...(source ? { source: [source] } : {}),
    ...(owner === UNASSIGNED ? { unassigned: true } : owner ? { owner_id: owner } : {}),
    ...(createdFrom ? { created_from: createdFrom } : {}),
    ...(createdTo ? { created_to: createdTo } : {}),
    ...(archived ? { archived: 'only' as const } : {}),
  }
  const leads = useLeads(params)
  // Only leads on screen can be changed in bulk; a filter or page change drops the others.
  const selectedLeads = (leads.data?.data ?? []).filter((lead) => selected.has(lead.id))
  const { set } = url
  const onSearch = useCallback(
    (q: string) => {
      set({ q })
    },
    [set],
  )
  const filtered = Boolean(
    url.get('q') || status || source || owner || createdFrom || createdTo || archived,
  )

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
                url.set({
                  q: '',
                  status: '',
                  source: '',
                  owner: '',
                  created_from: '',
                  created_to: '',
                  archived: '',
                })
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
          options={[{ value: UNASSIGNED, label: 'Unassigned' }, ...people]}
          onChange={(value) => {
            url.set({ owner: value })
          }}
          allLabel="All owners"
        />
        <FilterDates
          label="Created"
          from={createdFrom}
          to={createdTo}
          onChange={({ from, to }) => {
            url.set({ created_from: from, created_to: to })
          }}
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
          {canBulk ? (
            <BulkLeadActions
              leads={selectedLeads}
              onClear={() => {
                setSelected(new Set())
              }}
            />
          ) : null}
          <DataTable
            label="Leads"
            columns={COLUMNS}
            rows={leads.data?.data}
            loading={leads.isPending}
            refreshing={leads.isPlaceholderData}
            rowHref={(lead) => `/leads/${lead.id}`}
            selection={
              canBulk && !archived
                ? { ids: selected, onChange: setSelected, rowLabel: fullName }
                : undefined
            }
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
