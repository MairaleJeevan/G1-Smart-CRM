import { ArrowLeft, Compass } from 'lucide-react'
import { Link } from 'react-router'

import { DEFAULT_SCREEN_PATH } from '@/app/screens'
import { StatusPanel } from '@/components/feedback/StatusPanel'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { Button } from '@/components/ui/button'

export function NotFoundPage() {
  return (
    <PageContainer>
      <PageHeader title="Page not found" />
      <StatusPanel icon={Compass} title="There is no page at this address">
        <p>Check the address, or go back to the dashboard.</p>
        <Button asChild className="mt-6">
          <Link to={DEFAULT_SCREEN_PATH}>
            <ArrowLeft aria-hidden="true" />
            Go to the dashboard
          </Link>
        </Button>
      </StatusPanel>
    </PageContainer>
  )
}
