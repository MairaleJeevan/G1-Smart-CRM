import { Info } from 'lucide-react'

import { env } from '@/config/env'

import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { Card, CardBody, CardHeader } from '@/components/ui/card'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

import { QueryError } from '@/features/demo/components'

import { useDemoInfo, useStages, useTeams, useUsers } from '../../api/hooks'
import { ROLE_LABELS, STAGE_TYPE_LABELS, formatDate } from '../../format'
import { Avatar, Pill, StageBadge } from '../../ui/badges'
import { DataTable } from '../../ui/list'

/**
 * Demo users, teams and pipeline stages, read-only. Managing them (invitations, roles,
 * stage editing) needs real authentication and is not part of the demo.
 */
export function TeamPage() {
  const info = useDemoInfo()
  const demo = env.authMode === 'demo'
  const users = useUsers()
  const teams = useTeams()
  const stages = useStages()
  const teamName = new Map((teams.data ?? []).map((t) => [t.id, t.name]))

  return (
    <PageContainer>
      <PageHeader
        title="Team & settings"
        description={
          demo
            ? 'The fictional demo organization: its users, teams and pipeline stages.'
            : 'Your organization: its users, teams and pipeline stages (read-only here).'
        }
      />
      {demo ? (
        <div
          role="note"
          className="mb-6 flex items-start gap-3 rounded-xl border border-border bg-card p-4 text-sm shadow-surface"
        >
          <Info aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-primary" />
          <div className="space-y-1 text-muted-foreground">
            <p>
              <span className="font-medium text-foreground">Read-only in the demo.</span> There is
              no sign-in: every request acts as{' '}
              <span className="font-medium text-foreground">
                {info.data?.acting_user.full_name ?? 'the demo Org Admin'}
              </span>
              . Roles below decide what the API allows; the UI shows only the actions the API
              reports as allowed.
            </p>
            {info.data ? (
              <p>
                {info.data.organization['name']} · Currency {info.data.organization['currency']} ·
                Time zone {info.data.organization['timezone']} · {info.data.storage}
              </p>
            ) : null}
          </div>
        </div>
      ) : null}
      <Tabs defaultValue="users">
        <TabsList aria-label="Organization sections">
          <TabsTrigger value="users">Users ({users.data?.length ?? '…'})</TabsTrigger>
          <TabsTrigger value="teams">Teams ({teams.data?.length ?? '…'})</TabsTrigger>
          <TabsTrigger value="stages">Pipeline stages</TabsTrigger>
        </TabsList>
        <TabsContent value="users">
          {users.isError ? (
            <QueryError error={users.error} onRetry={() => void users.refetch()} />
          ) : (
            <DataTable
              label="Users"
              rows={users.data}
              loading={users.isPending}
              columns={[
                {
                  key: 'name',
                  header: 'Name',
                  cell: (u) => (
                    <span className="inline-flex items-center gap-2.5">
                      <Avatar name={u.full_name} />
                      <span>
                        <span className="block font-medium">{u.full_name}</span>
                        <span className="block text-xs text-muted-foreground">{u.email}</span>
                      </span>
                    </span>
                  ),
                },
                {
                  key: 'role',
                  header: 'Role',
                  cell: (u) => (
                    <Pill
                      tone={
                        u.role === 'org_admin'
                          ? 'violet'
                          : u.role === 'sales_manager'
                            ? 'blue'
                            : 'slate'
                      }
                    >
                      {ROLE_LABELS[u.role]}
                    </Pill>
                  ),
                },
                {
                  key: 'team',
                  header: 'Team',
                  cell: (u) => (u.team_id ? (teamName.get(u.team_id) ?? '—') : '—'),
                },
                {
                  key: 'status',
                  header: 'Status',
                  cell: (u) => u.status.charAt(0).toUpperCase() + u.status.slice(1),
                  className: 'hidden md:table-cell',
                },
                {
                  key: 'tz',
                  header: 'Time zone',
                  cell: (u) => u.timezone,
                  className: 'hidden lg:table-cell',
                },
              ]}
            />
          )}
        </TabsContent>
        <TabsContent value="teams">
          {teams.isError ? (
            <QueryError error={teams.error} onRetry={() => void teams.refetch()} />
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {(teams.data ?? []).map((team) => (
                <Card key={team.id}>
                  <CardHeader
                    title={team.name}
                    description={`Manager: ${team.manager.full_name} · created ${formatDate(team.created_at)}`}
                  />
                  <CardBody>
                    <ul className="space-y-2">
                      {(users.data ?? [])
                        .filter((u) => u.team_id === team.id)
                        .map((u) => (
                          <li key={u.id} className="flex items-center gap-2.5 text-sm">
                            <Avatar name={u.full_name} />
                            <span className="flex-1">{u.full_name}</span>
                            <span className="text-xs text-muted-foreground">
                              {ROLE_LABELS[u.role]}
                            </span>
                          </li>
                        ))}
                    </ul>
                  </CardBody>
                </Card>
              ))}
            </div>
          )}
        </TabsContent>
        <TabsContent value="stages">
          {stages.isError ? (
            <QueryError error={stages.error} onRetry={() => void stages.refetch()} />
          ) : (
            <DataTable
              label="Pipeline stages"
              rows={stages.data}
              loading={stages.isPending}
              columns={[
                {
                  key: 'position',
                  header: 'Order',
                  cell: (s) => s.position,
                  className: 'w-20 tabular-nums',
                },
                { key: 'name', header: 'Stage', cell: (s) => <StageBadge stage={s} /> },
                { key: 'type', header: 'Type', cell: (s) => STAGE_TYPE_LABELS[s.type] },
              ]}
            />
          )}
        </TabsContent>
      </Tabs>
    </PageContainer>
  )
}
