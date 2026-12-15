import { ScrollText } from 'lucide-react'
import { Link } from 'react-router'

import { QueryError } from '@/features/demo/components'
import { useAuditLog } from '@/features/org/hooks'
import { words } from '@/features/org/labels'
import type { AuditLogEntry } from '@/features/org/schemas'

import { useUsers } from '../../api/hooks'
import { recordTypeSchema } from '../../api/schemas'
import { RECORD_PATHS, RECORD_TYPE_LABELS, fieldLabel, formatDateTime } from '../../format'
import {
  DataTable,
  EmptyState,
  FilterDates,
  FilterSelect,
  Pagination,
  Toolbar,
} from '../../ui/list'
import { useUrlState } from '../../ui/url-state'

/** `record_type` values of LLD 2.3.9. */
const AUDIT_TYPES = [
  'lead',
  'customer',
  'contact',
  'opportunity',
  'task',
  'activity',
  'user',
  'team',
  'pipeline_stage',
  'organization',
  'import',
  'export',
] as const

function typeName(type: string): string {
  const known = recordTypeSchema.safeParse(type)
  return known.success ? RECORD_TYPE_LABELS[known.data] : words(type)
}

/** CRM records are linked; the entry has no label because a record may be gone (LLD 3.8.16). */
function RecordCell({ record }: { readonly record: AuditLogEntry['record'] }) {
  if (!record) return <span className="text-muted-foreground">—</span>
  const known = recordTypeSchema.safeParse(record.type)
  if (!known.success) return <>{typeName(record.type)}</>
  return (
    <Link
      to={`${RECORD_PATHS[known.data]}/${record.id}`}
      className="font-medium text-primary underline-offset-4 hover:underline focus-visible:rounded-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
    >
      {typeName(record.type)}
    </Link>
  )
}

function display(value: unknown): string {
  if (value === null || value === undefined || value === '') return '—'
  return typeof value === 'string' ? value : JSON.stringify(value)
}

/** The organization's audit trail, newest first (AUD-API-01). Needs `audit.view`. */
export function AuditSection() {
  const url = useUrlState()
  const users = useUsers()
  const actor = url.get('actor')
  const type = url.get('type')
  const from = url.get('from')
  const to = url.get('to')
  const log = useAuditLog({
    page: url.page,
    ...(actor ? { actor_user_id: actor } : {}),
    ...(type ? { record_type: [type] } : {}),
    ...(from ? { occurred_from: from } : {}),
    ...(to ? { occurred_to: to } : {}),
  })
  const filtered = Boolean(actor || type || from || to)

  return (
    <>
      <Toolbar
        onClear={
          filtered
            ? () => {
                url.set({ actor: '', type: '', from: '', to: '' })
              }
            : undefined
        }
      >
        <FilterSelect
          label="Changed by"
          value={actor}
          options={(users.data ?? []).map((u) => ({ value: u.id, label: u.full_name }))}
          allLabel="Anyone"
          onChange={(value) => {
            url.set({ actor: value })
          }}
        />
        <FilterSelect
          label="Record type"
          value={type}
          options={AUDIT_TYPES.map((t) => ({ value: t, label: typeName(t) }))}
          allLabel="All types"
          onChange={(value) => {
            url.set({ type: value })
          }}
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
      {log.isError ? (
        <QueryError error={log.error} onRetry={() => void log.refetch()} />
      ) : (
        <>
          <DataTable
            label="Audit log"
            rows={log.data?.data}
            loading={log.isPending}
            refreshing={log.isPlaceholderData}
            empty={
              <EmptyState
                icon={ScrollText}
                title={filtered ? 'No entries match these filters' : 'No entries yet'}
              />
            }
            columns={[
              {
                key: 'when',
                header: 'When',
                cell: (e) => formatDateTime(e.occurred_at),
                className: 'whitespace-nowrap',
              },
              {
                key: 'who',
                header: 'Who',
                cell: (e) => e.actor.user?.full_name ?? words(e.actor.kind),
              },
              { key: 'action', header: 'Action', cell: (e) => words(e.action) },
              { key: 'record', header: 'Record', cell: (e) => <RecordCell record={e.record} /> },
              {
                key: 'changes',
                header: 'Changes',
                cell: (e) => (
                  <ul className="space-y-0.5 text-xs text-muted-foreground">
                    {e.changes.map((c) => (
                      <li key={c.field} className="break-words">
                        <span className="font-medium text-foreground">{fieldLabel(c.field)}</span>:{' '}
                        {display(c.old)} → {display(c.new)}
                      </li>
                    ))}
                  </ul>
                ),
              },
            ]}
          />
          <Pagination
            meta={log.data?.meta}
            noun="entries"
            onPage={(page) => {
              url.set({ page: String(page) })
            }}
          />
        </>
      )}
    </>
  )
}
