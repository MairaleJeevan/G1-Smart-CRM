import { UserPlus, Users } from 'lucide-react'
import { useCallback, useState } from 'react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/button'
import { env } from '@/config/env'

import { QueryError } from '@/features/demo/components'
import { useCanAdminister, useMemberList } from '@/features/org/hooks'
import { ROLE_TONES, USER_STATUSES, words } from '@/features/org/labels'

import { useTeams } from '../../api/hooks'
import { ROLES, type UserView } from '../../api/schemas'
import { ROLE_LABELS, labelled } from '../../format'
import { Avatar, Pill } from '../../ui/badges'
import {
  DataTable,
  EmptyState,
  FilterSelect,
  Pagination,
  SearchBox,
  Toolbar,
  type Column,
} from '../../ui/list'
import { useUrlState } from '../../ui/url-state'
import { InvitationActions } from './InvitationActions'
import { InviteDialog } from './InviteDialog'

export function UserStatus({ status }: { readonly status: string }) {
  return (
    <Pill tone={status === 'active' ? 'emerald' : status === 'invited' ? 'amber' : 'slate'}>
      {words(status)}
    </Pill>
  )
}

const statusLabel = (status: string) =>
  status === 'invited' ? 'Pending invitation' : words(status)

/** Members and pending invitations (USR-API-01, 04 to 06). */
export function MembersSection() {
  const url = useUrlState()
  const administer = useCanAdminister()
  const teams = useTeams()
  const [inviting, setInviting] = useState(false)
  // The API refuses these two filters to anyone but an Org Admin (USR-API-01).
  const canSearch = administer || env.authMode === 'demo'
  const role = url.get('role')
  const status = canSearch ? url.get('status') : ''
  const q = canSearch ? url.get('q') : ''
  const members = useMemberList({ page: url.page, q, role, status })
  const teamName = new Map((teams.data ?? []).map((t) => [t.id, t.name]))
  const { set } = url
  const onSearch = useCallback(
    (value: string) => {
      set({ q: value })
    },
    [set],
  )

  const columns: readonly Column<UserView>[] = [
    {
      key: 'name',
      header: 'Name',
      cell: (u) => (
        <span className="inline-flex items-center gap-2.5">
          <Avatar name={u.full_name} />
          <span className="min-w-0">
            <Link
              to={`/team/${u.id}`}
              className="block font-medium text-foreground hover:text-primary hover:underline focus-visible:rounded-sm focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
            >
              {u.full_name}
            </Link>
            <span className="block text-xs text-muted-foreground">{u.email}</span>
          </span>
        </span>
      ),
    },
    {
      key: 'role',
      header: 'Role',
      cell: (u) => <Pill tone={ROLE_TONES[u.role]}>{ROLE_LABELS[u.role]}</Pill>,
    },
    {
      key: 'team',
      header: 'Team',
      cell: (u) => (u.team_id ? (teamName.get(u.team_id) ?? '—') : '—'),
      className: 'hidden sm:table-cell',
    },
    ...(canSearch
      ? [
          {
            key: 'status',
            header: 'Status',
            cell: (u: UserView) => (u.status ? <UserStatus status={u.status} /> : '—'),
            className: 'hidden md:table-cell',
          },
          {
            key: 'tz',
            header: 'Time zone',
            cell: (u: UserView) => u.timezone ?? '—',
            className: 'hidden lg:table-cell',
          },
        ]
      : []),
    ...(administer
      ? [
          {
            key: 'actions',
            header: 'Invitation',
            cell: (u: UserView) => (u.status === 'invited' ? <InvitationActions user={u} /> : null),
          },
        ]
      : []),
  ]

  return (
    <>
      <Toolbar
        onClear={
          q || role || status
            ? () => {
                url.set({ q: '', role: '', status: '' })
              }
            : undefined
        }
      >
        {canSearch ? (
          <SearchBox label="Search members" value={url.get('q')} onChange={onSearch} />
        ) : null}
        <FilterSelect
          label="Role"
          value={role}
          options={labelled(ROLES, ROLE_LABELS)}
          allLabel="All roles"
          onChange={(value) => {
            url.set({ role: value })
          }}
        />
        {canSearch ? (
          <FilterSelect
            label="Status"
            value={status}
            options={USER_STATUSES.map((s) => ({ value: s, label: statusLabel(s) }))}
            allLabel="All statuses"
            onChange={(value) => {
              url.set({ status: value })
            }}
          />
        ) : null}
        {administer ? (
          <Button
            className="sm:order-last"
            onClick={() => {
              setInviting(true)
            }}
          >
            <UserPlus aria-hidden="true" />
            Invite member
          </Button>
        ) : null}
      </Toolbar>
      {members.error ? (
        <QueryError error={members.error} onRetry={members.refetch} />
      ) : (
        <>
          <DataTable
            label="Members"
            rows={members.rows}
            loading={members.isPending}
            refreshing={members.refreshing}
            rowHref={(u) => `/team/${u.id}`}
            columns={columns}
            empty={<EmptyState icon={Users} title="No members match these filters" />}
          />
          <Pagination
            meta={members.meta}
            noun="members"
            onPage={(page) => {
              url.set({ page: String(page) })
            }}
          />
        </>
      )}
      <InviteDialog open={inviting} onOpenChange={setInviting} />
    </>
  )
}
