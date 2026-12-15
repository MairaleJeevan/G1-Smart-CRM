import { QueryError } from '@/features/demo/components'

import { MAX_PAGE_SIZE, type OpportunityListParams } from '../../api/client'
import { useOpportunities } from '../../api/hooks'
import { formatDate, formatMoney } from '../../format'
import { OwnerCell, StageBadge } from '../../ui/badges'
import { DataTable, EmptyState } from '../../ui/list'

/** The deals that match a filter (a lead's, an owner's), without paging controls. */
export function RelatedDeals({
  filter,
  label,
  empty,
  hint,
}: {
  readonly filter: OpportunityListParams
  readonly label: string
  readonly empty: string
  readonly hint?: string
}) {
  const deals = useOpportunities({
    page_size: MAX_PAGE_SIZE,
    sort: 'expected_close_date',
    ...filter,
  })
  if (deals.isError) return <QueryError error={deals.error} onRetry={() => void deals.refetch()} />
  return (
    <DataTable
      label={label}
      rows={deals.data?.data}
      loading={deals.isPending}
      rowHref={(d) => `/deals/${d.id}`}
      empty={<EmptyState title={empty} {...(hint ? { description: hint } : {})} />}
      columns={[
        { key: 'name', header: 'Deal', cell: (d) => <span className="font-medium">{d.name}</span> },
        { key: 'stage', header: 'Stage', cell: (d) => <StageBadge stage={d.stage} /> },
        {
          key: 'value',
          header: 'Value',
          cell: (d) => formatMoney(d.value),
          className: 'text-right tabular-nums whitespace-nowrap',
        },
        {
          key: 'close',
          header: 'Expected close',
          cell: (d) => formatDate(d.expected_close_date),
          className: 'hidden md:table-cell whitespace-nowrap',
        },
        {
          key: 'owner',
          header: 'Owner',
          cell: (d) => <OwnerCell owner={d.owner} />,
          className: 'hidden lg:table-cell',
        },
      ]}
    />
  )
}
