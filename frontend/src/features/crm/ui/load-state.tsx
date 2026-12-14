import { CircleAlert, RotateCw } from 'lucide-react'

import type { OptionsQuery } from './options'

/**
 * Says that the choices of a select could not be loaded, with a retry. The select stays
 * usable (its empty choice is still valid); the failure is never shown as "no options".
 * `id` is referenced by the select's `aria-describedby`.
 */
export function OptionsLoadError({
  id,
  what,
  query,
}: {
  readonly id: string
  readonly what: string
  readonly query: OptionsQuery
}) {
  return (
    <p
      id={id}
      role="alert"
      className="flex flex-wrap items-center gap-x-1.5 gap-y-0.5 text-xs font-medium text-destructive"
    >
      <CircleAlert aria-hidden="true" className="size-3.5 shrink-0" />
      <span>Could not load {what}.</span>
      <button
        type="button"
        onClick={() => {
          void query.refetch()
        }}
        className="inline-flex items-center gap-1 rounded-sm underline underline-offset-2 hover:no-underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
      >
        <RotateCw aria-hidden="true" className="size-3" />
        Retry
      </button>
    </p>
  )
}
