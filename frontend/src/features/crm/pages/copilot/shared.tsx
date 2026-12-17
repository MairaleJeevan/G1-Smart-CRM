import { Loader2, Sparkles, X } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'

import { Button } from '@/components/ui/button'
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

function clock(seconds: number): string {
  return `${String(Math.floor(seconds / 60))}:${String(seconds % 60).padStart(2, '0')}`
}

interface AiWaitingProps {
  readonly label: string
  /** The model runs on the server's own computer, which is slower. */
  readonly local: boolean
  readonly onCancel: () => void
}

/** Shown while the AI works: the stage, the time since it appeared, what to expect, Cancel. */
export function AiWaiting({ label, local, onCancel }: AiWaitingProps) {
  const [seconds, setSeconds] = useState(0)
  useEffect(() => {
    const started = Date.now()
    const timer = setInterval(() => {
      setSeconds(Math.floor((Date.now() - started) / 1000))
    }, 1000)
    return () => {
      clearInterval(timer)
    }
  }, [])
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 rounded-lg border border-border bg-muted/30 px-4 py-3 text-left">
      <Loader2 aria-hidden="true" className="size-4 shrink-0 animate-spin text-primary" />
      <div className="min-w-0 flex-1 text-sm">
        <p className="text-foreground">
          <span role="status">{label}</span>{' '}
          {/* Not announced: a screen reader would read every second. */}
          <span
            role="timer"
            aria-live="off"
            aria-label="Elapsed time"
            className="font-medium tabular-nums"
          >
            {clock(seconds)}
          </span>
        </p>
        <p className="mt-0.5 text-xs text-muted-foreground">
          {local
            ? 'The AI model runs locally on this computer, so a response can take a minute or more. Please stay on this page.'
            : 'This can take up to a minute. Please stay on this page.'}
        </p>
      </div>
      <Button type="button" variant="outline" size="sm" onClick={onCancel}>
        <X aria-hidden="true" />
        Cancel
      </Button>
    </div>
  )
}

/** After cancelling a score or draft, which the server may still be finishing. */
export function CancelledNote() {
  return (
    <p role="status" className="text-sm text-muted-foreground">
      Cancelled. The server may need a moment to finish this request before it accepts another.
    </p>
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
