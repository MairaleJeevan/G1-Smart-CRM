import { CalendarClock } from 'lucide-react'

import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'

import { QueryError } from '@/features/demo/components'

import { useRecentActivities } from '../../api/hooks'
import { ACTIVITY_TYPES, type ActivityType } from '../../api/schemas'
import { ACTIVITY_TYPE_LABELS, labelled } from '../../format'
import { EmptyState, FilterSelect, TableSkeleton, Toolbar } from '../../ui/list'
import { useUrlState } from '../../ui/url-state'
import { ActivityItem } from '../shared/RecordPanels'

/** The API's maximum for the recent feed. */
const FEED_SIZE = 50

/**
 * The latest activities visible to the user, across all records. Activities are logged
 * from a record's page (a lead, contact, company or deal), where they belong.
 */
export function ActivitiesPage() {
  const url = useUrlState()
  const type = url.get('type') as ActivityType | ''
  const feed = useRecentActivities(FEED_SIZE)
  const shown = (feed.data ?? []).filter((a) => !type || a.type === type)

  return (
    <PageContainer>
      <PageHeader
        title="Activities"
        description={`The ${String(FEED_SIZE)} most recent calls, meetings, emails and notes. Log a new activity from a lead, contact, company or deal.`}
      />
      <Toolbar
        onClear={
          type
            ? () => {
                url.set({ type: '' })
              }
            : undefined
        }
      >
        <FilterSelect
          label="Type"
          value={type}
          options={labelled(ACTIVITY_TYPES, ACTIVITY_TYPE_LABELS)}
          onChange={(value) => {
            url.set({ type: value })
          }}
          allLabel="All types"
        />
      </Toolbar>
      {feed.isPending ? (
        <TableSkeleton columns={1} rows={6} />
      ) : feed.isError ? (
        <QueryError error={feed.error} onRetry={() => void feed.refetch()} />
      ) : shown.length === 0 ? (
        <EmptyState icon={CalendarClock} title="No activities to show" />
      ) : (
        <ol
          aria-label="Recent activities"
          className="rounded-xl border border-border bg-card p-5 shadow-surface"
        >
          {shown.map((activity) => (
            <ActivityItem key={activity.id} activity={activity} showRelated />
          ))}
        </ol>
      )}
    </PageContainer>
  )
}
