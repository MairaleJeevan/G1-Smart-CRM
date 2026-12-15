import { ArrowRightLeft, Pencil, RefreshCw, Sparkles, UserPlus } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { PageContainer } from '@/components/layout/PageContainer'
import { Button } from '@/components/ui/button'
import { Card, CardBody, CardHeader } from '@/components/ui/card'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { ApiError } from '@/lib/api/errors'

import { QueryError } from '@/features/demo/components'

import { crmApi } from '../../api/client'
import { useCanUseAi } from '@/features/auth/auth-context'

import { useCrmMutation, useActingUser, useLead } from '../../api/hooks'
import type { LeadView } from '../../api/schemas'
import {
  COMPANY_SIZE_LABELS,
  DECISION_MAKER_LABELS,
  LEAD_SOURCE_LABELS,
  TIMELINE_LABELS,
  formatDateTime,
  formatMoney,
  fullName,
} from '../../format'
import {
  ArchivedBadge,
  LeadScore,
  LeadStatusBadge,
  OwnerCell,
  RecordLinkView,
} from '../../ui/badges'
import { DetailGrid, DetailHeader, DetailItem, DetailSkeleton } from '../../ui/detail'
import { ArchiveAction, AssignAction } from '../shared/RecordActions'
import { RelatedDeals } from '../shared/RelatedDeals'
import { ActivityTimeline, HistoryPanel, TasksPanel } from '../shared/RecordPanels'
import { ConvertDialog, LeadFormDialog, StatusDialog } from './LeadDialogs'

export function LeadDetailPage() {
  const { leadId = '' } = useParams()
  const lead = useLead(leadId)

  if (lead.isPending) return <DetailSkeleton label="Loading lead…" />
  if (lead.isError) {
    const notFound = lead.error instanceof ApiError && lead.error.status === 404
    return (
      <PageContainer>
        <QueryError
          error={lead.error}
          onRetry={() => void lead.refetch()}
          {...(notFound
            ? { title: 'Lead not found', hint: 'It does not exist, or it is not visible to you.' }
            : {})}
        />
      </PageContainer>
    )
  }
  return <LeadDetail lead={lead.data} />
}

function LeadDetail({ lead }: { readonly lead: LeadView }) {
  const navigate = useNavigate()
  const acting = useActingUser()
  // An AI control needs the AI switch and an AI permission (ORG-09, LLD 7.9.2).
  const canScore = useCanUseAi('ai.score')
  const canFollowUp = useCanUseAi('ai.followup')
  const canUseAi = canScore || canFollowUp
  const [dialog, setDialog] = useState<'edit' | 'status' | 'convert' | null>(null)
  const can = (action: string) => lead.allowed_actions.includes(action)
  const name = fullName(lead)
  const related = { type: 'lead' as const, id: lead.id, label: name }
  const scored = lead.ai.score !== null && lead.ai.score !== undefined
  const writable = !lead.archived && lead.status !== 'converted'

  const claim = useCrmMutation({
    mutationFn: () =>
      crmApi.leads.assign(lead.id, {
        owner_id: acting?.id ?? null,
        expected_updated_at: lead.updated_at,
      }),
    success: 'Lead claimed',
  })

  const closeDialog = (open: boolean) => {
    if (!open) setDialog(null)
  }

  return (
    <PageContainer>
      <DetailHeader
        backTo="/leads"
        backLabel="All leads"
        title={name}
        badges={
          <>
            <LeadStatusBadge status={lead.status} />
            {lead.archived ? <ArchivedBadge /> : null}
          </>
        }
        subtitle={
          [lead.job_title, lead.company_name].filter(Boolean).join(' at ') || 'Individual lead'
        }
        actions={
          <>
            {can('convert') ? (
              <Button
                onClick={() => {
                  setDialog('convert')
                }}
              >
                <ArrowRightLeft aria-hidden="true" />
                Convert
              </Button>
            ) : null}
            {can('change_status') ? (
              <Button
                variant="outline"
                onClick={() => {
                  setDialog('status')
                }}
              >
                <RefreshCw aria-hidden="true" />
                Change status
              </Button>
            ) : null}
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
                noun="lead"
                currentOwnerId={lead.owner?.id ?? null}
                allowUnassign={acting?.role === 'org_admin'}
                assign={(ownerId) =>
                  crmApi.leads.assign(lead.id, {
                    owner_id: ownerId,
                    expected_updated_at: lead.updated_at,
                  })
                }
              />
            ) : null}
            {can('claim') ? (
              <Button
                variant="outline"
                disabled={claim.isPending}
                onClick={() => {
                  claim.mutate(undefined)
                }}
              >
                <UserPlus aria-hidden="true" />
                Claim
              </Button>
            ) : null}
            <ArchiveAction
              noun="lead"
              label={name}
              allowedActions={lead.allowed_actions}
              archive={() => crmApi.leads.archive(lead.id)}
              restore={() => crmApi.leads.restore(lead.id)}
              onArchived={() => void navigate('/leads')}
            />
          </>
        }
      />

      {lead.status === 'qualified' && !can('convert') && writable ? (
        <p className="mb-4 text-sm text-muted-foreground">
          Only the owner, a manager or an Org Admin can convert this lead.
        </p>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="min-w-0 lg:col-span-2">
          <Tabs defaultValue="overview">
            <TabsList aria-label="Lead sections">
              <TabsTrigger value="overview">Overview</TabsTrigger>
              <TabsTrigger value="activities">Activities</TabsTrigger>
              <TabsTrigger value="notes">Notes</TabsTrigger>
              <TabsTrigger value="deals">Deals</TabsTrigger>
              <TabsTrigger value="tasks">Tasks</TabsTrigger>
              <TabsTrigger value="history">History</TabsTrigger>
            </TabsList>
            <TabsContent value="overview">
              <Card>
                <CardHeader title="Lead details" />
                <CardBody>
                  <DetailGrid>
                    <DetailItem label="Email">{lead.email}</DetailItem>
                    <DetailItem label="Phone">{lead.phone}</DetailItem>
                    <DetailItem label="Company">
                      {lead.customer ? <RecordLinkView link={lead.customer} /> : lead.company_name}
                    </DetailItem>
                    <DetailItem label="Job title">{lead.job_title}</DetailItem>
                    <DetailItem label="Source">{LEAD_SOURCE_LABELS[lead.source]}</DetailItem>
                    <DetailItem label="Industry">{lead.industry}</DetailItem>
                    <DetailItem label="Company size">
                      {lead.company_size ? COMPANY_SIZE_LABELS[lead.company_size] : null}
                    </DetailItem>
                    <DetailItem label="Estimated budget">
                      {lead.estimated_budget ? formatMoney(lead.estimated_budget) : null}
                    </DetailItem>
                    <DetailItem label="Timeline">{TIMELINE_LABELS[lead.timeline]}</DetailItem>
                    <DetailItem label="Decision maker">
                      {DECISION_MAKER_LABELS[lead.decision_maker]}
                    </DetailItem>
                    {lead.lost_reason ? (
                      <DetailItem label="Lost reason" wide>
                        {lead.lost_reason}
                      </DetailItem>
                    ) : null}
                    <DetailItem label="Requirements" wide>
                      {lead.requirements}
                    </DetailItem>
                    <DetailItem label="Notes" wide>
                      {lead.notes}
                    </DetailItem>
                  </DetailGrid>
                </CardBody>
              </Card>
            </TabsContent>
            <TabsContent value="activities">
              <ActivityTimeline related={related} canLog={!lead.archived} />
            </TabsContent>
            <TabsContent value="notes">
              <ActivityTimeline related={related} canLog={!lead.archived} only="note" />
            </TabsContent>
            <TabsContent value="deals">
              <RelatedDeals
                filter={{ lead_id: lead.id }}
                label={`Deals from ${name}`}
                empty="No deals linked to this lead"
                hint="A deal appears here when the lead is converted with one, or when a deal names this lead."
              />
            </TabsContent>
            <TabsContent value="tasks">
              <TasksPanel related={related} canCreate={!lead.archived} />
            </TabsContent>
            <TabsContent value="history">
              <HistoryPanel type="lead" recordId={lead.id} />
            </TabsContent>
          </Tabs>
        </div>

        <aside className="space-y-6">
          <Card>
            <CardHeader title="Ownership" />
            <CardBody>
              <DetailGrid className="sm:grid-cols-1">
                <DetailItem label="Owner">
                  <OwnerCell owner={lead.owner} />
                </DetailItem>
                <DetailItem label="Created">
                  {formatDateTime(lead.created_at)} by {lead.created_by.full_name}
                </DetailItem>
                <DetailItem label="Last updated">{formatDateTime(lead.updated_at)}</DetailItem>
              </DetailGrid>
            </CardBody>
          </Card>
          {lead.status === 'converted' ? (
            <Card>
              <CardHeader title="Conversion" description="Converted leads are read-only." />
              <CardBody>
                <DetailGrid className="sm:grid-cols-1">
                  <DetailItem label="Company">
                    {lead.conversion.customer ? (
                      <RecordLinkView link={lead.conversion.customer} />
                    ) : (
                      'None (individual)'
                    )}
                  </DetailItem>
                  <DetailItem label="Contact">
                    <RecordLinkView link={lead.conversion.contact} />
                  </DetailItem>
                  <DetailItem label="Deal">
                    {lead.conversion.opportunity ? (
                      <RecordLinkView link={lead.conversion.opportunity} />
                    ) : (
                      'No deal created'
                    )}
                  </DetailItem>
                  <DetailItem label="Converted">
                    {formatDateTime(lead.conversion.converted_at)}
                    {lead.conversion.converted_by
                      ? ` by ${lead.conversion.converted_by.full_name}`
                      : ''}
                  </DetailItem>
                </DetailGrid>
              </CardBody>
            </Card>
          ) : null}
          {canUseAi ? (
            <Card>
              <CardHeader title="AI insights" />
              <CardBody>
                <p className="flex items-start gap-2 text-sm text-muted-foreground">
                  <Sparkles aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
                  <span>
                    {scored ? (
                      <>
                        <LeadScore score={lead.ai.score} category={lead.ai.category} /> scored{' '}
                        {formatDateTime(lead.ai.scored_at)}
                        {lead.ai.stale ? ', before the latest changes' : ''}. Use the{' '}
                      </>
                    ) : (
                      <>This lead has no saved score. Use the </>
                    )}
                    <Link
                      to={`/copilot?lead=${encodeURIComponent(lead.id)}`}
                      className="font-medium text-primary underline-offset-4 hover:underline"
                    >
                      AI Copilot
                    </Link>{' '}
                    to {scored ? 'review the lead' : 'score this lead'} or draft a follow-up. AI is
                    off unless the server enables it.
                  </span>
                </p>
              </CardBody>
            </Card>
          ) : null}
        </aside>
      </div>

      <LeadFormDialog open={dialog === 'edit'} onOpenChange={closeDialog} lead={lead} />
      <StatusDialog open={dialog === 'status'} onOpenChange={closeDialog} lead={lead} />
      <ConvertDialog open={dialog === 'convert'} onOpenChange={closeDialog} lead={lead} />
    </PageContainer>
  )
}
