import { ArrowLeft } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { PageContainer } from '@/components/layout/PageContainer'
import { cn } from '@/lib/utils'

import { Skeleton } from '@/features/demo/components'

/** Record page header: back link, title, badges, a subtitle and the record actions. */
export function DetailHeader({
  backTo,
  backLabel,
  title,
  badges,
  subtitle,
  actions,
}: {
  readonly backTo: string
  readonly backLabel: string
  readonly title: string
  readonly badges?: ReactNode
  readonly subtitle?: ReactNode
  readonly actions?: ReactNode
}) {
  return (
    <header className="mb-6">
      <title>{`${title} · G1 Smart CRM`}</title>
      <Link
        to={backTo}
        className="mb-4 inline-flex items-center gap-1.5 rounded-sm text-sm font-medium text-muted-foreground hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
      >
        <ArrowLeft aria-hidden="true" className="size-4" />
        {backLabel}
      </Link>
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl font-semibold tracking-tight text-foreground">{title}</h1>
            {badges}
          </div>
          {subtitle ? <div className="mt-1.5 text-sm text-muted-foreground">{subtitle}</div> : null}
        </div>
        {actions ? <div className="flex flex-wrap items-center gap-2">{actions}</div> : null}
      </div>
    </header>
  )
}

export function DetailGrid({
  children,
  className,
}: {
  readonly children: ReactNode
  readonly className?: string
}) {
  return <dl className={cn('grid gap-x-6 gap-y-4 sm:grid-cols-2', className)}>{children}</dl>
}

export function DetailItem({
  label,
  children,
  wide = false,
}: {
  readonly label: string
  readonly children: ReactNode
  readonly wide?: boolean
}) {
  const empty = children === null || children === undefined || children === ''
  return (
    <div className={cn('min-w-0', wide && 'sm:col-span-2')}>
      <dt className="text-xs font-medium text-muted-foreground">{label}</dt>
      <dd className="mt-0.5 text-sm break-words whitespace-pre-line text-foreground">
        {empty ? <span className="text-muted-foreground">—</span> : children}
      </dd>
    </div>
  )
}

export function DetailSkeleton({ label }: { readonly label: string }) {
  return (
    <PageContainer>
      <div role="status" aria-live="polite" aria-busy="true">
        <span className="sr-only">{label}</span>
        <Skeleton className="mb-4 h-4 w-28" />
        <Skeleton className="mb-8 h-8 w-72" />
        <div className="grid gap-6 lg:grid-cols-3">
          <Skeleton className="h-72 lg:col-span-2" />
          <Skeleton className="h-72" />
        </div>
      </div>
    </PageContainer>
  )
}
