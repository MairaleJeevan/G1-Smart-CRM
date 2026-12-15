import { Pencil } from 'lucide-react'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'

import { PageContainer } from '@/components/layout/PageContainer'
import { Button } from '@/components/ui/button'
import { Card, CardBody, CardHeader } from '@/components/ui/card'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { ApiError } from '@/lib/api/errors'

import { QueryError } from '@/features/demo/components'
import { useCanAdminister, useMember } from '@/features/org/hooks'
import { ROLE_TONES } from '@/features/org/labels'
import { memberSchema } from '@/features/org/schemas'

import { MAX_PAGE_SIZE } from '../../api/client'
import { useLeads, useTasks, useTeams } from '../../api/hooks'
import type { UserView } from '../../api/schemas'
import { ROLE_LABELS, formatDate, formatDateTime, fullName } from '../../format'
import { LeadStatusBadge, Pill, PriorityBadge, TaskStatusBadge } from '../../ui/badges'
import { DetailGrid, DetailHeader, DetailItem, DetailSkeleton } from '../../ui/detail'
import { DataTable, EmptyState } from '../../ui/list'
import { RelatedDeals } from '../shared/RelatedDeals'
import { InvitationActions } from './InvitationActions'
import { MemberAccess } from './MemberAccess'
import { MemberDialog } from './MemberDialog'
import { UserStatus } from './MembersSection'

/** One member: details, the records they own, and the admin actions (LLD 3.8.4). */
export function MemberPage() {
  const { userId = '' } = useParams()
  const member = useMember(userId)

  if (member.data) return <MemberDetail user={member.data} />
  if (member.isPending) return <DetailSkeleton label="Loading member…" />
  const notFound = member.error instanceof ApiError && member.error.status === 404
  return (
    <PageContainer>
      <QueryError
        error={member.error}
        onRetry={() => void member.refetch()}
        {...(notFound
          ? { title: 'Member not found', hint: 'They do not exist, or are not visible to you.' }
          : {})}
      />
    </PageContainer>
  )
}

function MemberDetail({ user }: { readonly user: UserView }) {
  const navigate = useNavigate()
  const administer = useCanAdminister()
  const teams = useTeams()
  const [editing, setEditing] = useState(false)
  const team = teams.data?.find((t) => t.id === user.team_id)
  // Changes need the full view with its version; only an Org Admin gets that.
  const parsed = memberSchema.safeParse(user)
  const member = administer && parsed.success ? parsed.data : null
  const ownsRecords = user.role !== 'viewer' && user.status !== 'invited'

  return (
    <PageContainer>
      <DetailHeader
        backTo="/team"
        backLabel="All members"
        title={user.full_name}
        badges={
          <>
            <Pill tone={ROLE_TONES[user.role]}>{ROLE_LABELS[user.role]}</Pill>
            {user.status ? <UserStatus status={user.status} /> : null}
          </>
        }
        subtitle={user.email}
        actions={
          member ? (
            member.status === 'invited' ? (
              <InvitationActions user={member} onCancelled={() => void navigate('/team')} />
            ) : (
              <Button
                variant="outline"
                onClick={() => {
                  setEditing(true)
                }}
              >
                <Pencil aria-hidden="true" />
                Edit
              </Button>
            )
          ) : undefined
        }
      />
      <div className="space-y-6">
        <Card>
          <CardHeader title="Details" />
          <CardBody>
            <DetailGrid className="lg:grid-cols-4">
              <DetailItem label="Role">{ROLE_LABELS[user.role]}</DetailItem>
              <DetailItem label="Team">{team?.name}</DetailItem>
              <DetailItem label="Time zone">{user.timezone}</DetailItem>
              <DetailItem label="Added">
                {user.created_at ? formatDate(user.created_at) : null}
              </DetailItem>
              {user.invited_by ? (
                <DetailItem label="Invited by">{user.invited_by.full_name}</DetailItem>
              ) : null}
              {user.activated_at ? (
                <DetailItem label="Joined">{formatDate(user.activated_at)}</DetailItem>
              ) : null}
            </DetailGrid>
          </CardBody>
        </Card>
        {member && member.status !== 'invited' ? <MemberAccess member={member} /> : null}
        {ownsRecords ? (
          <Tabs defaultValue="leads">
            <TabsList aria-label="Records of this member">
              <TabsTrigger value="leads">Leads</TabsTrigger>
              <TabsTrigger value="deals">Open deals</TabsTrigger>
              <TabsTrigger value="tasks">Open tasks</TabsTrigger>
            </TabsList>
            <TabsContent value="leads">
              <MemberLeads userId={user.id} name={user.full_name} />
            </TabsContent>
            <TabsContent value="deals">
              <RelatedDeals
                filter={{ owner_id: user.id, stage_type: 'open' }}
                label={`Open deals of ${user.full_name}`}
                empty="No open deals"
              />
            </TabsContent>
            <TabsContent value="tasks">
              <MemberTasks userId={user.id} name={user.full_name} />
            </TabsContent>
          </Tabs>
        ) : null}
      </div>
      {member && editing ? (
        <MemberDialog
          member={member}
          onClose={() => {
            setEditing(false)
          }}
        />
      ) : null}
    </PageContainer>
  )
}

function MemberLeads({ userId, name }: { readonly userId: string; readonly name: string }) {
  const leads = useLeads({ owner_id: userId, sort: '-created_at', page_size: MAX_PAGE_SIZE })
  if (leads.isError) return <QueryError error={leads.error} onRetry={() => void leads.refetch()} />
  return (
    <DataTable
      label={`Leads of ${name}`}
      rows={leads.data?.data}
      loading={leads.isPending}
      rowHref={(l) => `/leads/${l.id}`}
      empty={<EmptyState title="No leads" />}
      columns={[
        {
          key: 'name',
          header: 'Name',
          cell: (l) => <span className="font-medium">{fullName(l)}</span>,
        },
        { key: 'company', header: 'Company', cell: (l) => l.company_name ?? '—' },
        { key: 'status', header: 'Status', cell: (l) => <LeadStatusBadge status={l.status} /> },
        {
          key: 'created',
          header: 'Created',
          cell: (l) => formatDate(l.created_at),
          className: 'hidden md:table-cell',
        },
      ]}
    />
  )
}

function MemberTasks({ userId, name }: { readonly userId: string; readonly name: string }) {
  const tasks = useTasks({
    assignee_id: userId,
    status: ['pending', 'in_progress'],
    sort: 'due_at',
    page_size: MAX_PAGE_SIZE,
  })
  if (tasks.isError) return <QueryError error={tasks.error} onRetry={() => void tasks.refetch()} />
  return (
    <DataTable
      label={`Open tasks of ${name}`}
      rows={tasks.data?.data}
      loading={tasks.isPending}
      rowHref={(t) => `/tasks/${t.id}`}
      empty={<EmptyState title="No open tasks" />}
      columns={[
        {
          key: 'title',
          header: 'Task',
          cell: (t) => <span className="font-medium">{t.title}</span>,
        },
        { key: 'due', header: 'Due', cell: (t) => formatDateTime(t.due_at) },
        {
          key: 'status',
          header: 'Status',
          cell: (t) => <TaskStatusBadge status={t.status} overdue={t.is_overdue} />,
        },
        {
          key: 'priority',
          header: 'Priority',
          cell: (t) => <PriorityBadge priority={t.priority} />,
          className: 'hidden md:table-cell',
        },
      ]}
    />
  )
}
