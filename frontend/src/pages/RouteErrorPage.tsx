import { TriangleAlert } from 'lucide-react'
import { isRouteErrorResponse, useRouteError } from 'react-router'

import { StatusPanel } from '@/components/feedback/StatusPanel'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { ApiError } from '@/lib/api/errors'

/** The reference ID the user can quote to support (UI-03, ERR-01), when there is one. */
function errorReferenceId(error: unknown): string | null {
  return error instanceof ApiError ? error.referenceId : null
}

/**
 * Shown when rendering a route fails. It never shows stack traces or raw error text,
 * only a plain message and, for API errors, the reference ID (UI-03).
 */
export function RouteErrorPage() {
  const error = useRouteError()
  const referenceId = errorReferenceId(error)
  const notFound = isRouteErrorResponse(error) && error.status === 404

  return (
    <PageContainer className="min-h-dvh">
      <PageHeader title={notFound ? 'Page not found' : 'Something went wrong'} />
      <StatusPanel
        icon={TriangleAlert}
        tone="danger"
        title={notFound ? 'There is no page at this address' : 'This page could not be shown'}
      >
        <p>Reload the page to try again.</p>
        {referenceId ? (
          <p className="mt-3">
            Reference ID: <span className="font-mono text-foreground">{referenceId}</span>
          </p>
        ) : null}
      </StatusPanel>
    </PageContainer>
  )
}
