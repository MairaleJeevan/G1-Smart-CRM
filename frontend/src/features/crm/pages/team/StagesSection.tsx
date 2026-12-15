import { ArrowDown, ArrowUp, Pencil, Plus, Trash2 } from 'lucide-react'
import { useState, type SyntheticEvent } from 'react'
import { z } from 'zod'

import { Button } from '@/components/ui/button'
import { Dialog, DialogClose, DialogContent } from '@/components/ui/dialog'
import { Input, Select } from '@/components/ui/input'

import { QueryError } from '@/features/demo/components'
import { orgApi } from '@/features/org/api'
import { useCanAdminister } from '@/features/org/hooks'

import { useCrmMutation, usePipeline, useStages } from '../../api/hooks'
import type { Stage } from '../../api/schemas'
import { STAGE_TYPE_LABELS } from '../../format'
import { StageBadge } from '../../ui/badges'
import { Field } from '../../ui/form'
import { DataTable, type Column } from '../../ui/list'
import { useForm } from '../../ui/use-form'

type StageDialog =
  | { readonly kind: 'name'; readonly stage?: Stage }
  | { readonly kind: 'remove'; readonly stage: Stage }

/** Pipeline stages in order (STG-API-01 to 05, OPP-01 to 03). */
export function StagesSection() {
  const administer = useCanAdminister()
  const stages = useStages()
  const [dialog, setDialog] = useState<StageDialog | null>(null)
  const all = stages.data ?? []
  const close = () => {
    setDialog(null)
  }

  const columns: readonly Column<Stage>[] = [
    { key: 'position', header: 'Order', cell: (s) => s.position, className: 'w-20 tabular-nums' },
    { key: 'name', header: 'Stage', cell: (s) => <StageBadge stage={s} /> },
    { key: 'type', header: 'Type', cell: (s) => STAGE_TYPE_LABELS[s.type] },
    ...(administer
      ? [
          {
            key: 'actions',
            header: 'Actions',
            className: 'text-right',
            cell: (s: Stage) => <StageActions stage={s} all={all} onOpen={setDialog} />,
          },
        ]
      : []),
  ]

  if (stages.isError)
    return <QueryError error={stages.error} onRetry={() => void stages.refetch()} />
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted-foreground">
          Deals move through these stages. Won and Lost close a deal and cannot be removed.
        </p>
        {administer ? (
          <Button
            onClick={() => {
              setDialog({ kind: 'name' })
            }}
          >
            <Plus aria-hidden="true" />
            Add stage
          </Button>
        ) : null}
      </div>
      <DataTable
        label="Pipeline stages"
        rows={stages.data}
        loading={stages.isPending}
        columns={columns}
      />
      <Dialog
        open={dialog !== null}
        onOpenChange={(open) => {
          if (!open) close()
        }}
      >
        {dialog?.kind === 'name' ? (
          <StageNameForm {...(dialog.stage ? { stage: dialog.stage } : {})} onDone={close} />
        ) : dialog ? (
          <RemoveStageForm
            stage={dialog.stage}
            targets={all.filter((s) => s.type === 'open' && s.id !== dialog.stage.id)}
            onDone={close}
          />
        ) : null}
      </Dialog>
    </>
  )
}

/** Open stages can be moved among themselves, renamed and removed; Won and Lost renamed. */
function StageActions({
  stage,
  all,
  onOpen,
}: {
  readonly stage: Stage
  readonly all: readonly Stage[]
  readonly onOpen: (dialog: StageDialog) => void
}) {
  const at = all.findIndex((s) => s.id === stage.id)
  const reorder = useCrmMutation({
    mutationFn: (to: number) => {
      // STG-API-04 wants every stage of the organization, in the new order.
      const ids = all.filter((s) => s.id !== stage.id).map((s) => s.id)
      ids.splice(to, 0, stage.id)
      return orgApi.reorderStages(ids)
    },
    success: 'Stage order saved',
  })
  const open = stage.type === 'open'
  return (
    <span className="inline-flex gap-1">
      {open ? (
        <>
          <Button
            variant="ghost"
            size="xs"
            aria-label={`Move ${stage.name} earlier`}
            disabled={reorder.isPending || all[at - 1]?.type !== 'open'}
            onClick={() => {
              reorder.mutate(at - 1)
            }}
          >
            <ArrowUp aria-hidden="true" />
          </Button>
          <Button
            variant="ghost"
            size="xs"
            aria-label={`Move ${stage.name} later`}
            disabled={reorder.isPending || all[at + 1]?.type !== 'open'}
            onClick={() => {
              reorder.mutate(at + 1)
            }}
          >
            <ArrowDown aria-hidden="true" />
          </Button>
        </>
      ) : null}
      <Button
        variant="ghost"
        size="xs"
        aria-label={`Rename ${stage.name}`}
        onClick={() => {
          onOpen({ kind: 'name', stage })
        }}
      >
        <Pencil aria-hidden="true" />
        Rename
      </Button>
      {open ? (
        <Button
          variant="ghost"
          size="xs"
          className="text-destructive hover:text-destructive"
          aria-label={`Remove ${stage.name}`}
          onClick={() => {
            onOpen({ kind: 'remove', stage })
          }}
        >
          <Trash2 aria-hidden="true" />
          Remove
        </Button>
      ) : null}
    </span>
  )
}

const nameSchema = z.object({
  name: z.string().trim().min(1, 'Enter a name.').max(40, 'At most 40 characters.'),
})

function StageNameForm({ stage, onDone }: { readonly stage?: Stage; readonly onDone: () => void }) {
  const form = useForm({ name: stage?.name ?? '' })
  const save = useCrmMutation({
    mutationFn: ({ name }: { name: string }) =>
      stage
        ? orgApi.renameStage(stage.id, { name, expected_updated_at: stage.updated_at })
        : orgApi.addStage({ name }),
    success: stage ? 'Stage renamed' : 'Stage added',
    onSuccess: onDone,
  })
  function submit(event: SyntheticEvent) {
    event.preventDefault()
    const v = form.validate(nameSchema)
    if (!v) return
    save.mutate(v, {
      onError: (error) => {
        form.serverErrors(error)
      },
    })
  }
  return (
    <DialogContent
      size="sm"
      title={stage ? `Rename ${stage.name}` : 'Add stage'}
      description={
        stage
          ? 'Deals in this stage keep their place.'
          : 'New stages are open and placed before Won.'
      }
      footer={
        <>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button type="submit" form="stage-form" disabled={save.isPending}>
            {save.isPending ? 'Saving…' : stage ? 'Rename' : 'Add stage'}
          </Button>
        </>
      }
    >
      <form id="stage-form" noValidate onSubmit={submit}>
        <Field label="Stage name" required error={form.errors['name']}>
          {(p) => <Input {...p} maxLength={40} {...form.text('name')} />}
        </Field>
      </form>
    </DialogContent>
  )
}

function RemoveStageForm({
  stage,
  targets,
  onDone,
}: {
  readonly stage: Stage
  readonly targets: readonly Stage[]
  readonly onDone: () => void
}) {
  const pipeline = usePipeline({})
  const count = pipeline.data?.columns.find((c) => c.stage.id === stage.id)?.count
  const [target, setTarget] = useState('')
  const [error, setError] = useState<string | undefined>()
  const remove = useCrmMutation({
    mutationFn: () => orgApi.removeStage(stage.id, target || null),
    success: 'Stage removed',
    onSuccess: onDone,
  })
  function submit(event: SyntheticEvent) {
    event.preventDefault()
    if (count && !target) {
      setError('Choose where its deals go.')
      return
    }
    remove.mutate(undefined)
  }
  return (
    <DialogContent
      size="sm"
      title={`Remove ${stage.name}?`}
      description="Its deals move to the stage you choose, and each move is recorded in their history."
      footer={
        <>
          <DialogClose asChild>
            <Button variant="outline">Cancel</Button>
          </DialogClose>
          <Button
            type="submit"
            form="remove-stage-form"
            variant="destructive"
            disabled={remove.isPending}
          >
            {remove.isPending ? 'Removing…' : 'Remove stage'}
          </Button>
        </>
      }
    >
      <form id="remove-stage-form" noValidate onSubmit={submit}>
        <Field
          label="Move its deals to"
          required={Boolean(count)}
          error={error}
          hint={
            count === undefined
              ? 'Needed if the stage holds any deal, archived ones included.'
              : `${String(count)} active deals are in this stage. Archived deals count too.`
          }
        >
          {(p) => (
            <Select
              {...p}
              value={target}
              onChange={(event) => {
                setTarget(event.target.value)
                setError(undefined)
              }}
            >
              <option value="">Choose a stage</option>
              {targets.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </Select>
          )}
        </Field>
      </form>
    </DialogContent>
  )
}
