import { Bell } from 'lucide-react'
import { Popover } from 'radix-ui'
import { useState } from 'react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'

import { NotificationRow } from './NotificationRow'
import { useMarkAllRead, useMarkRead, useNotifications, useUnreadCount } from './notifications'
import type { NotificationView } from './schemas'

/**
 * The bell (NOTIF-01; NOTIF-API-01 to 04): the latest notifications, with a link to the
 * full list. Session mode only: the demo has no notifications.
 */
export function NotificationsMenu() {
  const [open, setOpen] = useState(false)
  const count = useUnreadCount()
  const list = useNotifications({ unreadOnly: false, page: 1 }, open)
  const markRead = useMarkRead()
  const markAll = useMarkAllRead()
  const unread = count.data ?? 0

  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <Button
          variant="ghost"
          size="icon"
          className="relative"
          aria-label={unread ? `Notifications, ${String(unread)} unread` : 'Notifications'}
        >
          <Bell aria-hidden="true" />
          {unread ? (
            <span
              aria-hidden="true"
              className="absolute top-1 right-1 min-w-4 rounded-full bg-destructive px-1 text-[0.625rem] leading-4 font-semibold text-white"
            >
              {unread > 99 ? '99+' : unread}
            </span>
          ) : null}
        </Button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          align="end"
          sideOffset={6}
          aria-label="Notifications"
          className="z-50 w-80 max-w-[calc(100vw-1rem)] rounded-xl border border-border bg-card text-sm shadow-raised"
        >
          <div className="flex items-center justify-between border-b border-border px-4 py-3">
            <p className="font-semibold text-foreground">Notifications</p>
            <Button
              variant="ghost"
              size="xs"
              disabled={!unread || markAll.isPending}
              onClick={() => {
                markAll.mutate(undefined)
              }}
            >
              Mark all as read
            </Button>
          </div>
          <NotificationList
            items={list.data?.data}
            loading={list.isPending}
            failed={list.isError}
            onOpen={(n) => {
              if (!n.read_at) markRead.mutate(n.id)
              setOpen(false)
            }}
          />
          <div className="border-t border-border p-2 text-center">
            <Button variant="link" size="sm" asChild>
              <Link
                to="/notifications"
                onClick={() => {
                  setOpen(false)
                }}
              >
                View all notifications
              </Link>
            </Button>
          </div>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}

function NotificationList({
  items,
  loading,
  failed,
  onOpen,
}: {
  readonly items: readonly NotificationView[] | undefined
  readonly loading: boolean
  readonly failed: boolean
  readonly onOpen: (n: NotificationView) => void
}) {
  if (failed)
    return <p className="px-4 py-6 text-destructive">Notifications could not be loaded.</p>
  if (loading || !items) return <p className="px-4 py-6 text-muted-foreground">Loading…</p>
  if (items.length === 0)
    return <p className="px-4 py-6 text-muted-foreground">No notifications.</p>
  return (
    <ul className="max-h-96 divide-y divide-border overflow-y-auto">
      {items.map((n) => (
        <li key={n.id}>
          <NotificationRow
            notification={n}
            onOpen={() => {
              onOpen(n)
            }}
          />
        </li>
      ))}
    </ul>
  )
}
