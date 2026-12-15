import { Card, CardBody, CardHeader } from '@/components/ui/card'

import { QueryError, Skeleton } from '@/features/demo/components'

import { useClosedDealsByPeriod, useTimeZone } from '../../api/hooks'
import { formatMoney } from '../../format'
import { dayIn, lastMonths } from '../../ui/calendar'
import { ColumnChart } from '../../ui/charts'

/** Won value per month, up to today. It does not follow the period filter, and says so. */
export function RevenueTrendCard({
  months,
  userId,
  className,
}: {
  readonly months: number
  readonly userId: string
  readonly className?: string
}) {
  const spans = lastMonths(dayIn(useTimeZone()), months)
  const trend = useClosedDealsByPeriod(spans, userId)
  return (
    <Card {...(className ? { className } : {})}>
      <CardHeader
        title="Revenue trend"
        description={`Value of deals won per month, last ${String(months)} months`}
      />
      <CardBody className="pb-10">
        {trend.error ? (
          <QueryError error={trend.error} onRetry={trend.refetch} />
        ) : trend.isPending ? (
          <Skeleton className="h-52" />
        ) : (
          <ColumnChart
            label="Won value per month"
            data={spans.map((span, i) => {
              const won = trend.data[i]?.won
              const count = won?.count ?? 0
              return {
                key: span.from,
                label: span.short,
                value: Number(won?.value ?? 0),
                display: formatMoney(won?.value ?? '0', true),
                detail: `${span.label}: ${formatMoney(won?.value ?? '0')}, ${String(count)} ${count === 1 ? 'deal' : 'deals'} won`,
              }
            })}
          />
        )}
      </CardBody>
    </Card>
  )
}
