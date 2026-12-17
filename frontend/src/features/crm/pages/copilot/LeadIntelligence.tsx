import { Gauge, Loader2 } from 'lucide-react'
import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { Card, CardBody, CardHeader } from '@/components/ui/card'

import type { AIScore, Rating, ScoreCategory } from '../../api/ai'
import { useScoreLead } from '../../api/ai-hooks'
import { formatDateTime } from '../../format'
import { Pill, RecordLinkView } from '../../ui/badges'
import { Field } from '../../ui/form'
import { LeadPicker } from '../../ui/pickers'
import { AiErrorAlert, AiGeneratedLabel, AiWaiting, Bullets, CancelledNote, Hint } from './shared'

const CATEGORY_TONES = { high: 'emerald', medium: 'amber', low: 'slate' } as const
const CATEGORY_LABELS: Readonly<Record<ScoreCategory, string>> = {
  high: 'High potential',
  medium: 'Medium potential',
  low: 'Low potential',
}
const RATING_TONES = { strong: 'emerald', partial: 'amber', weak: 'red', unknown: 'slate' } as const
const RATING_LABELS: Readonly<Record<Rating, string>> = {
  strong: 'Strong',
  partial: 'Partial',
  weak: 'Weak',
  unknown: 'Unknown',
}
const CRITERION_LABELS: Readonly<Record<string, string>> = {
  budget: 'Budget',
  authority: 'Authority',
  need: 'Need',
  timeline: 'Timeline',
  fit: 'Fit',
  engagement: 'Engagement',
}

/** Lead Intelligence: an explained AI score for one lead (LLD 3.8.17, AISC). */
export function LeadIntelligence({
  initialLeadId = '',
  local,
}: {
  readonly initialLeadId?: string
  readonly local: boolean
}) {
  const [leadId, setLeadId] = useState(initialLeadId)
  const score = useScoreLead()
  const result = score.data?.lead_id === leadId ? score.data : undefined

  return (
    <div className="grid gap-6 lg:grid-cols-[22rem_1fr]">
      <Card>
        <CardHeader
          title="Score a lead"
          description="Rates budget, authority, need, timeline, fit and engagement from the lead's CRM data."
        />
        <CardBody className="flex flex-col gap-4">
          <Field label="Lead" required>
            {(control) => (
              <LeadPicker
                {...control}
                value={leadId}
                onChange={(value) => {
                  setLeadId(value)
                  score.reset()
                }}
              />
            )}
          </Field>
          <Button
            disabled={!leadId || score.isPending}
            onClick={() => {
              score.mutate(leadId)
            }}
          >
            {score.isPending ? (
              <Loader2 aria-hidden="true" className="animate-spin" />
            ) : (
              <Gauge aria-hidden="true" />
            )}
            {score.isPending ? 'Scoring…' : 'Score with AI'}
          </Button>
          <Hint>
            The score is advice only: it does not change the lead. Contact details and owner names
            are not sent to the AI.
          </Hint>
        </CardBody>
      </Card>

      <div aria-live="polite">
        {score.isError ? <AiErrorAlert error={score.error} /> : null}
        {result ? <ScoreCard result={result} leadId={leadId} /> : null}
        {!result && !score.isError ? (
          <Card className="grid min-h-48 place-items-center px-6 py-10 text-center">
            {score.isPending ? (
              <AiWaiting
                label="The AI is reviewing the lead."
                local={local}
                onCancel={score.cancel}
              />
            ) : score.cancelled ? (
              <CancelledNote />
            ) : (
              <p className="text-sm text-muted-foreground">
                Choose a lead and select Score with AI.
              </p>
            )}
          </Card>
        ) : null}
      </div>
    </div>
  )
}

function ScoreCard({ result, leadId }: { readonly result: AIScore; readonly leadId: string }) {
  return (
    <Card>
      <CardHeader
        title="AI lead score"
        description={`Scored ${formatDateTime(result.created_at)} · ${result.rubric_version}`}
        action={<AiGeneratedLabel model={result.model} />}
      />
      <CardBody className="flex flex-col gap-6">
        <div className="flex flex-wrap items-center gap-4">
          <p className="text-4xl font-semibold tracking-tight text-foreground tabular-nums">
            {result.score}
            <span className="text-base font-normal text-muted-foreground"> / 100</span>
          </p>
          <Pill tone={CATEGORY_TONES[result.category]}>{CATEGORY_LABELS[result.category]}</Pill>
          <span className="text-sm">
            <RecordLinkView
              link={{
                type: 'lead',
                id: leadId,
                label: 'Open lead',
                visible: true,
                archived: false,
              }}
            />
          </span>
        </div>
        <p className="text-sm leading-relaxed text-foreground">{result.explanation}</p>

        <div className="relative overflow-x-auto">
          <table className="w-full text-left text-sm">
            <caption className="sr-only">Criteria ratings</caption>
            <thead>
              <tr className="border-b border-border text-xs text-muted-foreground">
                <th scope="col" className="py-2 pr-4 font-medium">
                  Criterion
                </th>
                <th scope="col" className="py-2 pr-4 font-medium">
                  Rating
                </th>
                <th scope="col" className="py-2 font-medium">
                  Reason
                </th>
              </tr>
            </thead>
            <tbody>
              {result.criteria.map((c) => (
                <tr key={c.criterion} className="border-b border-border last:border-0">
                  <th scope="row" className="py-2 pr-4 font-medium text-foreground">
                    {CRITERION_LABELS[c.criterion] ?? c.criterion}
                  </th>
                  <td className="py-2 pr-4">
                    <Pill tone={RATING_TONES[c.rating]}>{RATING_LABELS[c.rating]}</Pill>
                  </td>
                  <td className="py-2 text-muted-foreground">{c.reason}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="grid gap-5 sm:grid-cols-3">
          <Bullets title="Positive factors" items={result.positive_factors} empty="None noted." />
          <Bullets title="Negative factors" items={result.negative_factors} empty="None noted." />
          <Bullets
            title="Missing information"
            items={result.missing_information}
            empty="Nothing missing."
          />
        </div>

        <div className="rounded-lg border border-border bg-muted/40 px-4 py-3">
          <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
            Recommended next step
          </h3>
          <p className="mt-1 text-sm text-foreground">{result.recommended_action.description}</p>
        </div>
      </CardBody>
    </Card>
  )
}
