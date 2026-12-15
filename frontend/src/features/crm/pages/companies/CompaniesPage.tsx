import { Building2, Plus } from 'lucide-react'
import { useCallback, useState } from 'react'
import { Link } from 'react-router'

import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { Button } from '@/components/ui/button'

import { useCan } from '@/features/auth/auth-context'
import { QueryError } from '@/features/demo/components'

import type { CustomerListParams } from '../../api/client'
import { useCustomers, useUsers } from '../../api/hooks'
import { COMPANY_SIZES, type CompanySize, type CustomerSummary } from '../../api/schemas'
import { COMPANY_SIZE_LABELS, formatDate, labelled } from '../../format'
import { ArchivedBadge, OwnerCell } from '../../ui/badges'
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
import { CompanyFormDialog } from './CompanyFormDialog'

const COLUMNS: readonly Column<CustomerSummary>[] = [
  {
    key: 'name',
    header: 'Company',
    sortKey: 'name',
    cell: (c) => (
      <div className="min-w-0">
        <span className="inline-flex items-center gap-1.5">
          <Link
            to={`/companies/${c.id}`}
            className="font-medium text-foreground hover:text-primary hover:underline focus-visible:rounded-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
          >
            {c.name}
          </Link>
          {c.archived ? <ArchivedBadge /> : null}
        </span>
        <p className="truncate text-xs text-muted-foreground">{c.website ?? c.phone ?? '—'}</p>
      </div>
    ),
  },
  {
    key: 'industry',
    header: 'Industry',
    cell: (c) => c.industry ?? '—',
    className: 'hidden md:table-cell',
  },
  {
    key: 'size',
    header: 'Size',
    cell: (c) => (c.company_size ? COMPANY_SIZE_LABELS[c.company_size] : '—'),
    className: 'hidden lg:table-cell',
  },
  {
    key: 'contacts',
    header: 'Contacts',
    cell: (c) => c.contact_count,
    className: 'text-right tabular-nums',
  },
  { key: 'owner', header: 'Owner', sortKey: 'owner', cell: (c) => <OwnerCell owner={c.owner} /> },
  {
    key: 'created',
    header: 'Created',
    sortKey: 'created_at',
    cell: (c) => formatDate(c.created_at),
    className: 'hidden sm:table-cell whitespace-nowrap',
  },
]

export function CompaniesPage() {
  const url = useUrlState()
  const canCreate = useCan('record.create')
  const [creating, setCreating] = useState(false)
  const users = useUsers()
  const all = useCustomers({ page_size: 100 })
  const sort = url.get('sort', 'name')
  const industry = url.get('industry')
  const size = url.get('size') as CompanySize | ''
  const owner = url.get('owner')
  const canArchive = useCan('record.archive')
  const archived = canArchive && url.get('archived') === 'only'
  const params: CustomerListParams = {
    page: url.page,
    sort,
    q: url.get('q'),
    ...(industry ? { industry } : {}),
    ...(size ? { company_size: size } : {}),
    ...(owner ? { owner_id: owner } : {}),
    ...(archived ? { archived: 'only' as const } : {}),
  }
  const companies = useCustomers(params)
  const industries = [
    ...new Set(
      (all.data?.data ?? []).map((c) => c.industry).filter((i): i is string => Boolean(i)),
    ),
  ].sort()
  const { set } = url
  const onSearch = useCallback(
    (q: string) => {
      set({ q })
    },
    [set],
  )
  const filtered = Boolean(url.get('q') || industry || size || owner || archived)

  return (
    <PageContainer>
      <PageHeader
        title="Companies"
        description="Organizations you sell to, with their contacts, deals, leads and activity."
        actions={
          canCreate ? (
            <Button
              onClick={() => {
                setCreating(true)
              }}
            >
              <Plus aria-hidden="true" />
              New company
            </Button>
          ) : undefined
        }
      />
      <Toolbar
        onClear={
          filtered
            ? () => {
                url.set({ q: '', industry: '', size: '', owner: '', archived: '' })
              }
            : undefined
        }
      >
        <SearchBox label="Search companies" value={url.get('q')} onChange={onSearch} />
        <FilterSelect
          label="Industry"
          value={industry}
          options={industries.map((i) => ({ value: i, label: i }))}
          onChange={(value) => {
            url.set({ industry: value })
          }}
          allLabel="All industries"
        />
        <FilterSelect
          label="Size"
          value={size}
          options={labelled(COMPANY_SIZES, COMPANY_SIZE_LABELS)}
          onChange={(value) => {
            url.set({ size: value })
          }}
          allLabel="All sizes"
        />
        <FilterSelect
          label="Owner"
          value={owner}
          options={(users.data ?? [])
            .filter((u) => u.role !== 'viewer')
            .map((u) => ({ value: u.id, label: u.full_name }))}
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
      {companies.isError ? (
        <QueryError error={companies.error} onRetry={() => void companies.refetch()} />
      ) : (
        <>
          <DataTable
            label="Companies"
            columns={COLUMNS}
            rows={companies.data?.data}
            loading={companies.isPending}
            refreshing={companies.isPlaceholderData}
            rowHref={(c) => `/companies/${c.id}`}
            sort={sort}
            onSort={(value) => {
              url.set({ sort: value })
            }}
            empty={
              <EmptyState
                icon={Building2}
                title={filtered ? 'No companies match these filters' : 'No companies yet'}
                description={
                  filtered
                    ? 'Try a different search or clear the filters.'
                    : 'Create a company or convert a qualified lead.'
                }
              />
            }
          />
          <Pagination
            meta={companies.data?.meta}
            noun="companies"
            onPage={(page) => {
              url.set({ page: String(page) })
            }}
          />
        </>
      )}
      <CompanyFormDialog open={creating} onOpenChange={setCreating} />
    </PageContainer>
  )
}
