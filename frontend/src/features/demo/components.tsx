import { FlaskConical, RotateCw, ServerCrash } from 'lucide-react'
import type { ReactNode } from 'react'

import { StatusPanel } from '@/components/feedback/StatusPanel'
import { Button } from '@/components/ui/button'
import { env } from '@/config/env'
import { ApiError, CLIENT_ERROR_CODES } from '@/lib/api/errors'
import { cn } from '@/lib/utils'

/** Shown on every page: this is a demo, not a production system. */
export function DemoBanner() {
  return (
    <div
      role="note"
      aria-label="Demo mode"
      className="border-b border-amber-200 bg-amber-50 px-4 py-2.5 text-amber-900 sm:px-6 lg:px-10"
    >
      <p className="mx-auto flex max-w-7xl items-start gap-2.5 text-sm leading-relaxed">
        <FlaskConical aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
        <span>
          <strong className="font-semibold">Demo Mode.</strong> Fictional sample data, held in the
          backend&rsquo;s memory and reset when it restarts. There is no sign-in. Not
          production-ready.
        </span>
      </p>
    </div>
  )
}

function errorText(error: unknown): { readonly title: string; readonly hint: string } {
  if (error instanceof ApiError && env.authMode === 'session') {
    if (error.code === CLIENT_ERROR_CODES.network) {
      return {
        title: 'The server could not be reached',
        hint: 'Check your connection and try again.',
      }
    }
    if (error.status === 403) {
      return {
        title: 'You do not have access to this',
        hint: 'Your role does not allow it. Ask your organization admin if you need access.',
      }
    }
    if (error.status === 404) {
      return { title: 'Not found', hint: 'It does not exist, or it is not visible to you.' }
    }
    return { title: 'Something went wrong', hint: 'The data could not be loaded. Try again.' }
  }
  if (error instanceof ApiError) {
    if (error.code === CLIENT_ERROR_CODES.network) {
      return {
        title: 'The demo backend could not be reached',
        hint: 'Check that the backend is running with G1CRM_DEMO_MODE=true on the address the dev server proxies to.',
      }
    }
    if (error.code === CLIENT_ERROR_CODES.unexpectedResponse && error.status >= 500) {
      return {
        title: 'The demo backend is not available',
        hint: 'The dev server could not get an answer from the backend. Check that it is running.',
      }
    }
    if (error.status === 404) {
      return {
        title: 'The demo endpoints were not found',
        hint: 'The backend only serves /demo/api/v1 when it runs with G1CRM_DEMO_MODE=true.',
      }
    }
  }
  return {
    title: 'Something went wrong',
    hint: 'The data could not be loaded. Try again.',
  }
}

interface QueryErrorProps {
  readonly error: unknown
  readonly onRetry: () => void
  /** Overrides the default title and hint, for example for a lead that does not exist. */
  readonly title?: string
  readonly hint?: string
}

/** Error state for a failed request: a plain message, a retry and the reference ID (UI-03). */
export function QueryError({ error, onRetry, title, hint }: QueryErrorProps) {
  const text = errorText(error)
  const referenceId = error instanceof ApiError ? error.referenceId : null
  return (
    <StatusPanel icon={ServerCrash} tone="danger" title={title ?? text.title}>
      <p>{hint ?? text.hint}</p>
      {referenceId ? (
        <p className="mt-3">
          Reference ID: <span className="font-mono text-foreground">{referenceId}</span>
        </p>
      ) : null}
      <Button variant="outline" className="mt-6" onClick={onRetry}>
        <RotateCw aria-hidden="true" />
        Try again
      </Button>
    </StatusPanel>
  )
}

export function Skeleton({ className }: { readonly className?: string }) {
  return <div aria-hidden="true" className={cn('animate-pulse rounded-md bg-muted', className)} />
}

/** Announces a loading region to assistive technology while skeletons are shown. */
export function LoadingRegion({
  label,
  children,
}: {
  readonly label: string
  readonly children: ReactNode
}) {
  return (
    <div role="status" aria-live="polite" aria-busy="true">
      <span className="sr-only">{label}</span>
      {children}
    </div>
  )
}
