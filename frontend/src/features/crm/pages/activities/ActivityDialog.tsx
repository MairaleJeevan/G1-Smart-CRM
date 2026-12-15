import type { SyntheticEvent } from 'react'
import { z } from 'zod'

import { Button } from '@/components/ui/button'
import { Dialog, DialogClose, DialogContent } from '@/components/ui/dialog'
import { Input, Select, Textarea } from '@/components/ui/input'

import { crmApi, type ActivityInput, type RelatedInput } from '../../api/client'
import { useCrmMutation } from '../../api/hooks'
import {
  ACTIVITY_TYPES,
  TASK_PRIORITIES,
  type Activity,
  type ActivityType,
  type RelatedType,
} from '../../api/schemas'
import {
  ACTIVITY_TYPE_LABELS,
  RECORD_TYPE_LABELS,
  TASK_PRIORITY_LABELS,
  fromDateTimeInput,
  nullable,
  toDateTimeInput,
} from '../../format'
import { Field, FormGrid, FormSection } from '../../ui/form'
import { RelatedFields, UserPicker } from '../../ui/pickers'
import { useForm } from '../../ui/use-form'

const TIMED: readonly ActivityType[] = ['call', 'meeting']

const schema = z
  .object({
    type: z.enum(ACTIVITY_TYPES),
    subject: z.string().trim().min(1, 'Enter a subject.').max(200, 'At most 200 characters.'),
    body: z.string().max(10000, 'At most 10,000 characters.'),
    occurred_at: z.string().min(1, 'Choose when it happened.'),
    duration_minutes: z
      .string()
      .regex(/^\d*$/, 'Enter whole minutes.')
      .refine((v) => v === '' || Number(v) <= 1440, 'At most 1,440 minutes (one day).'),
    follow_up: z.boolean(),
    follow_up_title: z.string(),
    follow_up_due: z.string(),
    follow_up_priority: z.enum(TASK_PRIORITIES),
    follow_up_assignee: z.string(),
    related_type: z.string(),
    related_id: z.string(),
  })
  .superRefine((v, ctx) => {
    if (!v.related_type) {
      ctx.addIssue({
        code: 'custom',
        path: ['related_type'],
        message: 'Choose what the activity is about.',
      })
    } else if (!v.related_id) {
      ctx.addIssue({ code: 'custom', path: ['related_id'], message: 'Choose the record.' })
    }
    if (new Date(v.occurred_at).getTime() > Date.now() + 60_000) {
      ctx.addIssue({
        code: 'custom',
        path: ['occurred_at'],
        message: 'An activity cannot be in the future.',
      })
    }
    if (v.follow_up && !v.follow_up_title.trim()) {
      ctx.addIssue({
        code: 'custom',
        path: ['follow_up_title'],
        message: 'Enter a title for the follow-up task.',
      })
    }
    if (v.follow_up && !v.follow_up_due) {
      ctx.addIssue({ code: 'custom', path: ['follow_up_due'], message: 'Choose a due date.' })
    }
  })

interface ActivityDialogProps {
  readonly open: boolean
  readonly onOpenChange: (open: boolean) => void
  /** The record it belongs to; omit to choose it in the form. */
  readonly related?: RelatedInput & { readonly label: string }
  /** The activity to edit; omit to log a new one. */
  readonly activity?: Activity
  readonly defaultType?: ActivityType
}

export function ActivityDialog({
  open,
  onOpenChange,
  related,
  activity,
  defaultType = 'call',
}: ActivityDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      {open ? (
        <ActivityForm
          defaultType={defaultType}
          {...(related ? { related } : {})}
          {...(activity ? { activity } : {})}
          onDone={() => {
            onOpenChange(false)
          }}
        />
      ) : null}
    </Dialog>
  )
}

function inDays(days: number, hour: number): string {
  const date = new Date()
  date.setDate(date.getDate() + days)
  date.setHours(hour, 0, 0, 0)
  return toDateTimeInput(date)
}

function ActivityForm({
  related,
  activity,
  defaultType,
  onDone,
}: {
  readonly defaultType: ActivityType
  readonly related?: RelatedInput & { readonly label: string }
  readonly activity?: Activity
  readonly onDone: () => void
}) {
  const form = useForm(() => ({
    type: activity?.type ?? defaultType,
    subject: activity?.subject ?? '',
    body: activity?.body ?? '',
    occurred_at: toDateTimeInput(activity ? new Date(activity.occurred_at) : new Date()),
    duration_minutes: activity?.duration_minutes?.toString() ?? '',
    follow_up: false,
    follow_up_title: '',
    follow_up_due: inDays(2, 10),
    follow_up_priority: 'medium',
    follow_up_assignee: '',
    // An edit never moves the activity: the API keeps its record.
    related_type: related?.type ?? activity?.related.type ?? '',
    related_id: related?.id ?? activity?.related.id ?? '',
  }))

  const save = useCrmMutation({
    mutationFn: (input: ActivityInput): Promise<unknown> =>
      activity
        ? crmApi.activities.update(activity.id, {
            type: input.type,
            subject: input.subject,
            body: input.body ?? null,
            occurred_at: input.occurred_at ?? null,
            duration_minutes: input.duration_minutes ?? null,
            expected_updated_at: activity.updated_at,
          })
        : crmApi.activities.log(input),
    success: activity ? 'Activity updated' : 'Activity logged',
    onSuccess: onDone,
  })

  function submit(event: SyntheticEvent) {
    event.preventDefault()
    const v = form.validate(schema)
    if (!v) return
    const timed = TIMED.includes(v.type)
    save.mutate(
      {
        type: v.type,
        subject: v.subject,
        body: nullable(v.body),
        occurred_at: fromDateTimeInput(v.occurred_at),
        duration_minutes: timed && v.duration_minutes ? Number(v.duration_minutes) : null,
        related: { type: v.related_type as RelatedType, id: v.related_id },
        follow_up_task: v.follow_up
          ? {
              title: v.follow_up_title.trim(),
              due_at: fromDateTimeInput(v.follow_up_due),
              priority: v.follow_up_priority,
              assignee_id: v.follow_up_assignee || null,
            }
          : null,
      },
      {
        onError: (error) => {
          form.serverErrors(error)
        },
      },
    )
  }

  const timed = TIMED.includes(form.values.type as ActivityType)
  const record = related ?? activity?.related

  return (
    <DialogContent
      title={activity ? 'Edit activity' : 'Log activity'}
      description={
        record
          ? `On ${RECORD_TYPE_LABELS[record.type].toLowerCase()} ${record.label}`
          : 'A call, meeting, email or note on a lead, contact, company or deal.'
      }
      footer={
        <>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button type="submit" form="activity-form" disabled={save.isPending}>
            {save.isPending ? 'Saving…' : activity ? 'Save changes' : 'Log activity'}
          </Button>
        </>
      }
    >
      <form id="activity-form" noValidate onSubmit={submit} className="space-y-5">
        {record ? null : (
          <RelatedFields
            required
            type={form.values.related_type as RelatedType | ''}
            id={form.values.related_id}
            errors={form.errors}
            onChange={(related_type, related_id) => {
              form.setValues((v) => ({ ...v, related_type, related_id }))
            }}
          />
        )}
        <FormGrid>
          <Field label="Type" required error={form.errors['type']}>
            {(props) => (
              <Select {...props} {...form.text('type')}>
                {ACTIVITY_TYPES.map((type) => (
                  <option key={type} value={type}>
                    {ACTIVITY_TYPE_LABELS[type]}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <Field label="When" required error={form.errors['occurred_at']}>
            {(props) => <Input {...props} type="datetime-local" {...form.text('occurred_at')} />}
          </Field>
        </FormGrid>
        <Field label="Subject" required error={form.errors['subject']}>
          {(props) => <Input {...props} {...form.text('subject')} maxLength={200} />}
        </Field>
        <Field label="Notes" error={form.errors['body']}>
          {(props) => <Textarea {...props} {...form.text('body')} rows={4} />}
        </Field>
        {timed ? (
          <Field label="Duration (minutes)" error={form.errors['duration_minutes']}>
            {(props) => (
              <Input
                {...props}
                inputMode="numeric"
                {...form.text('duration_minutes')}
                className="sm:w-40"
              />
            )}
          </Field>
        ) : null}
        {activity ? null : (
          <FormSection title="Follow-up">
            <label className="flex items-center gap-2 text-sm text-foreground">
              <input
                type="checkbox"
                checked={form.values.follow_up}
                onChange={(event) => {
                  form.set('follow_up', event.target.checked)
                }}
                className="size-4 rounded border-input accent-primary"
              />
              Create a follow-up task
            </label>
            {form.values.follow_up ? (
              <div className="space-y-4 rounded-lg border border-border p-4">
                <Field
                  label="Task title"
                  required
                  error={form.errors['follow_up_title'] ?? form.errors['follow_up_task.title']}
                >
                  {(props) => (
                    <Input {...props} {...form.text('follow_up_title')} maxLength={200} />
                  )}
                </Field>
                <FormGrid>
                  <Field
                    label="Due"
                    required
                    error={form.errors['follow_up_due'] ?? form.errors['follow_up_task.due_at']}
                  >
                    {(props) => (
                      <Input {...props} type="datetime-local" {...form.text('follow_up_due')} />
                    )}
                  </Field>
                  <Field label="Priority">
                    {(props) => (
                      <Select {...props} {...form.text('follow_up_priority')}>
                        {TASK_PRIORITIES.map((p) => (
                          <option key={p} value={p}>
                            {TASK_PRIORITY_LABELS[p]}
                          </option>
                        ))}
                      </Select>
                    )}
                  </Field>
                  <Field label="Assignee" hint="Defaults to you.">
                    {(props) => (
                      <UserPicker
                        {...props}
                        purpose="task"
                        emptyLabel="Me"
                        value={form.values.follow_up_assignee}
                        onChange={(value) => {
                          form.set('follow_up_assignee', value)
                        }}
                      />
                    )}
                  </Field>
                </FormGrid>
              </div>
            ) : null}
          </FormSection>
        )}
      </form>
    </DialogContent>
  )
}
