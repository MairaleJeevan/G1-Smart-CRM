import { Info } from 'lucide-react'
import type { ReactNode } from 'react'

import { env } from '@/config/env'

import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

import { useCan } from '@/features/auth/auth-context'
import { useCanAdminister } from '@/features/org/hooks'

import { useDemoInfo } from '../../api/hooks'
import { useUrlState } from '../../ui/url-state'
import { AiSection } from './AiSection'
import { AuditSection } from './AuditSection'
import { MembersSection } from './MembersSection'
import { OrganizationSection } from './OrganizationSection'
import { RolesSection } from './RolesSection'
import { StagesSection } from './StagesSection'
import { TeamsSection } from './TeamsSection'

interface Section {
  readonly id: string
  readonly label: string
  readonly content: ReactNode
}

/**
 * The organization: members, teams, pipeline stages and roles for everyone; settings, AI
 * and the audit log for Org Admins with a real session. The demo backend serves only the
 * lists, so everything is read-only there.
 */
export function TeamPage() {
  const url = useUrlState()
  const administer = useCanAdminister()
  const audit = useCan('audit.view') && env.authMode === 'session'
  const sections: readonly Section[] = [
    { id: 'members', label: 'Members', content: <MembersSection /> },
    { id: 'teams', label: 'Teams', content: <TeamsSection /> },
    { id: 'stages', label: 'Pipeline stages', content: <StagesSection /> },
    { id: 'roles', label: 'Roles & permissions', content: <RolesSection /> },
    ...(administer
      ? [
          { id: 'organization', label: 'Organization', content: <OrganizationSection /> },
          { id: 'ai', label: 'AI', content: <AiSection /> },
        ]
      : []),
    ...(audit ? [{ id: 'audit', label: 'Audit log', content: <AuditSection /> }] : []),
  ]
  const wanted = url.get('section')
  const current = sections.some((s) => s.id === wanted) ? wanted : 'members'

  return (
    <PageContainer>
      <PageHeader
        title="Team & settings"
        description={
          env.authMode === 'demo'
            ? 'The fictional demo organization: its members, teams, pipeline stages and roles.'
            : administer
              ? 'Manage members, teams, pipeline stages and organization settings.'
              : 'Your organization: its members, teams, pipeline stages and roles.'
        }
      />
      {env.authMode === 'demo' ? <DemoNote /> : null}
      <Tabs
        value={current}
        onValueChange={(value) => {
          // Filters of one section mean nothing in another.
          url.set({
            section: value === 'members' ? '' : value,
            q: '',
            role: '',
            status: '',
            actor: '',
            type: '',
            from: '',
            to: '',
          })
        }}
      >
        <TabsList aria-label="Organization sections">
          {sections.map((s) => (
            <TabsTrigger key={s.id} value={s.id}>
              {s.label}
            </TabsTrigger>
          ))}
        </TabsList>
        {sections.map((s) => (
          <TabsContent key={s.id} value={s.id}>
            {s.content}
          </TabsContent>
        ))}
      </Tabs>
    </PageContainer>
  )
}

function DemoNote() {
  const info = useDemoInfo()
  return (
    <div
      role="note"
      className="mb-6 flex items-start gap-3 rounded-xl border border-border bg-card p-4 text-sm shadow-surface"
    >
      <Info aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-primary" />
      <div className="space-y-1 text-muted-foreground">
        <p>
          <span className="font-medium text-foreground">Read-only in the demo.</span> There is no
          sign-in: every request acts as{' '}
          <span className="font-medium text-foreground">
            {info.data?.acting_user.full_name ?? 'the demo Org Admin'}
          </span>
          . Invitations, role changes and settings need endpoints the demo backend does not have.
        </p>
        {info.data ? (
          <p>
            {info.data.organization['name']} · Currency {info.data.organization['currency']} · Time
            zone {info.data.organization['timezone']} · {info.data.storage}
          </p>
        ) : null}
      </div>
    </div>
  )
}
