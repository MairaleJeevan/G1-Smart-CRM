import { ArrowLeft } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link, useParams } from 'react-router'

import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { Button } from '@/components/ui/button'
import { ApiError } from '@/lib/api/errors'

import type { LeadView } from './api'
import { LoadingRegion, QueryError, Skeleton, StatusBadge } from './components'
import { formatDateTime, fullName, SOURCE_LABELS } from './labels'
import { useLead } from './queries'

function Field({ label, children }: { readonly label: string; readonly children: ReactNode }) {
  return (
    <div className="grid gap-1 sm:grid-cols-[10rem_1fr] sm:gap-4">
      <dt className="text-sm text-muted-foreground">{label}</dt>
      <dd className="text-sm break-words text-foreground">{children}</dd>
    </div>
  )
}

function Empty() {
  return <span className="text-muted-foreground">Not provided</span>
}

function LeadDetails({ lead }: { readonly lead: LeadView }) {
  return (
    <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
      <section
        aria-labelledby="lead-contact"
        className="rounded-xl border border-border bg-card p-6 shadow-surface"
      >
        <h2 id="lead-contact" className="text-sm font-semibold text-foreground">
          Contact
        </h2>
        <dl className="mt-5 grid gap-4">
          <Field label="Email">
            {lead.email ? (
              <a
                href={`mailto:${lead.email}`}
                className="text-primary underline-offset-4 hover:underline"
              >
                {lead.email}
              </a>
            ) : (
              <Empty />
            )}
          </Field>
          <Field label="Phone">{lead.phone ?? <Empty />}</Field>
          <Field label="Company">{lead.company_name ?? <Empty />}</Field>
          <Field label="Source">{SOURCE_LABELS[lead.source]}</Field>
        </dl>
      </section>

      <section
        aria-labelledby="lead-status"
        className="rounded-xl border border-border bg-card p-6 shadow-surface"
      >
        <h2 id="lead-status" className="text-sm font-semibold text-foreground">
          Status and ownership
        </h2>
        <dl className="mt-5 grid gap-4">
          <Field label="Status">
            <StatusBadge status={lead.status} />
          </Field>
          {lead.status === 'lost' ? (
            <Field label="Lost reason">{lead.lost_reason ?? <Empty />}</Field>
          ) : null}
          <Field label="Owner">
            {lead.owner ? (
              lead.owner.full_name
            ) : (
              <span className="text-muted-foreground">Unassigned</span>
            )}
          </Field>
          <Field label="Created">{formatDateTime(lead.created_at)}</Field>
          <Field label="Last updated">{formatDateTime(lead.updated_at)}</Field>
        </dl>
      </section>
    </div>
  )
}

export function LeadDetailPage() {
  const { leadId = '' } = useParams()
  const query = useLead(leadId)

  const back = (
    <Button asChild variant="outline">
      <Link to="/leads">
        <ArrowLeft aria-hidden="true" />
        Back to leads
      </Link>
    </Button>
  )

  if (query.isPending) {
    return (
      <PageContainer>
        <PageHeader title="Lead" actions={back} />
        <LoadingRegion label="Loading lead">
          <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
            <Skeleton className="h-56 rounded-xl" />
            <Skeleton className="h-56 rounded-xl" />
          </div>
        </LoadingRegion>
      </PageContainer>
    )
  }

  if (query.isError) {
    // The demo API answers 404 for a lead that does not exist or whose ID is malformed.
    const notFound = query.error instanceof ApiError && query.error.code === 'not_found'
    return (
      <PageContainer>
        <PageHeader title={notFound ? 'Lead not found' : 'Lead'} actions={back} />
        <QueryError
          error={query.error}
          onRetry={() => {
            void query.refetch()
          }}
          {...(notFound
            ? {
                title: 'There is no lead at this address',
                hint: 'It may never have existed, the demo backend may have been restarted (which resets its data), or demo mode may be off.',
              }
            : {})}
        />
      </PageContainer>
    )
  }

  const lead = query.data.data
  return (
    <PageContainer>
      <PageHeader
        title={fullName(lead)}
        {...(lead.company_name ? { description: lead.company_name } : {})}
        actions={back}
      />
      <LeadDetails lead={lead} />
    </PageContainer>
  )
}
