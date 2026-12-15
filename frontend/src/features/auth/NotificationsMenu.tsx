import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Bell } from 'lucide-react'
import { Popover } from 'radix-ui'
import { useState } from 'react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'

import { useAuth } from './auth-context'
import { typeLabel } from './notification-labels'
import type { NotificationView } from './schemas'

const RECORD_PATHS: Readonly<Record<string, string>> = {
  lead: '/leads',
  customer: '/companies',
  contact: '/contacts',
  opportunity: '/deals',
  task: '/tasks',
}

/**
 * The bell (NOTIF-01; NOTIF-API-01 to 04). Session mode only: the demo has no
 * notifications. A target the user can no longer see has no link (NOTIF-03, D3-26).
 */
export function NotificationsMenu() {
  const { api } = useAuth()
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const count = useQuery({
    queryKey: ['notifications', 'unread-count'],
    queryFn: () => api.unreadCount(),
    refetchInterval: 60_000,
  })
  const list = useQuery({
    queryKey: ['notifications', 'list'],
    queryFn: () => api.notifications(false),
    enabled: open,
  })
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['notifications'] })
  const markRead = useMutation({ mutationFn: (id: string) => api.markRead(id), onSettled: refresh })
  const markAll = useMutation({ mutationFn: () => api.markAllRead(), onSettled: refresh })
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
          className="z-50 w-80 rounded-xl border border-border bg-card text-sm shadow-raised"
        >
          <div className="flex items-center justify-between border-b border-border px-4 py-3">
            <p className="font-semibold text-foreground">Notifications</p>
            <Button
              variant="ghost"
              size="xs"
              disabled={!unread || markAll.isPending}
              onClick={() => {
                markAll.mutate()
              }}
            >
              Mark all as read
            </Button>
          </div>
          <NotificationList
            items={list.data}
            loading={list.isPending}
            failed={list.isError}
            onOpen={(n) => {
              if (!n.read_at) markRead.mutate(n.id)
              setOpen(false)
            }}
          />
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
      {items.map((n) => {
        const target = n.target
        const path = target?.visible ? RECORD_PATHS[target.type] : undefined
        const text = (
          <>
            <span className="block font-medium text-foreground">{typeLabel(n.type)}</span>
            <span className="block text-xs text-muted-foreground">
              {target ? (target.visible ? target.label : 'Record no longer visible to you') : null}
              {n.actor ? ` · ${n.actor.full_name}` : null}
            </span>
          </>
        )
        return (
          <li key={n.id} className={n.read_at ? 'opacity-70' : ''}>
            {path && target ? (
              <Link
                to={`${path}/${target.id}`}
                className="block px-4 py-3 hover:bg-muted"
                onClick={() => {
                  onOpen(n)
                }}
              >
                {text}
              </Link>
            ) : (
              <button
                type="button"
                className="block w-full px-4 py-3 text-left hover:bg-muted"
                onClick={() => {
                  onOpen(n)
                }}
              >
                {text}
              </button>
            )}
          </li>
        )
      })}
    </ul>
  )
}
