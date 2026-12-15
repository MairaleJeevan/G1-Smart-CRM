import { Pencil } from 'lucide-react'
import { useState } from 'react'
import { useNavigate, useParams } from 'react-router'

import { PageContainer } from '@/components/layout/PageContainer'
import { Button } from '@/components/ui/button'
import { Card, CardBody, CardHeader } from '@/components/ui/card'
import { ApiError } from '@/lib/api/errors'

import { QueryError } from '@/features/demo/components'

import { crmApi } from '../../api/client'
import { useTask } from '../../api/hooks'
import type { Task } from '../../api/schemas'
import { formatDateTime } from '../../format'
import {
  ArchivedBadge,
  OwnerCell,
  PriorityBadge,
  RecordLinkView,
  TaskStatusBadge,
} from '../../ui/badges'
import { DetailGrid, DetailHeader, DetailItem, DetailSkeleton } from '../../ui/detail'
import { ArchiveAction } from '../shared/RecordActions'
import { TaskToggle } from '../shared/RecordPanels'
import { TaskDialog } from './TaskDialog'

export function TaskDetailPage() {
  const { taskId = '' } = useParams()
  const task = useTask(taskId)

  if (task.isPending) return <DetailSkeleton label="Loading task…" />
  if (task.isError) {
    const notFound = task.error instanceof ApiError && task.error.status === 404
    return (
      <PageContainer>
        <QueryError
          error={task.error}
          onRetry={() => void task.refetch()}
          {...(notFound
            ? { title: 'Task not found', hint: 'It does not exist, or it is not visible to you.' }
            : {})}
        />
      </PageContainer>
    )
  }
  return <TaskDetail task={task.data} />
}

function TaskDetail({ task }: { readonly task: Task }) {
  const navigate = useNavigate()
  const [editing, setEditing] = useState(false)

  return (
    <PageContainer>
      <DetailHeader
        backTo="/tasks"
        backLabel="All tasks"
        title={task.title}
        badges={
          <>
            <TaskStatusBadge status={task.status} overdue={task.is_overdue} />
            <PriorityBadge priority={task.priority} />
            {task.archived ? <ArchivedBadge /> : null}
          </>
        }
        subtitle={`Due ${formatDateTime(task.due_at)}`}
        actions={
          <>
            <TaskToggle task={task} size="default" />
            {task.allowed_actions.includes('edit') ? (
              <Button
                variant="outline"
                onClick={() => {
                  setEditing(true)
                }}
              >
                <Pencil aria-hidden="true" />
                Edit
              </Button>
            ) : null}
            <ArchiveAction
              noun="task"
              label={task.title}
              allowedActions={task.allowed_actions}
              archive={() => crmApi.tasks.archive(task.id)}
              restore={() => crmApi.tasks.restore(task.id)}
              onArchived={() => void navigate('/tasks')}
            />
          </>
        }
      />
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader title="Task details" />
          <CardBody>
            <DetailGrid>
              <DetailItem label="Description" wide>
                {task.description}
              </DetailItem>
              <DetailItem label="Due">{formatDateTime(task.due_at)}</DetailItem>
              <DetailItem label="Related to">
                <RecordLinkView link={task.related} showType />
              </DetailItem>
              {task.completed_at ? (
                <DetailItem label="Completed">{formatDateTime(task.completed_at)}</DetailItem>
              ) : null}
            </DetailGrid>
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="Assignment" />
          <CardBody>
            <DetailGrid className="sm:grid-cols-1">
              <DetailItem label="Assignee">
                <OwnerCell owner={task.assignee} />
              </DetailItem>
              <DetailItem label="Created">
                {formatDateTime(task.created_at)} by {task.created_by.full_name}
              </DetailItem>
              <DetailItem label="Last updated">{formatDateTime(task.updated_at)}</DetailItem>
            </DetailGrid>
          </CardBody>
        </Card>
      </div>
      <TaskDialog open={editing} onOpenChange={setEditing} task={task} />
    </PageContainer>
  )
}
