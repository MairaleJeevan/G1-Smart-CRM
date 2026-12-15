import { Pencil } from 'lucide-react'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'

import { PageContainer } from '@/components/layout/PageContainer'
import { Button } from '@/components/ui/button'
import { Card, CardBody, CardHeader } from '@/components/ui/card'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { ApiError } from '@/lib/api/errors'

import { QueryError } from '@/features/demo/components'

import { crmApi } from '../../api/client'
import { useContact, useLeads, useOpportunities } from '../../api/hooks'
import type { ContactView } from '../../api/schemas'
import { formatDate, formatDateTime, formatMoney, fullName } from '../../format'
import { ArchivedBadge, OwnerCell, RecordLinkView, StageBadge } from '../../ui/badges'
import { DetailGrid, DetailHeader, DetailItem, DetailSkeleton } from '../../ui/detail'
import { DataTable, EmptyState } from '../../ui/list'
import { ArchiveAction, AssignAction } from '../shared/RecordActions'
import { ActivityTimeline, HistoryPanel, TasksPanel } from '../shared/RecordPanels'
import { ContactFormDialog } from './ContactFormDialog'

export function ContactDetailPage() {
  const { contactId = '' } = useParams()
  const contact = useContact(contactId)
  if (contact.isPending) return <DetailSkeleton label="Loading contact…" />
  if (contact.isError) {
    const notFound = contact.error instanceof ApiError && contact.error.status === 404
    return (
      <PageContainer>
        <QueryError
          error={contact.error}
          onRetry={() => void contact.refetch()}
          {...(notFound
            ? {
                title: 'Contact not found',
                hint: 'It does not exist, or it is not visible to you.',
              }
            : {})}
        />
      </PageContainer>
    )
  }
  return <ContactDetail contact={contact.data} />
}

function ContactDetail({ contact }: { readonly contact: ContactView }) {
  const navigate = useNavigate()
  const [editing, setEditing] = useState(false)
  const deals = useOpportunities({ contact_id: contact.id, page_size: 100, sort: '-created_at' })
  const leads = useLeads({ converted_contact_id: contact.id, page_size: 100 })
  const can = (action: string) => contact.allowed_actions.includes(action)
  const name = fullName(contact)
  const related = { type: 'contact' as const, id: contact.id, label: name }

  return (
    <PageContainer>
      <DetailHeader
        backTo="/contacts"
        backLabel="All contacts"
        title={name}
        badges={contact.archived ? <ArchivedBadge /> : null}
        subtitle={
          <span className="inline-flex flex-wrap items-center gap-1">
            {contact.designation ? <span>{contact.designation}</span> : null}
            {contact.designation && contact.customer ? <span>at</span> : null}
            {contact.customer ? (
              <RecordLinkView link={contact.customer} />
            ) : contact.designation ? null : (
              'Individual buyer'
            )}
          </span>
        }
        actions={
          <>
            {can('edit') ? (
              <Button
                variant="outline"
                onClick={() => {
                  setEditing(true)
                }}
              >
                <Pencil aria-hidden="true" />
                Edit
              </Button>
            ) : null}
            {can('assign') ? (
              <AssignAction
                noun="contact"
                currentOwnerId={contact.owner.id}
                assign={(ownerId) =>
                  crmApi.contacts.assign(contact.id, {
                    owner_id: ownerId ?? contact.owner.id,
                    expected_updated_at: contact.updated_at,
                  })
                }
              />
            ) : null}
            <ArchiveAction
              noun="contact"
              label={name}
              allowedActions={contact.allowed_actions}
              archive={() => crmApi.contacts.archive(contact.id)}
              restore={() => crmApi.contacts.restore(contact.id)}
              onArchived={() => void navigate('/contacts')}
            />
          </>
        }
      />

      <Tabs defaultValue="overview">
        <TabsList aria-label="Contact sections">
          <TabsTrigger value="overview">Overview</TabsTrigger>
          <TabsTrigger value="activities">Communication</TabsTrigger>
          <TabsTrigger value="notes">Notes</TabsTrigger>
          <TabsTrigger value="deals">Deals ({deals.data?.meta?.total_items ?? '…'})</TabsTrigger>
          <TabsTrigger value="tasks">Tasks</TabsTrigger>
          <TabsTrigger value="history">History</TabsTrigger>
        </TabsList>
        <TabsContent value="overview">
          <div className="grid gap-6 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader title="Contact details" />
              <CardBody>
                <DetailGrid>
                  <DetailItem label="Email">{contact.email}</DetailItem>
                  <DetailItem label="Phone">{contact.phone}</DetailItem>
                  <DetailItem label="Designation">{contact.designation}</DetailItem>
                  <DetailItem label="Company">
                    {contact.customer ? (
                      <RecordLinkView link={contact.customer} />
                    ) : (
                      'Individual buyer'
                    )}
                  </DetailItem>
                  <DetailItem label="Converted from lead">
                    {leads.data?.data[0] ? (
                      <RecordLinkView
                        link={{
                          type: 'lead',
                          id: leads.data.data[0].id,
                          label: fullName(leads.data.data[0]),
                          visible: true,
                          archived: leads.data.data[0].archived,
                        }}
                      />
                    ) : null}
                  </DetailItem>
                  <DetailItem label="Notes" wide>
                    {contact.notes}
                  </DetailItem>
                </DetailGrid>
              </CardBody>
            </Card>
            <Card>
              <CardHeader title="Ownership" />
              <CardBody>
                <DetailGrid className="sm:grid-cols-1">
                  <DetailItem label="Owner">
                    <OwnerCell owner={contact.owner} />
                  </DetailItem>
                  <DetailItem label="Created">{formatDateTime(contact.created_at)}</DetailItem>
                  <DetailItem label="Last updated">{formatDateTime(contact.updated_at)}</DetailItem>
                </DetailGrid>
              </CardBody>
            </Card>
          </div>
        </TabsContent>
        <TabsContent value="activities">
          <ActivityTimeline related={related} canLog={!contact.archived} />
        </TabsContent>
        <TabsContent value="deals">
          {deals.isError ? (
            <QueryError error={deals.error} onRetry={() => void deals.refetch()} />
          ) : (
            <DataTable
              label={`Deals with ${name}`}
              rows={deals.data?.data}
              loading={deals.isPending}
              rowHref={(d) => `/deals/${d.id}`}
              empty={<EmptyState title="No deals with this contact" />}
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
        <TabsContent value="notes">
          <ActivityTimeline related={related} canLog={!contact.archived} only="note" />
        </TabsContent>
        <TabsContent value="tasks">
          <TasksPanel related={related} canCreate={!contact.archived} />
        </TabsContent>
        <TabsContent value="history">
          <HistoryPanel type="contact" recordId={contact.id} />
        </TabsContent>
      </Tabs>
      <ContactFormDialog open={editing} onOpenChange={setEditing} contact={contact} />
    </PageContainer>
  )
}
