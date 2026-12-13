import { Sparkles } from 'lucide-react'
import type { ReactNode } from 'react'

import { ApiError } from '@/lib/api/errors'

import { aiErrorMessage } from '../../api/ai-hooks'
import { Pill } from '../../ui/badges'
import { FormAlert } from '../../ui/form'

/** Every AI output is labelled as AI generated (AI-C7). */
export function AiGeneratedLabel({ model }: { readonly model?: string }) {
  return (
    <Pill tone="violet">
      <Sparkles aria-hidden="true" className="size-3" />
      AI generated{model ? ` · ${model}` : ''}
    </Pill>
  )
}

/** A failed AI request: the server's message and its reference ID (UI-03). */
export function AiErrorAlert({ error }: { readonly error: unknown }) {
  const referenceId = error instanceof ApiError ? error.referenceId : null
  return (
    <FormAlert>
      <p>{aiErrorMessage(error)}</p>
      {referenceId ? (
        <p className="mt-1 text-xs">
          Reference ID: <span className="font-mono">{referenceId}</span>
        </p>
      ) : null}
    </FormAlert>
  )
}

export function Bullets({
  title,
  items,
  empty,
}: {
  readonly title: string
  readonly items: readonly string[]
  readonly empty: string
}) {
  return (
    <div>
      <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
        {title}
      </h3>
      {items.length ? (
        <ul className="mt-2 ml-5 list-disc space-y-1 text-sm text-foreground">
          {items.map((item, index) => (
            <li key={index}>{item}</li>
          ))}
        </ul>
      ) : (
        <p className="mt-2 text-sm text-muted-foreground">{empty}</p>
      )}
    </div>
  )
}

export function Hint({ children }: { readonly children: ReactNode }) {
  return <p className="text-xs leading-relaxed text-muted-foreground">{children}</p>
}
