import { CalendarClock, Columns3, Handshake, List, Plus } from 'lucide-react'
import { useCallback, useState, type DragEvent } from 'react'
import { Link } from 'react-router'

import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { Button } from '@/components/ui/button'
import { Select } from '@/components/ui/input'
import { cn } from '@/lib/utils'

import { useCan } from '@/features/auth/auth-context'
import { QueryError } from '@/features/demo/components'

import { MAX_PAGE_SIZE, type OpportunityListParams } from '../../api/client'
import { useOpportunities, useOwnerOptions, usePipeline, useStages } from '../../api/hooks'
import type { OpportunitySummary, Stage } from '../../api/schemas'
import { STAGE_TYPE_LABELS, formatDate, formatMoney } from '../../format'
import { ArchivedBadge, OwnerCell, RecordLinkView, StageBadge } from '../../ui/badges'
import {
  DataTable,
  EmptyState,
  FilterDates,
  FilterSelect,
  Pagination,
  SearchBox,
  TableSkeleton,
  Toolbar,
  type Column,
} from '../../ui/list'
import { useUrlState } from '../../ui/url-state'
import { DealFormDialog, LostReasonDialog } from './DealDialogs'
import { useMoveStage } from './use-move-stage'

const COLUMNS: readonly Column<OpportunitySummary>[] = [
  {
    key: 'name',
    header: 'Deal',
    sortKey: 'name',
    cell: (d) => (
      <div className="min-w-0">
        <span className="inline-flex items-center gap-1.5">
          <Link
            to={`/deals/${d.id}`}
            className="font-medium text-foreground hover:text-primary hover:underline focus-visible:rounded-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
          >
            {d.name}
          </Link>
          {d.archived ? <ArchivedBadge /> : null}
        </span>
      </div>
    ),
  },
  {
    key: 'company',
    header: 'Company',
    cell: (d) =>
      d.customer ? (
        <RecordLinkView link={d.customer} />
      ) : (
        <span className="text-muted-foreground">Individual</span>
      ),
    className: 'hidden lg:table-cell',
  },
  {
    key: 'contact',
    header: 'Primary contact',
    cell: (d) => <RecordLinkView link={d.primary_contact} />,
    className: 'hidden xl:table-cell',
  },
  { key: 'stage', header: 'Stage', sortKey: 'stage', cell: (d) => <StageBadge stage={d.stage} /> },
  {
    key: 'value',
    header: 'Value',
    sortKey: 'value',
    cell: (d) => formatMoney(d.value),
    className: 'text-right tabular-nums whitespace-nowrap',
  },
  {
    key: 'close',
    header: 'Expected close',
    sortKey: 'expected_close_date',
    cell: (d) => (
      <span
        className={cn('whitespace-nowrap', d.is_close_date_overdue && 'font-medium text-red-700')}
      >
        {formatDate(d.expected_close_date)}
        {d.is_close_date_overdue ? <span className="sr-only"> (overdue)</span> : null}
      </span>
    ),
    className: 'hidden md:table-cell',
  },
  {
    key: 'status',
    header: 'Status',
    cell: (d) => STAGE_TYPE_LABELS[d.stage.type],
    className: 'hidden xl:table-cell',
  },
  { key: 'owner', header: 'Owner', sortKey: 'owner', cell: (d) => <OwnerCell owner={d.owner} /> },
]

export function DealsPage() {
  const url = useUrlState()
  const canCreate = useCan('record.create')
  const canArchive = useCan('record.archive')
  const [creating, setCreating] = useState(false)
  const people = useOwnerOptions()
  const stages = useStages()
  const view = url.get('view', 'board') === 'list' ? 'list' : 'board'
  const owner = url.get('owner')
  const { set } = url
  const onSearch = useCallback(
    (q: string) => {
      set({ q })
    },
    [set],
  )

  return (
    <PageContainer className="max-w-[96rem]">
      <PageHeader
        title="Deals"
        description="The sales pipeline. Drag a deal between stages on the board, or use its “Move to” menu."
        actions={
          <>
            <div
              role="group"
              aria-label="View"
              className="inline-flex rounded-md border border-border bg-card p-0.5 shadow-xs"
            >
              <Button
                variant={view === 'board' ? 'secondary' : 'ghost'}
                size="sm"
                aria-pressed={view === 'board'}
                onClick={() => {
                  url.set({ view: '' })
                }}
              >
                <Columns3 aria-hidden="true" />
                Board
              </Button>
              <Button
                variant={view === 'list' ? 'secondary' : 'ghost'}
                size="sm"
                aria-pressed={view === 'list'}
                onClick={() => {
                  url.set({ view: 'list' })
                }}
              >
                <List aria-hidden="true" />
                List
              </Button>
            </div>
            {canCreate ? (
              <Button
                onClick={() => {
                  setCreating(true)
                }}
              >
                <Plus aria-hidden="true" />
                New deal
              </Button>
            ) : null}
          </>
        }
      />
      <Toolbar
        onClear={
          url.get('q') ||
          owner ||
          url.get('stage') ||
          url.get('status') ||
          url.get('close_from') ||
          url.get('close_to') ||
          (canArchive && url.get('archived'))
            ? () => {
                url.set({
                  q: '',
                  owner: '',
                  stage: '',
                  status: '',
                  close_from: '',
                  close_to: '',
                  archived: '',
                })
              }
            : undefined
        }
      >
        {view === 'list' ? (
          <SearchBox label="Search deals" value={url.get('q')} onChange={onSearch} />
        ) : null}
        <FilterSelect
          label="Owner"
          value={owner}
          options={people}
          onChange={(value) => {
            url.set({ owner: value })
          }}
          allLabel="All owners"
        />
        {view === 'list' ? (
          <>
            <FilterSelect
              label="Status"
              value={url.get('status')}
              options={(['open', 'won', 'lost'] as const).map((t) => ({
                value: t,
                label: STAGE_TYPE_LABELS[t],
              }))}
              onChange={(value) => {
                url.set({ status: value })
              }}
              allLabel="All statuses"
            />
            <FilterSelect
              label="Stage"
              value={url.get('stage')}
              options={(stages.data ?? []).map((s) => ({ value: s.id, label: s.name }))}
              onChange={(value) => {
                url.set({ stage: value })
              }}
              allLabel="All stages"
            />
            <FilterDates
              label="Expected close"
              from={url.get('close_from')}
              to={url.get('close_to')}
              onChange={({ from, to }) => {
                url.set({ close_from: from, close_to: to })
              }}
            />
            {canArchive ? (
              <FilterSelect
                label="Records"
                value={url.get('archived')}
                options={[{ value: 'only', label: 'Archived only' }]}
                onChange={(value) => {
                  url.set({ archived: value })
                }}
                allLabel="Active"
              />
            ) : null}
          </>
        ) : null}
      </Toolbar>
      {view === 'board' ? <DealBoard ownerId={owner} /> : <DealList />}
      <DealFormDialog open={creating} onOpenChange={setCreating} />
    </PageContainer>
  )
}

function DealList() {
  const url = useUrlState()
  const canArchive = useCan('record.archive')
  const sort = url.get('sort', 'expected_close_date')
  const status = url.get('status') as 'open' | 'won' | 'lost' | ''
  const params: OpportunityListParams = {
    page: url.page,
    sort,
    q: url.get('q'),
    ...(url.get('owner') ? { owner_id: url.get('owner') } : {}),
    ...(url.get('stage') ? { stage_id: url.get('stage') } : {}),
    ...(status ? { stage_type: status } : {}),
    ...(url.get('close_from') ? { close_from: url.get('close_from') } : {}),
    ...(url.get('close_to') ? { close_to: url.get('close_to') } : {}),
    ...(canArchive && url.get('archived') === 'only' ? { archived: 'only' as const } : {}),
  }
  const deals = useOpportunities(params)
  if (deals.isError) return <QueryError error={deals.error} onRetry={() => void deals.refetch()} />
  return (
    <>
      <DataTable
        label="Deals"
        columns={COLUMNS}
        rows={deals.data?.data}
        loading={deals.isPending}
        refreshing={deals.isPlaceholderData}
        rowHref={(d) => `/deals/${d.id}`}
        sort={sort}
        onSort={(value) => {
          url.set({ sort: value })
        }}
        empty={
          <EmptyState
            icon={Handshake}
            title="No deals match these filters"
            description="Try a different search or clear the filters."
          />
        }
      />
      <Pagination
        meta={deals.data?.meta}
        noun="deals"
        onPage={(page) => {
          url.set({ page: String(page) })
        }}
      />
    </>
  )
}

const DRAG_TYPE = 'application/x-g1-deal'

function DealBoard({ ownerId }: { readonly ownerId: string }) {
  const filter = ownerId ? { owner_id: ownerId } : {}
  const pipeline = usePipeline(filter)
  const deals = useOpportunities({
    ...filter,
    page_size: MAX_PAGE_SIZE,
    sort: 'expected_close_date',
  })
  const move = useMoveStage()
  const [lost, setLost] = useState<{ deal: OpportunitySummary; stage: Stage } | null>(null)
  const [dropTarget, setDropTarget] = useState<string | null>(null)

  if (pipeline.isError)
    return <QueryError error={pipeline.error} onRetry={() => void pipeline.refetch()} />
  if (deals.isError) return <QueryError error={deals.error} onRetry={() => void deals.refetch()} />
  if (pipeline.isPending || deals.isPending) return <TableSkeleton columns={7} rows={4} />

  const all = deals.data.data
  const byId = new Map(all.map((d) => [d.id, d]))
  const stagesInOrder = pipeline.data.columns.map((c) => c.stage)

  function moveTo(deal: OpportunitySummary, stage: Stage) {
    if (deal.stage.id === stage.id) return
    if (stage.type === 'lost') {
      setLost({ deal, stage })
      return
    }
    move.mutate({ deal, stage })
  }

  function onDrop(event: DragEvent, stage: Stage) {
    event.preventDefault()
    setDropTarget(null)
    const deal = byId.get(event.dataTransfer.getData(DRAG_TYPE))
    if (deal) moveTo(deal, stage)
  }

  const total = deals.data.meta?.total_items ?? all.length

  return (
    <>
      {total > all.length ? (
        <p role="note" className="mb-3 text-sm text-muted-foreground">
          The board shows the {all.length} deals that close first, out of {total}; stage totals
          count all of them. Filter by owner, or use the{' '}
          <Link
            to={`/deals?view=list${ownerId ? `&owner=${encodeURIComponent(ownerId)}` : ''}`}
            className="font-medium text-primary underline-offset-4 hover:underline"
          >
            list
          </Link>{' '}
          to see every deal.
        </p>
      ) : null}
      <div className="relative -mx-4 overflow-x-auto px-4 pb-4 sm:mx-0 sm:px-0">
        <div className="flex min-w-max gap-4" aria-label="Pipeline board">
          {pipeline.data.columns.map((column) => {
            const cards = all.filter((d) => d.stage.id === column.stage.id)
            return (
              <section
                key={column.stage.id}
                aria-labelledby={`stage-${column.stage.id}`}
                onDragOver={(event) => {
                  if (event.dataTransfer.types.includes(DRAG_TYPE)) {
                    event.preventDefault()
                    setDropTarget(column.stage.id)
                  }
                }}
                onDragLeave={() => {
                  setDropTarget((current) => (current === column.stage.id ? null : current))
                }}
                onDrop={(event) => {
                  onDrop(event, column.stage)
                }}
                className={cn(
                  'flex w-72 shrink-0 flex-col rounded-xl border border-border bg-muted/50 transition-colors',
                  dropTarget === column.stage.id && 'border-primary bg-accent/60',
                )}
              >
                <header className="border-b border-border px-3 py-3">
                  <div className="flex items-center justify-between gap-2">
                    <h2
                      id={`stage-${column.stage.id}`}
                      className="text-sm font-semibold text-foreground"
                    >
                      {column.stage.name}
                    </h2>
                    <span className="rounded-full bg-card px-2 py-0.5 text-xs font-medium text-muted-foreground ring-1 ring-border">
                      {column.count}
                    </span>
                  </div>
                  <p className="mt-0.5 text-xs text-muted-foreground tabular-nums">
                    {formatMoney(column.total_value)}
                    {column.stage.type === 'open'
                      ? ''
                      : ` · ${STAGE_TYPE_LABELS[column.stage.type]}`}
                  </p>
                </header>
                <ul className="flex min-h-24 flex-1 flex-col gap-2 p-2">
                  {cards.length === 0 ? (
                    <li className="rounded-lg border border-dashed border-border px-3 py-6 text-center text-xs text-muted-foreground">
                      {column.count ? 'Not loaded: see the list' : 'No deals'}
                    </li>
                  ) : (
                    cards.map((deal) => (
                      <DealCard
                        key={deal.id}
                        deal={deal}
                        stages={stagesInOrder}
                        onMove={moveTo}
                        disabled={move.isPending}
                      />
                    ))
                  )}
                </ul>
              </section>
            )
          })}
        </div>
      </div>
      <LostReasonDialog
        deal={lost?.deal ?? null}
        stage={lost?.stage ?? null}
        onClose={() => {
          setLost(null)
        }}
      />
    </>
  )
}

function DealCard({
  deal,
  stages,
  onMove,
  disabled,
}: {
  readonly deal: OpportunitySummary
  readonly stages: readonly Stage[]
  readonly onMove: (deal: OpportunitySummary, stage: Stage) => void
  readonly disabled: boolean
}) {
  return (
    <li
      draggable
      onDragStart={(event) => {
        event.dataTransfer.setData(DRAG_TYPE, deal.id)
        event.dataTransfer.effectAllowed = 'move'
      }}
      className="cursor-grab rounded-lg border border-border bg-card p-3 shadow-surface transition-shadow hover:shadow-raised active:cursor-grabbing"
    >
      <Link
        to={`/deals/${deal.id}`}
        className="block text-sm font-medium text-foreground hover:text-primary hover:underline focus-visible:rounded-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
      >
        {deal.name}
      </Link>
      <p className="mt-0.5 truncate text-xs text-muted-foreground">
        <RecordLinkView link={deal.customer ?? deal.primary_contact} />
      </p>
      <div className="mt-2 flex items-center justify-between gap-2">
        <span className="text-sm font-semibold text-foreground tabular-nums">
          {formatMoney(deal.value, true)}
        </span>
        <span
          className={cn(
            'inline-flex items-center gap-1 text-xs',
            deal.is_close_date_overdue ? 'font-medium text-red-700' : 'text-muted-foreground',
          )}
        >
          <CalendarClock aria-hidden="true" className="size-3.5" />
          {formatDate(deal.expected_close_date)}
          {deal.is_close_date_overdue ? <span className="sr-only">(overdue)</span> : null}
        </span>
      </div>
      <div className="mt-2 flex items-center justify-between gap-2 border-t border-border pt-2">
        <span className="min-w-0 truncate text-xs text-muted-foreground">
          {deal.owner.full_name}
        </span>
        <Select
          aria-label={`Move ${deal.name} to stage`}
          value={deal.stage.id}
          disabled={disabled}
          onChange={(event) => {
            const stage = stages.find((s) => s.id === event.target.value)
            if (stage) onMove(deal, stage)
          }}
          className="h-7 w-28 px-2 pr-1 text-xs"
        >
          {stages.map((stage) => (
            <option key={stage.id} value={stage.id}>
              {stage.id === deal.stage.id ? 'Move to…' : stage.name}
            </option>
          ))}
        </Select>
      </div>
    </li>
  )
}
