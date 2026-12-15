import { CalendarClock, Plus } from 'lucide-react'
import { useCallback, useState } from 'react'

import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { Button } from '@/components/ui/button'

import { useCan } from '@/features/auth/auth-context'
import { QueryError } from '@/features/demo/components'

import { useRecentActivities, useTimeZone } from '../../api/hooks'
import { ACTIVITY_TYPES, type Activity, type ActivityType } from '../../api/schemas'
import { ACTIVITY_TYPE_LABELS, formatDate, labelled } from '../../format'
import { dayIn } from '../../ui/calendar'
import {
  EmptyState,
  FilterDates,
  FilterSelect,
  SearchBox,
  TableSkeleton,
  Toolbar,
} from '../../ui/list'
import { useUrlState } from '../../ui/url-state'
import { ActivityItem } from '../shared/RecordPanels'
import { ActivityDialog } from './ActivityDialog'

/** The API's maximum for the recent feed. */
const FEED_SIZE = 50

/** Activities of one calendar day, in feed order (newest first). */
function groupByDay(activities: readonly Activity[], timeZone: string) {
  const groups = new Map<string, Activity[]>()
  for (const activity of activities) {
    const day = dayIn(timeZone, new Date(activity.occurred_at))
    groups.set(day, [...(groups.get(day) ?? []), activity])
  }
  return [...groups]
}

/**
 * The latest activities visible to the user, across all records. The API has no search or
 * paging for this feed (the paged timeline needs one record), so the filters here narrow
 * the loaded activities, and the page says so.
 */
export function ActivitiesPage() {
  const url = useUrlState()
  const timeZone = useTimeZone()
  const canCreate = useCan('record.create')
  const [dialog, setDialog] = useState<{ readonly activity?: Activity } | null>(null)
  const feed = useRecentActivities(FEED_SIZE)
  const type = url.get('type') as ActivityType | ''
  const author = url.get('by')
  const from = url.get('from')
  const to = url.get('to')
  const q = url.get('q')
  const { set } = url
  const onSearch = useCallback(
    (value: string) => {
      set({ q: value })
    },
    [set],
  )

  const all = feed.data ?? []
  const authors = [...new Map(all.map((a) => [a.created_by.id, a.created_by.full_name]))]
  const needle = q.toLocaleLowerCase()
  const shown = all.filter((a) => {
    const day = dayIn(timeZone, new Date(a.occurred_at))
    return (
      (!type || a.type === type) &&
      (!author || a.created_by.id === author) &&
      (!from || day >= from) &&
      (!to || day <= to) &&
      (!needle ||
        [a.subject, a.body ?? '', a.related.visible ? a.related.label : '']
          .join('\n')
          .toLocaleLowerCase()
          .includes(needle))
    )
  })
  const filtered = Boolean(type || author || from || to || q)

  return (
    <PageContainer>
      <PageHeader
        title="Activities"
        description={`The ${String(FEED_SIZE)} most recent calls, meetings, emails and notes you can see. A record's own page has its full timeline.`}
        actions={
          canCreate ? (
            <Button
              onClick={() => {
                setDialog({})
              }}
            >
              <Plus aria-hidden="true" />
              Log activity
            </Button>
          ) : undefined
        }
      />
      <Toolbar
        onClear={
          filtered
            ? () => {
                url.set({ q: '', type: '', by: '', from: '', to: '' })
              }
            : undefined
        }
      >
        <SearchBox label="Search recent activities" value={q} onChange={onSearch} />
        <FilterSelect
          label="Type"
          value={type}
          options={labelled(ACTIVITY_TYPES, ACTIVITY_TYPE_LABELS)}
          onChange={(value) => {
            url.set({ type: value })
          }}
          allLabel="All types"
        />
        <FilterSelect
          label="Logged by"
          value={author}
          options={authors.map(([value, label]) => ({ value, label }))}
          onChange={(value) => {
            url.set({ by: value })
          }}
          allLabel="Everyone"
        />
        <FilterDates
          label="Date"
          from={from}
          to={to}
          onChange={(dates) => {
            url.set(dates)
          }}
        />
      </Toolbar>
      {feed.isPending ? (
        <TableSkeleton columns={1} rows={6} />
      ) : feed.isError ? (
        <QueryError error={feed.error} onRetry={() => void feed.refetch()} />
      ) : shown.length === 0 ? (
        <EmptyState
          icon={CalendarClock}
          title={filtered ? 'No recent activities match these filters' : 'No activities yet'}
          description={
            filtered
              ? `Only the ${String(FEED_SIZE)} most recent activities are searched. Older ones are on the record's own page.`
              : 'Log a call, meeting, email or note to start the timeline.'
          }
        />
      ) : (
        <div className="space-y-6">
          <p aria-live="polite" className="text-sm text-muted-foreground">
            {filtered
              ? `${String(shown.length)} of the ${String(all.length)} most recent activities`
              : `${String(all.length)} most recent activities`}
          </p>
          {groupByDay(shown, timeZone).map(([day, activities]) => (
            <section key={day} aria-labelledby={`day-${day}`}>
              <h2 id={`day-${day}`} className="mb-2 text-sm font-semibold text-foreground">
                {formatDate(day)}
              </h2>
              <ol
                aria-labelledby={`day-${day}`}
                className="rounded-xl border border-border bg-card p-5 shadow-surface"
              >
                {activities.map((activity) => (
                  <ActivityItem
                    key={activity.id}
                    activity={activity}
                    showRelated
                    onEdit={() => {
                      setDialog({ activity })
                    }}
                  />
                ))}
              </ol>
            </section>
          ))}
        </div>
      )}
      <ActivityDialog
        open={dialog !== null}
        onOpenChange={(open) => {
          if (!open) setDialog(null)
        }}
        {...(dialog?.activity ? { activity: dialog.activity } : {})}
      />
    </PageContainer>
  )
}
