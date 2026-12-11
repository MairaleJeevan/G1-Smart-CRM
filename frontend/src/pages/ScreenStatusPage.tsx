import { Clock } from 'lucide-react'

import type { ScreenDefinition } from '@/app/screens'
import { StatusPanel } from '@/components/feedback/StatusPanel'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'

interface ScreenStatusPageProps {
  readonly screen: ScreenDefinition
}

/**
 * Stands in for a screen that is not built yet. It shows no records and no sample data:
 * only what the screen is for, the approved sources and what it is waiting on.
 */
export function ScreenStatusPage({ screen }: ScreenStatusPageProps) {
  const facts = [
    { term: 'Requirements', value: screen.requirements },
    { term: 'API contract', value: screen.apiContract },
    { term: 'Access', value: screen.audience },
  ] as const

  return (
    <PageContainer>
      <PageHeader title={screen.title} description={screen.summary} />

      <StatusPanel icon={Clock} title="This screen is not available yet">
        <p>
          It reads and changes CRM data, which needs a signed-in session. It will be built once the
          designs below are approved.
        </p>
      </StatusPanel>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <section
          aria-labelledby={`${screen.id}-sources`}
          className="rounded-xl border border-border bg-card p-6 shadow-surface"
        >
          <h2 id={`${screen.id}-sources`} className="text-sm font-semibold text-foreground">
            Approved sources
          </h2>
          <dl className="mt-4 grid gap-4 text-sm">
            {facts.map((fact) => (
              <div key={fact.term} className="grid gap-1 sm:grid-cols-[8rem_1fr] sm:gap-4">
                <dt className="text-muted-foreground">{fact.term}</dt>
                <dd className="text-foreground">{fact.value}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section
          aria-labelledby={`${screen.id}-waiting`}
          className="rounded-xl border border-border bg-card p-6 shadow-surface"
        >
          <h2 id={`${screen.id}-waiting`} className="text-sm font-semibold text-foreground">
            Waiting on
          </h2>
          <ul className="mt-4 grid gap-3 text-sm">
            {screen.waitingFor.map((item) => (
              <li key={item} className="flex gap-3 text-foreground">
                <span
                  aria-hidden="true"
                  className="mt-2 size-1.5 shrink-0 rounded-full bg-primary"
                />
                {item}
              </li>
            ))}
          </ul>
        </section>
      </div>
    </PageContainer>
  )
}
