import type { SyntheticEvent } from 'react'
import { z } from 'zod'

import { Button } from '@/components/ui/button'
import { Dialog, DialogClose, DialogContent } from '@/components/ui/dialog'
import { Input, Select, Textarea } from '@/components/ui/input'

import { crmApi, type RelatedInput, type TaskInput } from '../../api/client'
import { useCrmMutation, useDemoInfo } from '../../api/hooks'
import {
  TASK_PRIORITIES,
  TASK_STATUSES,
  type RecordLink,
  type RelatedType,
  type Task,
} from '../../api/schemas'
import {
  RECORD_TYPE_LABELS,
  TASK_PRIORITY_LABELS,
  TASK_STATUS_LABELS,
  fromDateTimeInput,
  nullable,
  toDateTimeInput,
} from '../../format'
import { Field, FormGrid } from '../../ui/form'
import { CompanyPicker, ContactPicker, DealPicker, LeadPicker, UserPicker } from '../../ui/pickers'
import { useForm } from '../../ui/use-form'

const RELATED_TYPES: readonly RelatedType[] = ['lead', 'contact', 'customer', 'opportunity']

const schema = z.object({
  title: z.string().trim().min(1, 'Enter a title.').max(200, 'At most 200 characters.'),
  description: z.string().max(5000, 'At most 5,000 characters.'),
  due_at: z.string().min(1, 'Choose a due date and time.'),
  priority: z.enum(TASK_PRIORITIES),
  status: z.enum(TASK_STATUSES),
  assignee_id: z.string(),
  related_type: z.string(),
  related_id: z.string(),
})

interface TaskDialogProps {
  readonly open: boolean
  readonly onOpenChange: (open: boolean) => void
  /** The task to edit; omit to create one. */
  readonly task?: Task
  /** A fixed related record for a new task (from a record's page). */
  readonly related?: RelatedInput & { readonly label: string }
}

export function TaskDialog({ open, onOpenChange, task, related }: TaskDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {open ? (
        <TaskForm
          {...(task ? { task } : {})}
          {...(related ? { related } : {})}
          onDone={() => {
            onOpenChange(false)
          }}
        />
      ) : null}
    </Dialog>
  )
}

function defaultDue(): string {
  const due = new Date()
  due.setDate(due.getDate() + 1)
  due.setHours(10, 0, 0, 0)
  return toDateTimeInput(due)
}

function relatedOf(link: RecordLink | null): { type: string; id: string } {
  return link && link.type !== 'task' ? { type: link.type, id: link.id } : { type: '', id: '' }
}

function TaskForm({
  task,
  related,
  onDone,
}: {
  readonly task?: Task
  readonly related?: RelatedInput & { readonly label: string }
  readonly onDone: () => void
}) {
  const info = useDemoInfo()
  const form = useForm(() => {
    const current = relatedOf(task?.related ?? null)
    return {
      title: task?.title ?? '',
      description: task?.description ?? '',
      due_at: task ? toDateTimeInput(new Date(task.due_at)) : defaultDue(),
      priority: task?.priority ?? 'medium',
      status: task?.status ?? 'pending',
      assignee_id: task?.assignee.id ?? '',
      related_type: related?.type ?? current.type,
      related_id: related?.id ?? current.id,
    }
  })

  const save = useCrmMutation({
    mutationFn: (input: TaskInput) =>
      task
        ? crmApi.tasks.update(task.id, { ...input, expected_updated_at: task.updated_at })
        : crmApi.tasks.create(input),
    success: task ? 'Task updated' : 'Task created',
    onSuccess: onDone,
  })

  function submit(event: SyntheticEvent) {
    event.preventDefault()
    const values = form.validate(schema)
    if (!values) return
    if (values.related_type && !values.related_id) {
      form.setErrors({ related_id: 'Choose the related record, or set "Related to" to none.' })
      return
    }
    const assignee = values.assignee_id ? values.assignee_id : (info.data?.acting_user.id ?? null)
    save.mutate(
      {
        title: values.title,
        description: nullable(values.description),
        due_at: fromDateTimeInput(values.due_at),
        priority: values.priority,
        status: values.status,
        assignee_id: assignee,
        related: values.related_type
          ? { type: values.related_type as RelatedType, id: values.related_id }
          : null,
      },
      {
        onError: (error) => {
          form.serverErrors(error)
        },
      },
    )
  }

  const relatedType = form.values.related_type as RelatedType | ''
  const pickerProps = {
    value: form.values.related_id,
    onChange: (value: string) => {
      form.set('related_id', value)
    },
  }

  return (
    <DialogContent
      title={task ? 'Edit task' : 'New task'}
      description="Tasks are follow-ups with a due date, an assignee and an optional related record."
      footer={
        <>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button type="submit" form="task-form" disabled={save.isPending}>
            {save.isPending ? 'Saving…' : task ? 'Save changes' : 'Create task'}
          </Button>
        </>
      }
    >
      <form id="task-form" noValidate onSubmit={submit} className="space-y-4">
        <Field label="Title" required error={form.errors['title']}>
          {(props) => <Input {...props} {...form.text('title')} maxLength={200} />}
        </Field>
        <Field label="Description" error={form.errors['description']}>
          {(props) => <Textarea {...props} {...form.text('description')} rows={3} />}
        </Field>
        <FormGrid>
          <Field label="Due" required error={form.errors['due_at']}>
            {(props) => <Input {...props} type="datetime-local" {...form.text('due_at')} />}
          </Field>
          <Field label="Assignee" error={form.errors['assignee_id']} hint="Defaults to you.">
            {(props) => (
              <UserPicker
                {...props}
                purpose="task"
                emptyLabel="Me"
                value={form.values.assignee_id}
                onChange={(value) => {
                  form.set('assignee_id', value)
                }}
              />
            )}
          </Field>
          <Field label="Priority" error={form.errors['priority']}>
            {(props) => (
              <Select {...props} {...form.text('priority')}>
                {TASK_PRIORITIES.map((p) => (
                  <option key={p} value={p}>
                    {TASK_PRIORITY_LABELS[p]}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field label="Status" error={form.errors['status']}>
            {(props) => (
              <Select {...props} {...form.text('status')}>
                {TASK_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {TASK_STATUS_LABELS[s]}
                  </option>
                ))}
              </Select>
            )}
          </Field>
        </FormGrid>
        {related ? (
          <p className="rounded-md bg-muted px-3 py-2 text-sm text-muted-foreground">
            Related to {RECORD_TYPE_LABELS[related.type].toLowerCase()}{' '}
            <span className="font-medium text-foreground">{related.label}</span>
          </p>
        ) : (
          <FormGrid>
            <Field label="Related to" error={form.errors['related.type']}>
              {(props) => (
                <Select
                  {...props}
                  value={form.values.related_type}
                  onChange={(event) => {
                    form.setValues((v) => ({
                      ...v,
                      related_type: event.target.value,
                      related_id: '',
                    }))
                  }}
                >
                  <option value="">None</option>
                  {RELATED_TYPES.map((type) => (
                    <option key={type} value={type}>
                      {RECORD_TYPE_LABELS[type]}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            {relatedType ? (
              <Field
                label={RECORD_TYPE_LABELS[relatedType]}
                required
                error={
                  form.errors['related_id'] ?? form.errors['related.id'] ?? form.errors['related']
                }
              >
                {(props) =>
                  relatedType === 'lead' ? (
                    <LeadPicker {...props} {...pickerProps} />
                  ) : relatedType === 'contact' ? (
                    <ContactPicker {...props} {...pickerProps} />
                  ) : relatedType === 'customer' ? (
                    <CompanyPicker {...props} {...pickerProps} />
                  ) : (
                    <DealPicker {...props} {...pickerProps} />
                  )
                }
              </Field>
            ) : null}
          </FormGrid>
        )}
      </form>
    </DialogContent>
  )
}
