import { Bell, CheckCheck } from 'lucide-react'

import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { Button } from '@/components/ui/button'

import { errorMessage } from '@/features/crm/api/hooks'
import { EmptyState, FilterSelect, Pagination, TableSkeleton } from '@/features/crm/ui/list'
import { useToast } from '@/features/crm/ui/toast-context'
import { useUrlState } from '@/features/crm/ui/url-state'
import { QueryError } from '@/features/demo/components'
import { cn } from '@/lib/utils'

import { useAuth } from '../auth-context'
import { NotificationRow } from '../NotificationRow'
import { useMarkAllRead, useMarkRead, useNotifications, useUnreadCount } from '../notifications'

/** Every notification of the signed-in user (NOTIF-01). The demo has none to show. */
export function NotificationsPage() {
  const { mode } = useAuth()
  return (
    <PageContainer className="max-w-4xl">
      {mode === 'session' ? (
        <NotificationCentre />
      ) : (
        <>
          <PageHeader title="Notifications" />
          <EmptyState
            icon={Bell}
            title="Not available in Demo Mode"
            description="Notifications belong to a signed-in user. The demo backend has no sign-in and no notifications endpoint."
          />
        </>
      )}
    </PageContainer>
  )
}

function NotificationCentre() {
  const url = useUrlState()
  const { notify } = useToast()
  const unreadOnly = url.get('show') === 'unread'
  const list = useNotifications({ unreadOnly, page: url.page })
  const count = useUnreadCount()
  const markRead = useMarkRead()
  const markAll = useMarkAllRead()
  const unread = count.data ?? 0
  const onError = (error: unknown) => {
    notify('error', 'The notification was not updated', errorMessage(error))
  }

  return (
    <>
      <PageHeader
        title="Notifications"
        description={
          count.data === undefined
            ? 'Assignments, overdue tasks and other events that concern you.'
            : unread
              ? `${String(unread)} unread`
              : 'You are up to date.'
        }
        actions={
          <Button
            variant="outline"
            disabled={!unread || markAll.isPending}
            onClick={() => {
              markAll.mutate(undefined, { onError })
            }}
          >
            <CheckCheck aria-hidden="true" />
            Mark all as read
          </Button>
        }
      />
      <div className="mb-4">
        <FilterSelect
          label="Show"
          value={unreadOnly ? 'unread' : ''}
          allLabel="All notifications"
          options={[{ value: 'unread', label: 'Unread only' }]}
          onChange={(value) => {
            url.set({ show: value })
          }}
        />
      </div>
      {list.isPending ? (
        <TableSkeleton columns={1} rows={6} />
      ) : list.isError ? (
        <QueryError error={list.error} onRetry={() => void list.refetch()} />
      ) : list.data.data.length === 0 ? (
        <EmptyState
          icon={Bell}
          title={unreadOnly ? 'No unread notifications' : 'No notifications yet'}
          description="You are told when a record or task is assigned to you and when a task is overdue."
        />
      ) : (
        <>
          <ul
            aria-label="Notifications"
            className={cn(
              'divide-y divide-border overflow-hidden rounded-xl border border-border bg-card shadow-surface',
              list.isPlaceholderData && 'opacity-60',
            )}
          >
            {list.data.data.map((n) => (
              <li key={n.id} className="flex items-center">
                <div className="min-w-0 flex-1">
                  <NotificationRow
                    notification={n}
                    onOpen={() => {
                      if (!n.read_at) markRead.mutate(n.id, { onError })
                    }}
                  />
                </div>
                {n.read_at ? null : (
                  <Button
                    variant="ghost"
                    size="xs"
                    className="mr-3 shrink-0"
                    disabled={markRead.isPending}
                    onClick={() => {
                      markRead.mutate(n.id, { onError })
                    }}
                  >
                    Mark as read
                  </Button>
                )}
              </li>
            ))}
          </ul>
          <Pagination
            meta={list.data.meta}
            noun="notifications"
            onPage={(page) => {
              url.set({ page: String(page) })
            }}
          />
        </>
      )}
    </>
  )
}
