import { Pencil, Plus } from 'lucide-react'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'

import { PageContainer } from '@/components/layout/PageContainer'
import { Button } from '@/components/ui/button'
import { Card, CardBody, CardHeader } from '@/components/ui/card'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { ApiError } from '@/lib/api/errors'

import { useCan } from '@/features/auth/auth-context'
import { QueryError } from '@/features/demo/components'

import { crmApi } from '../../api/client'
import { useContacts, useCustomer, useLeads, useOpportunities } from '../../api/hooks'
import type { CustomerView } from '../../api/schemas'
import {
  COMPANY_SIZE_LABELS,
  formatDate,
  formatDateTime,
  formatMoney,
  fullName,
} from '../../format'
import { ArchivedBadge, LeadStatusBadge, OwnerCell, StageBadge } from '../../ui/badges'
import { DetailGrid, DetailHeader, DetailItem, DetailSkeleton } from '../../ui/detail'
import { DataTable, EmptyState } from '../../ui/list'
import { ContactFormDialog } from '../contacts/ContactFormDialog'
import { DealFormDialog } from '../deals/DealDialogs'
import { ArchiveAction, AssignAction } from '../shared/RecordActions'
import { ActivityTimeline, HistoryPanel, TasksPanel } from '../shared/RecordPanels'
import { CompanyFormDialog } from './CompanyFormDialog'

export function CompanyDetailPage() {
  const { companyId = '' } = useParams()
  const company = useCustomer(companyId)
  if (company.isPending) return <DetailSkeleton label="Loading company…" />
  if (company.isError) {
    const notFound = company.error instanceof ApiError && company.error.status === 404
    return (
      <PageContainer>
        <QueryError
          error={company.error}
          onRetry={() => void company.refetch()}
          {...(notFound
            ? {
                title: 'Company not found',
                hint: 'It does not exist, or it is not visible to you.',
              }
            : {})}
        />
      </PageContainer>
    )
  }
  return <CompanyDetail company={company.data} />
}

function CompanyDetail({ company }: { readonly company: CustomerView }) {
  const navigate = useNavigate()
  const [dialog, setDialog] = useState<'edit' | 'contact' | 'deal' | null>(null)
  const contacts = useContacts({ customer_id: company.id, page_size: 100, sort: 'name' })
  const deals = useOpportunities({ customer_id: company.id, page_size: 100, sort: '-created_at' })
  const leads = useLeads({ customer_id: company.id, page_size: 100, sort: '-created_at' })
  const can = (action: string) => company.allowed_actions.includes(action)
  const canCreate = useCan('record.create')
  const related = { type: 'customer' as const, id: company.id, label: company.name }
  const openDeals = (deals.data?.data ?? []).filter((d) => d.stage.type === 'open')
  const pipeline = openDeals.reduce((sum, d) => sum + Number(d.value), 0)
  const close = (open: boolean) => {
    if (!open) setDialog(null)
  }

  return (
    <PageContainer>
      <DetailHeader
        backTo="/companies"
        backLabel="All companies"
        title={company.name}
        badges={company.archived ? <ArchivedBadge /> : null}
        subtitle={
          [
            company.industry,
            company.company_size ? COMPANY_SIZE_LABELS[company.company_size] : null,
          ]
            .filter(Boolean)
            .join(' · ') || null
        }
        actions={
          <>
            {can('edit') ? (
              <Button
                variant="outline"
                onClick={() => {
                  setDialog('edit')
                }}
              >
                <Pencil aria-hidden="true" />
                Edit
              </Button>
            ) : null}
            {can('assign') ? (
              <AssignAction
                noun="company"
                currentOwnerId={company.owner.id}
                cascadeOption
                assign={(ownerId, cascade) =>
                  crmApi.customers.assign(company.id, {
                    owner_id: ownerId ?? company.owner.id,
                    reassign_linked: cascade,
                    expected_updated_at: company.updated_at,
                  })
                }
              />
            ) : null}
            <ArchiveAction
              noun="company"
              label={company.name}
              allowedActions={company.allowed_actions}
              archive={() => crmApi.customers.archive(company.id)}
              restore={() => crmApi.customers.restore(company.id)}
              onArchived={() => void navigate('/companies')}
            />
          </>
        }
      />

      <div className="mb-6 grid gap-4 sm:grid-cols-3">
        <Stat label="Contacts" value={String(company.contact_count)} />
        <Stat label="Open deals" value={String(openDeals.length)} />
        <Stat label="Open pipeline" value={formatMoney(pipeline)} />
      </div>

      <Tabs defaultValue="overview">
        <TabsList aria-label="Company sections">
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="contacts">
            Contacts ({contacts.data?.meta?.total_items ?? '…'})
          </TabsTrigger>
          <TabsTrigger value="deals">Deals ({deals.data?.meta?.total_items ?? '…'})</TabsTrigger>
          <TabsTrigger value="leads">Leads ({leads.data?.meta?.total_items ?? '…'})</TabsTrigger>
          <TabsTrigger value="activities">Activities</TabsTrigger>
          <TabsTrigger value="notes">Notes</TabsTrigger>
          <TabsTrigger value="tasks">Tasks</TabsTrigger>
          <TabsTrigger value="history">History</TabsTrigger>
        </TabsList>
        <TabsContent value="overview">
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader title="Company details" />
              <CardBody>
                <DetailGrid>
                  <DetailItem label="Website">{company.website}</DetailItem>
                  <DetailItem label="Business email">{company.business_email}</DetailItem>
                  <DetailItem label="Phone">{company.phone}</DetailItem>
                  <DetailItem label="Industry">{company.industry}</DetailItem>
                  <DetailItem label="Address" wide>
                    {company.address}
                  </DetailItem>
                  <DetailItem label="Notes" wide>
                    {company.notes}
                  </DetailItem>
                </DetailGrid>
              </CardBody>
            </Card>
            <Card>
              <CardHeader title="Ownership" />
              <CardBody>
                <DetailGrid className="sm:grid-cols-1">
                  <DetailItem label="Owner">
                    <OwnerCell owner={company.owner} />
                  </DetailItem>
                  <DetailItem label="Created">{formatDateTime(company.created_at)}</DetailItem>
                  <DetailItem label="Last updated">{formatDateTime(company.updated_at)}</DetailItem>
                </DetailGrid>
              </CardBody>
            </Card>
          </div>
        </TabsContent>
        <TabsContent value="contacts">
          {!company.archived && canCreate ? (
            <div className="mb-4 flex justify-end">
              <Button
                size="sm"
                onClick={() => {
                  setDialog('contact')
                }}
              >
                <Plus aria-hidden="true" />
                Add contact
              </Button>
            </div>
          ) : null}
          {contacts.isError ? (
            <QueryError error={contacts.error} onRetry={() => void contacts.refetch()} />
          ) : (
            <DataTable
              label={`Contacts of ${company.name}`}
              rows={contacts.data?.data}
              loading={contacts.isPending}
              rowHref={(c) => `/contacts/${c.id}`}
              empty={
                <EmptyState
                  title="No contacts yet"
                  description="Add the people you work with at this company."
                />
              }
              columns={[
                {
                  key: 'name',
                  header: 'Name',
                  cell: (c) => <span className="font-medium">{fullName(c)}</span>,
                },
                { key: 'designation', header: 'Designation', cell: (c) => c.designation ?? '—' },
                {
                  key: 'email',
                  header: 'Email',
                  cell: (c) => c.email ?? '—',
                  className: 'hidden md:table-cell',
                },
                { key: 'owner', header: 'Owner', cell: (c) => <OwnerCell owner={c.owner} /> },
              ]}
            />
          )}
        </TabsContent>
        <TabsContent value="deals">
          {!company.archived && canCreate ? (
            <div className="mb-4 flex justify-end">
              <Button
                size="sm"
                onClick={() => {
                  setDialog('deal')
                }}
              >
                <Plus aria-hidden="true" />
                New deal
              </Button>
            </div>
          ) : null}
          {deals.isError ? (
            <QueryError error={deals.error} onRetry={() => void deals.refetch()} />
          ) : (
            <DataTable
              label={`Deals of ${company.name}`}
              rows={deals.data?.data}
              loading={deals.isPending}
              rowHref={(d) => `/deals/${d.id}`}
              empty={<EmptyState title="No deals yet" />}
              columns={[
                {
                  key: 'name',
                  header: 'Deal',
                  cell: (d) => <span className="font-medium">{d.name}</span>,
                },
                { key: 'stage', header: 'Stage', cell: (d) => <StageBadge stage={d.stage} /> },
                {
                  key: 'value',
                  header: 'Value',
                  cell: (d) => formatMoney(d.value),
                  className: 'text-right tabular-nums',
                },
                {
                  key: 'close',
                  header: 'Expected close',
                  cell: (d) => formatDate(d.expected_close_date),
                  className: 'hidden md:table-cell',
                },
              ]}
            />
          )}
        </TabsContent>
        <TabsContent value="leads">
          {leads.isError ? (
            <QueryError error={leads.error} onRetry={() => void leads.refetch()} />
          ) : (
            <DataTable
              label={`Leads of ${company.name}`}
              rows={leads.data?.data}
              loading={leads.isPending}
              rowHref={(l) => `/leads/${l.id}`}
              empty={<EmptyState title="No leads linked to this company" />}
              columns={[
                {
                  key: 'name',
                  header: 'Name',
                  cell: (l) => <span className="font-medium">{fullName(l)}</span>,
                },
                {
                  key: 'status',
                  header: 'Status',
                  cell: (l) => <LeadStatusBadge status={l.status} />,
                },
                { key: 'owner', header: 'Owner', cell: (l) => <OwnerCell owner={l.owner} /> },
                {
                  key: 'created',
                  header: 'Created',
                  cell: (l) => formatDate(l.created_at),
                  className: 'hidden md:table-cell',
                },
              ]}
            />
          )}
        </TabsContent>
        <TabsContent value="activities">
          <p className="mb-3 text-sm text-muted-foreground">
            Includes activities on this company&rsquo;s contacts and deals.
          </p>
          <ActivityTimeline related={related} combined canLog={!company.archived} />
        </TabsContent>
        <TabsContent value="notes">
          <ActivityTimeline related={related} canLog={!company.archived} only="note" />
        </TabsContent>
        <TabsContent value="tasks">
          <TasksPanel related={related} canCreate={!company.archived} />
        </TabsContent>
        <TabsContent value="history">
          <HistoryPanel type="customer" recordId={company.id} />
        </TabsContent>
      </Tabs>

      <CompanyFormDialog open={dialog === 'edit'} onOpenChange={close} company={company} />
      <ContactFormDialog
        open={dialog === 'contact'}
        onOpenChange={close}
        companyId={company.id}
        stay
      />
      <DealFormDialog open={dialog === 'deal'} onOpenChange={close} companyId={company.id} stay />
    </PageContainer>
  )
}

function Stat({ label, value }: { readonly label: string; readonly value: string }) {
  return (
    <div className="rounded-xl border border-border bg-card px-5 py-4 shadow-surface">
      <p className="text-xs font-medium text-muted-foreground">{label}</p>
      <p className="mt-1 text-xl font-semibold tracking-tight text-foreground tabular-nums">
        {value}
      </p>
    </div>
  )
}
