import { CircleCheck, CircleX, Pencil } from 'lucide-react'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'

import { PageContainer } from '@/components/layout/PageContainer'
import { Button } from '@/components/ui/button'
import { Card, CardBody, CardHeader } from '@/components/ui/card'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { ApiError } from '@/lib/api/errors'
import { cn } from '@/lib/utils'

import { QueryError } from '@/features/demo/components'

import { crmApi } from '../../api/client'
import { useOpportunity, useStages } from '../../api/hooks'
import type { OpportunityView, Stage } from '../../api/schemas'
import { formatDate, formatDateTime, formatMoney } from '../../format'
import { ArchivedBadge, OwnerCell, RecordLinkView, StageBadge } from '../../ui/badges'
import { DetailGrid, DetailHeader, DetailItem, DetailSkeleton } from '../../ui/detail'
import { OptionsLoadError } from '../../ui/load-state'
import { ArchiveAction, AssignAction } from '../shared/RecordActions'
import { ActivityTimeline, HistoryPanel, TasksPanel } from '../shared/RecordPanels'
import { DealFormDialog, LostReasonDialog } from './DealDialogs'
import { useMoveStage } from './use-move-stage'

export function DealDetailPage() {
  const { dealId = '' } = useParams()
  const deal = useOpportunity(dealId)
  if (deal.isPending) return <DetailSkeleton label="Loading deal…" />
  if (deal.isError) {
    const notFound = deal.error instanceof ApiError && deal.error.status === 404
    return (
      <PageContainer>
        <QueryError
          error={deal.error}
          onRetry={() => void deal.refetch()}
          {...(notFound
            ? { title: 'Deal not found', hint: 'It does not exist, or it is not visible to you.' }
            : {})}
        />
      </PageContainer>
    )
  }
  return <DealDetail deal={deal.data} />
}

function DealDetail({ deal }: { readonly deal: OpportunityView }) {
  const navigate = useNavigate()
  const stages = useStages()
  const move = useMoveStage()
  const [editing, setEditing] = useState(false)
  const [lostStage, setLostStage] = useState<Stage | null>(null)
  const can = (action: string) => deal.allowed_actions.includes(action)
  const related = { type: 'opportunity' as const, id: deal.id, label: deal.name }
  const ordered = stages.data ?? []
  const won = ordered.find((s) => s.type === 'won')
  const lost = ordered.find((s) => s.type === 'lost')

  function moveTo(stage: Stage) {
    if (stage.id === deal.stage.id) return
    if (stage.type === 'lost') setLostStage(stage)
    else move.mutate({ deal, stage })
  }

  return (
    <PageContainer>
      <DetailHeader
        backTo="/deals"
        backLabel="All deals"
        title={deal.name}
        badges={
          <>
            <StageBadge stage={deal.stage} />
            {deal.archived ? <ArchivedBadge /> : null}
          </>
        }
        subtitle={
          <span className="inline-flex flex-wrap items-center gap-1">
            <span className="font-semibold text-foreground tabular-nums">
              {formatMoney(deal.value)}
            </span>
            <span>·</span>
            <RecordLinkView link={deal.customer ?? deal.primary_contact} />
          </span>
        }
        actions={
          <>
            {can('move_stage') && deal.stage.type === 'open' && won ? (
              <Button
                disabled={move.isPending}
                onClick={() => {
                  moveTo(won)
                }}
                className="bg-emerald-700 hover:bg-emerald-800"
              >
                <CircleCheck aria-hidden="true" />
                Mark won
              </Button>
            ) : null}
            {can('move_stage') && deal.stage.type === 'open' && lost ? (
              <Button
                variant="outline"
                onClick={() => {
                  moveTo(lost)
                }}
                className="text-destructive hover:text-destructive"
              >
                <CircleX aria-hidden="true" />
                Mark lost
              </Button>
            ) : null}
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
                noun="deal"
                currentOwnerId={deal.owner.id}
                assign={(ownerId) =>
                  crmApi.opportunities.assign(deal.id, {
                    owner_id: ownerId ?? deal.owner.id,
                    expected_updated_at: deal.updated_at,
                  })
                }
              />
            ) : null}
            <ArchiveAction
              noun="deal"
              label={deal.name}
              allowedActions={deal.allowed_actions}
              archive={() => crmApi.opportunities.archive(deal.id)}
              restore={() => crmApi.opportunities.restore(deal.id)}
              onArchived={() => void navigate('/deals')}
            />
          </>
        }
      />

      {ordered.length ? (
        <nav aria-label="Pipeline stage" className="mb-6 overflow-x-auto">
          <ol className="flex min-w-max gap-1.5">
            {ordered.map((stage) => {
              const current = stage.id === deal.stage.id
              const passed =
                deal.stage.type === 'open' &&
                stage.type === 'open' &&
                stage.position < deal.stage.position
              return (
                <li key={stage.id}>
                  <button
                    type="button"
                    disabled={!can('move_stage') || current || move.isPending}
                    aria-current={current ? 'step' : undefined}
                    onClick={() => {
                      moveTo(stage)
                    }}
                    className={cn(
                      'rounded-md px-3 py-1.5 text-xs font-medium ring-1 transition-colors ring-inset focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none disabled:cursor-default',
                      current
                        ? stage.type === 'won'
                          ? 'bg-emerald-700 text-white ring-emerald-700'
                          : stage.type === 'lost'
                            ? 'bg-destructive text-white ring-destructive'
                            : 'bg-primary text-primary-foreground ring-primary'
                        : passed
                          ? 'bg-accent text-accent-foreground ring-blue-200 hover:bg-accent/70'
                          : 'bg-card text-muted-foreground ring-border hover:bg-muted enabled:hover:text-foreground',
                    )}
                  >
                    {current ? <span className="sr-only">Current stage: </span> : null}
                    {stage.name}
                  </button>
                </li>
              )
            })}
          </ol>
          {can('move_stage') ? (
            <p className="mt-2 text-xs text-muted-foreground">
              Choose a stage to move the deal. Lost needs a reason.
            </p>
          ) : null}
        </nav>
      ) : stages.isError ? (
        // Without the stages the track and the Mark won / Mark lost actions cannot be shown.
        <div className="mb-6 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5">
          <OptionsLoadError id="deal-stages-error" what="the pipeline stages" query={stages} />
          <p className="mt-1 text-xs text-red-800">
            Stage changes are unavailable until the stages load.
          </p>
        </div>
      ) : null}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="min-w-0 lg:col-span-2">
          <Tabs defaultValue="overview">
            <TabsList aria-label="Deal sections">
              <TabsTrigger value="overview">Overview</TabsTrigger>
              <TabsTrigger value="activities">Activities</TabsTrigger>
              <TabsTrigger value="tasks">Tasks</TabsTrigger>
              <TabsTrigger value="history">History</TabsTrigger>
            </TabsList>
            <TabsContent value="overview">
              <Card>
                <CardHeader title="Deal details" />
                <CardBody>
                  <DetailGrid>
                    <DetailItem label="Value">{formatMoney(deal.value)}</DetailItem>
                    <DetailItem label="Stage">{deal.stage.name}</DetailItem>
                    <DetailItem label="Expected close date">
                      <span
                        className={cn(deal.is_close_date_overdue && 'font-medium text-red-700')}
                      >
                        {formatDate(deal.expected_close_date)}
                        {deal.is_close_date_overdue ? ' (overdue)' : ''}
                      </span>
                    </DetailItem>
                    <DetailItem label="Closed">
                      {deal.closed_at ? formatDateTime(deal.closed_at) : null}
                    </DetailItem>
                    <DetailItem label="Company">
                      {deal.customer ? <RecordLinkView link={deal.customer} /> : 'Individual buyer'}
                    </DetailItem>
                    <DetailItem label="Primary contact">
                      {deal.primary_contact ? <RecordLinkView link={deal.primary_contact} /> : null}
                    </DetailItem>
                    <DetailItem label="Associated lead">
                      {deal.associated_lead ? <RecordLinkView link={deal.associated_lead} /> : null}
                    </DetailItem>
                    {deal.lost_reason ? (
                      <DetailItem label="Lost reason" wide>
                        {deal.lost_reason}
                      </DetailItem>
                    ) : null}
                  </DetailGrid>
                </CardBody>
              </Card>
            </TabsContent>
            <TabsContent value="activities">
              <ActivityTimeline related={related} canLog={!deal.archived} />
            </TabsContent>
            <TabsContent value="tasks">
              <TasksPanel related={related} canCreate={!deal.archived} />
            </TabsContent>
            <TabsContent value="history">
              <HistoryPanel type="opportunity" recordId={deal.id} />
            </TabsContent>
          </Tabs>
        </div>
        <aside>
          <Card>
            <CardHeader title="Ownership" />
            <CardBody>
              <DetailGrid className="sm:grid-cols-1">
                <DetailItem label="Owner">
                  <OwnerCell owner={deal.owner} />
                </DetailItem>
                {deal.owner_at_close ? (
                  <DetailItem label="Credited at close">{deal.owner_at_close.full_name}</DetailItem>
                ) : null}
                <DetailItem label="Created">{formatDateTime(deal.created_at)}</DetailItem>
                <DetailItem label="Last updated">{formatDateTime(deal.updated_at)}</DetailItem>
              </DetailGrid>
            </CardBody>
          </Card>
        </aside>
      </div>

      <DealFormDialog open={editing} onOpenChange={setEditing} deal={deal} />
      <LostReasonDialog
        deal={lostStage ? deal : null}
        stage={lostStage}
        onClose={() => {
          setLostStage(null)
        }}
      />
    </PageContainer>
  )
}
