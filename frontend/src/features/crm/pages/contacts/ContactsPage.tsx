import { Contact, Plus } from 'lucide-react'
import { useCallback, useState } from 'react'
import { Link } from 'react-router'

import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { Button } from '@/components/ui/button'

import { useCan } from '@/features/auth/auth-context'
import { QueryError } from '@/features/demo/components'

import type { ContactListParams } from '../../api/client'
import { useContacts, useCustomers, useUsers } from '../../api/hooks'
import type { ContactSummary } from '../../api/schemas'
import { formatDate, fullName } from '../../format'
import { ArchivedBadge, OwnerCell, RecordLinkView } from '../../ui/badges'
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
import { ContactFormDialog } from './ContactFormDialog'

const COLUMNS: readonly Column<ContactSummary>[] = [
  {
    key: 'name',
    header: 'Name',
    sortKey: 'name',
    cell: (c) => (
      <div className="min-w-0">
        <span className="inline-flex items-center gap-1.5">
          <Link
            to={`/contacts/${c.id}`}
            className="font-medium text-foreground hover:text-primary hover:underline focus-visible:rounded-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
          >
            {fullName(c)}
          </Link>
          {c.archived ? <ArchivedBadge /> : null}
        </span>
        <p className="truncate text-xs text-muted-foreground">{c.designation ?? '—'}</p>
      </div>
    ),
  },
  { key: 'company', header: 'Company', cell: (c) => <RecordLinkView link={c.customer} /> },
  { key: 'email', header: 'Email', cell: (c) => c.email ?? '—', className: 'hidden lg:table-cell' },
  {
    key: 'phone',
    header: 'Phone',
    cell: (c) => c.phone ?? '—',
    className: 'hidden xl:table-cell whitespace-nowrap',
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

export function ContactsPage() {
  const url = useUrlState()
  const canCreate = useCan('record.create')
  const [creating, setCreating] = useState(false)
  const users = useUsers()
  const companies = useCustomers({ page_size: 100, sort: 'name' })
  const sort = url.get('sort', 'name')
  const company = url.get('company')
  const owner = url.get('owner')
  const canArchive = useCan('record.archive')
  const archived = canArchive && url.get('archived') === 'only'
  const params: ContactListParams = {
    page: url.page,
    sort,
    q: url.get('q'),
    ...(company ? { customer_id: company } : {}),
    ...(owner ? { owner_id: owner } : {}),
    ...(archived ? { archived: 'only' as const } : {}),
  }
  const contacts = useContacts(params)
  const { set } = url
  const onSearch = useCallback(
    (q: string) => {
      set({ q })
    },
    [set],
  )
  const filtered = Boolean(url.get('q') || company || owner || archived)

  return (
    <PageContainer>
      <PageHeader
        title="Contacts"
        description="People at your companies, and individual buyers. Search by name, email or phone."
        actions={
          canCreate ? (
            <Button
              onClick={() => {
                setCreating(true)
              }}
            >
              <Plus aria-hidden="true" />
              New contact
            </Button>
          ) : undefined
        }
      />
      <Toolbar
        onClear={
          filtered
            ? () => {
                url.set({ q: '', company: '', owner: '', archived: '' })
              }
            : undefined
        }
      >
        <SearchBox label="Search contacts" value={url.get('q')} onChange={onSearch} />
        <FilterSelect
          label="Company"
          value={company}
          options={(companies.data?.data ?? []).map((c) => ({ value: c.id, label: c.name }))}
          onChange={(value) => {
            url.set({ company: value })
          }}
          allLabel="All companies"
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
      {contacts.isError ? (
        <QueryError error={contacts.error} onRetry={() => void contacts.refetch()} />
      ) : (
        <>
          <DataTable
            label="Contacts"
            columns={COLUMNS}
            rows={contacts.data?.data}
            loading={contacts.isPending}
            refreshing={contacts.isPlaceholderData}
            rowHref={(c) => `/contacts/${c.id}`}
            sort={sort}
            onSort={(value) => {
              url.set({ sort: value })
            }}
            empty={
              <EmptyState
                icon={Contact}
                title={filtered ? 'No contacts match these filters' : 'No contacts yet'}
                description={
                  filtered
                    ? 'Try a different search or clear the filters.'
                    : 'Create a contact or convert a qualified lead.'
                }
              />
            }
          />
          <Pagination
            meta={contacts.data?.meta}
            noun="contacts"
            onPage={(page) => {
              url.set({ page: String(page) })
            }}
          />
        </>
      )}
      <ContactFormDialog open={creating} onOpenChange={setCreating} />
    </PageContainer>
  )
}
