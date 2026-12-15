import { useState, type SyntheticEvent } from 'react'

import { Button } from '@/components/ui/button'
import { Card, CardBody, CardHeader } from '@/components/ui/card'
import { ConfirmDialog } from '@/components/ui/dialog'
import { Textarea } from '@/components/ui/input'

import { useAuth } from '@/features/auth/auth-context'
import { QueryError, Skeleton } from '@/features/demo/components'
import { orgApi } from '@/features/org/api'
import { useAiSettings, useAiUsage } from '@/features/org/hooks'
import type { AiSettings } from '@/features/org/schemas'

import { useCrmMutation } from '../../api/hooks'
import { nullable } from '../../format'
import { Pill } from '../../ui/badges'
import { Field } from '../../ui/form'
import { DataTable, EmptyState } from '../../ui/list'

const PROFILE_MAX = 2000

/**
 * What each AI feature sends (ORG-12), from FRD AI-03, AI-22 and AI-32. Static content by
 * design: no endpoint serves it (LLD 3.8.3). Change it only with those requirements.
 */
const DISCLOSURE = [
  {
    feature: 'Lead scoring',
    data: 'The company, job title, industry, size, source, budget, requirements, timeline, decision maker, status and notes of the lead, its 10 latest activities, its age, your currency and your ideal customer profile. Not the name, email, phone number or owner.',
  },
  {
    feature: 'Follow-up assistant',
    data: "The lead's first name, job title, company, industry, requirements, status, latest score explanation and 5 latest activities, with your name and organization name for the sign-off. Not the email or phone number.",
  },
  {
    feature: 'Sales and reporting assistant',
    data: 'Your question and the results of read-only lookups, limited to records you can see. Lists never include email addresses or phone numbers.',
  },
] as const

/** The AI switch, the ideal customer profile and usage (ORG-API-03 to 05). Org Admin only. */
export function AiSection() {
  const settings = useAiSettings()
  if (settings.isError)
    return <QueryError error={settings.error} onRetry={() => void settings.refetch()} />
  if (settings.isPending) return <Skeleton className="h-80" />
  return (
    <div className="max-w-3xl space-y-6">
      <SwitchCard settings={settings.data} />
      <ProfileCard key={settings.data.updated_at} settings={settings.data} />
      <UsageCard />
      <Card>
        <CardHeader
          title="What AI features send"
          description="AI features send CRM data to Anthropic for processing."
        />
        <CardBody>
          <dl className="space-y-3 text-sm">
            {DISCLOSURE.map((d) => (
              <div key={d.feature}>
                <dt className="font-medium text-foreground">{d.feature}</dt>
                <dd className="mt-0.5 text-muted-foreground">{d.data}</dd>
              </div>
            ))}
          </dl>
        </CardBody>
      </Card>
    </div>
  )
}

function SwitchCard({ settings }: { readonly settings: AiSettings }) {
  const { api } = useAuth()
  const [confirming, setConfirming] = useState(false)
  const turnOn = !settings.ai_enabled
  const save = useCrmMutation({
    mutationFn: () =>
      orgApi.updateAiSettings({ ai_enabled: turnOn, expected_updated_at: settings.updated_at }),
    success: turnOn ? 'AI features are on' : 'AI features are off',
    onSuccess: () => {
      setConfirming(false)
      void api.reloadOrganization() // AI controls follow the session's organization.
    },
  })
  return (
    <Card>
      <CardHeader
        title="AI features"
        description="Lead scoring, follow-up drafts and the assistant, for the whole organization."
        action={
          <Pill tone={settings.ai_enabled ? 'emerald' : 'slate'}>
            {settings.ai_enabled ? 'On' : 'Off'}
          </Pill>
        }
      />
      <CardBody>
        <Button
          variant={turnOn ? 'default' : 'outline'}
          onClick={() => {
            setConfirming(true)
          }}
        >
          {turnOn ? 'Turn on AI features' : 'Turn off AI features'}
        </Button>
        <ConfirmDialog
          open={confirming}
          onOpenChange={setConfirming}
          title={turnOn ? 'Turn on AI features?' : 'Turn off AI features?'}
          description={
            turnOn
              ? 'CRM data described below will be sent to Anthropic when members use AI features.'
              : 'No more data is sent, and AI controls disappear for every member. Saved scores stay.'
          }
          confirmLabel={turnOn ? 'Turn on' : 'Turn off'}
          destructive={!turnOn}
          pending={save.isPending}
          onConfirm={() => {
            save.mutate(undefined)
          }}
        />
      </CardBody>
    </Card>
  )
}

function ProfileCard({ settings }: { readonly settings: AiSettings }) {
  const [profile, setProfile] = useState(settings.ideal_customer_profile ?? '')
  const save = useCrmMutation({
    mutationFn: () =>
      orgApi.updateAiSettings({
        ideal_customer_profile: nullable(profile),
        expected_updated_at: settings.updated_at,
      }),
    success: 'Ideal customer profile saved',
  })
  const tooLong = profile.trim().length > PROFILE_MAX
  function submit(event: SyntheticEvent) {
    event.preventDefault()
    if (!tooLong) save.mutate(undefined)
  }
  return (
    <Card>
      <CardHeader
        title="Ideal customer profile"
        description="Lead scoring compares each lead with this description."
      />
      <CardBody>
        <form noValidate onSubmit={submit} className="space-y-4">
          <Field
            label="Profile"
            hint={`${String(profile.trim().length)} of ${PROFILE_MAX.toLocaleString()} characters. Do not include personal data.`}
            error={tooLong ? `At most ${PROFILE_MAX.toLocaleString()} characters.` : undefined}
          >
            {(p) => (
              <Textarea
                {...p}
                rows={5}
                value={profile}
                onChange={(event) => {
                  setProfile(event.target.value)
                }}
              />
            )}
          </Field>
          <div className="flex justify-end">
            <Button type="submit" disabled={save.isPending || tooLong}>
              {save.isPending ? 'Saving…' : 'Save profile'}
            </Button>
          </div>
        </form>
      </CardBody>
    </Card>
  )
}

function UsageCard() {
  const usage = useAiUsage()
  return (
    <Card>
      <CardHeader title="AI usage" description="This month and the month before, in tokens" />
      <CardBody>
        {usage.isError ? (
          <QueryError error={usage.error} onRetry={() => void usage.refetch()} />
        ) : (
          <DataTable
            label="AI usage by month"
            rows={usage.data?.map((u) => ({ ...u, id: u.month }))}
            loading={usage.isPending}
            empty={<EmptyState title="No AI usage yet" />}
            columns={[
              {
                key: 'month',
                header: 'Month',
                cell: (u) => <span className="font-medium">{u.month}</span>,
              },
              {
                key: 'used',
                header: 'Tokens used',
                cell: (u) =>
                  u.limit === null
                    ? u.tokens_used.toLocaleString()
                    : `${u.tokens_used.toLocaleString()} of ${u.limit.toLocaleString()}`,
                className: 'text-right tabular-nums',
              },
              {
                key: 'percent',
                header: 'Of the limit',
                cell: (u) =>
                  u.percent_used === null ? '—' : `${String(Math.round(u.percent_used))}%`,
                className: 'text-right tabular-nums',
              },
              {
                key: 'requests',
                header: 'Requests',
                cell: (u) => u.requests.toLocaleString(),
                className: 'text-right tabular-nums',
              },
              {
                key: 'errors',
                header: 'Errors',
                cell: (u) => u.errors.toLocaleString(),
                className: 'text-right tabular-nums',
              },
            ]}
          />
        )}
      </CardBody>
    </Card>
  )
}
