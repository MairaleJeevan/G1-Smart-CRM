import { Link } from 'react-router'

import { cn } from '@/lib/utils'

import { typeLabel } from './notification-labels'
import type { NotificationView } from './schemas'

const RECORD_PATHS: Readonly<Record<string, string>> = {
  lead: '/leads',
  customer: '/companies',
  contact: '/contacts',
  opportunity: '/deals',
  task: '/tasks',
}

const when = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' })

/**
 * One notification. It opens its record and is then read; one whose record the user can
 * no longer see has no link (NOTIF-03, D3-26), so choosing it only marks it as read.
 */
export function NotificationRow({
  notification: n,
  onOpen,
}: {
  readonly notification: NotificationView
  readonly onOpen: () => void
}) {
  const target = n.target
  const path = target?.visible ? RECORD_PATHS[target.type] : undefined
  const className =
    'flex w-full items-start gap-3 px-4 py-3 text-left text-sm hover:bg-muted focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none focus-visible:ring-inset'
  const content = (
    <>
      <span
        aria-hidden="true"
        className={cn(
          'mt-1.5 size-2 shrink-0 rounded-full',
          n.read_at ? 'bg-border' : 'bg-primary',
        )}
      />
      <span className="min-w-0 flex-1">
        <span className={cn('block text-foreground', !n.read_at && 'font-medium')}>
          {typeLabel(n.type)}
          {n.read_at ? null : <span className="sr-only"> (unread)</span>}
        </span>
        <span className="block text-xs text-muted-foreground">
          {target ? (target.visible ? target.label : 'Record no longer visible to you') : null}
          {n.actor ? `${target ? ' · ' : ''}${n.actor.full_name}` : null}
        </span>
        <time dateTime={n.created_at} className="block text-xs text-muted-foreground">
          {when.format(new Date(n.created_at))}
        </time>
      </span>
    </>
  )
  return path && target ? (
    <Link to={`${path}/${target.id}`} className={className} onClick={onOpen}>
      {content}
    </Link>
  ) : (
    <button type="button" className={className} onClick={onOpen}>
      {content}
    </button>
  )
}
