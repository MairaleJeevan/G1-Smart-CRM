import { FlaskConical, RotateCw, ServerCrash } from 'lucide-react'
import type { ReactNode } from 'react'

import { StatusPanel } from '@/components/feedback/StatusPanel'
import { Button } from '@/components/ui/button'
import { ApiError, CLIENT_ERROR_CODES } from '@/lib/api/errors'
import { cn } from '@/lib/utils'

import type { LeadStatus } from './api'
import { STATUS_LABELS } from './labels'

/*
 * Status badges always show the status name: colour is never the only cue (UI-07).
 * Each pair (Tailwind *-50 background, *-800 text) is above 7:1 contrast.
 */
const STATUS_STYLES: Readonly<Record<LeadStatus, string>> = {
  new: 'bg-blue-50 text-blue-800 ring-blue-200',
  contacted: 'bg-violet-50 text-violet-800 ring-violet-200',
  qualified: 'bg-amber-50 text-amber-800 ring-amber-200',
  unqualified: 'bg-slate-100 text-slate-700 ring-slate-200',
  lost: 'bg-red-50 text-red-800 ring-red-200',
  converted: 'bg-emerald-50 text-emerald-800 ring-emerald-200',
}

export function StatusBadge({ status }: { readonly status: LeadStatus }) {
  return (
    <span
      className={cn(
        'inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset',
        STATUS_STYLES[status],
      )}
    >
      {STATUS_LABELS[status]}
    </span>
  )
}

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
