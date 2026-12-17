import { Check, Copy, Loader2, MailPlus } from 'lucide-react'
import { useState, type SyntheticEvent } from 'react'

import { Button } from '@/components/ui/button'
import { Card, CardBody, CardHeader } from '@/components/ui/card'
import { Select, Textarea } from '@/components/ui/input'

import {
  CHANNELS,
  PURPOSES,
  TONES,
  type Channel,
  type FollowUpDraft,
  type Purpose,
  type Tone,
} from '../../api/ai'
import { useFollowUp } from '../../api/ai-hooks'
import { Field } from '../../ui/form'
import { LeadPicker } from '../../ui/pickers'
import { AiErrorAlert, AiGeneratedLabel, AiWaiting, CancelledNote, Hint } from './shared'

const CHANNEL_LABELS: Readonly<Record<Channel, string>> = {
  email: 'Email',
  call_script: 'Call script',
}
const PURPOSE_LABELS: Readonly<Record<Purpose, string>> = {
  introduction: 'Introduction',
  follow_up_after_meeting: 'Follow-up after a meeting',
  re_engagement: 'Re-engagement',
  proposal_follow_up: 'Proposal follow-up',
  custom: 'Custom (describe below)',
}
const TONE_LABELS: Readonly<Record<Tone, string>> = {
  formal: 'Formal',
  friendly: 'Friendly',
  concise: 'Concise',
}
const MAX_INSTRUCTIONS = 500

/**
 * Follow-up Assistant: an AI draft for the salesperson to review, copy and send themselves
 * (LLD 3.8.18, AIFU). Nothing is sent and nothing is saved to the CRM.
 */
export function FollowUpAssistant({
  initialLeadId = '',
  local,
}: {
  readonly initialLeadId?: string
  readonly local: boolean
}) {
  const [leadId, setLeadId] = useState(initialLeadId)
  const [channel, setChannel] = useState<Channel>('email')
  const [purpose, setPurpose] = useState<Purpose>('introduction')
  const [tone, setTone] = useState<Tone>('friendly')
  const [instructions, setInstructions] = useState('')
  const draft = useFollowUp()

  const needsInstructions = purpose === 'custom' && !instructions.trim()
  const submit = (event: SyntheticEvent) => {
    event.preventDefault()
    if (!leadId || needsInstructions) return
    const extra = instructions.trim()
    draft.mutate({
      leadId,
      input: { channel, purpose, tone, extra_instructions: extra || null },
    })
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[22rem_1fr]">
      <Card>
        <CardHeader
          title="Draft a follow-up"
          description="Uses the lead's details and recent activity. You review and send it yourself."
        />
        <CardBody>
          <form className="flex flex-col gap-4" onSubmit={submit} noValidate>
            <Field label="Lead" required>
              {(control) => <LeadPicker {...control} value={leadId} onChange={setLeadId} />}
            </Field>
            <Field label="Channel">
              {(control) => (
                <Select
                  {...control}
                  value={channel}
                  onChange={(e) => {
                    setChannel(e.target.value as Channel)
                  }}
                >
                  {CHANNELS.map((c) => (
                    <option key={c} value={c}>
                      {CHANNEL_LABELS[c]}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label="Purpose">
              {(control) => (
                <Select
                  {...control}
                  value={purpose}
                  onChange={(e) => {
                    setPurpose(e.target.value as Purpose)
                  }}
                >
                  {PURPOSES.map((p) => (
                    <option key={p} value={p}>
                      {PURPOSE_LABELS[p]}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label="Tone">
              {(control) => (
                <Select
                  {...control}
                  value={tone}
                  onChange={(e) => {
                    setTone(e.target.value as Tone)
                  }}
                >
                  {TONES.map((t) => (
                    <option key={t} value={t}>
                      {TONE_LABELS[t]}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field
              label="Extra instructions"
              required={purpose === 'custom'}
              hint={`Optional unless the purpose is Custom. ${String(MAX_INSTRUCTIONS)} characters at most.`}
            >
              {(control) => (
                <Textarea
                  {...control}
                  rows={3}
                  maxLength={MAX_INSTRUCTIONS}
                  value={instructions}
                  onChange={(e) => {
                    setInstructions(e.target.value)
                  }}
                />
              )}
            </Field>
            <Button type="submit" disabled={!leadId || needsInstructions || draft.isPending}>
              {draft.isPending ? (
                <Loader2 aria-hidden="true" className="animate-spin" />
              ) : (
                <MailPlus aria-hidden="true" />
              )}
              {draft.isPending ? 'Drafting…' : 'Draft with AI'}
            </Button>
            <Hint>Drafts are not sent or saved. Check every fact before you use one.</Hint>
          </form>
        </CardBody>
      </Card>

      <div aria-live="polite">
        {draft.isError ? <AiErrorAlert error={draft.error} /> : null}
        {draft.data ? <DraftCard draft={draft.data} /> : null}
        {!draft.data && !draft.isError ? (
          <Card className="grid min-h-48 place-items-center px-6 py-10 text-center">
            {draft.isPending ? (
              <AiWaiting
                label="The AI is writing the draft."
                local={local}
                onCancel={draft.cancel}
              />
            ) : draft.cancelled ? (
              <CancelledNote />
            ) : (
              <p className="text-sm text-muted-foreground">
                Choose a lead and the kind of message, then select Draft with AI.
              </p>
            )}
          </Card>
        ) : null}
      </div>
    </div>
  )
}

function DraftCard({ draft }: { readonly draft: FollowUpDraft }) {
  const [copied, setCopied] = useState(false)
  const text = draft.subject ? `Subject: ${draft.subject}\n\n${draft.body}` : draft.body
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(text)
      setCopied(true)
    } catch {
      setCopied(false)
    }
  }
  return (
    <Card>
      <CardHeader
        title="AI draft"
        description="Review and edit before sending."
        action={<AiGeneratedLabel model={draft.model} />}
      />
      <CardBody className="flex flex-col gap-4">
        {draft.subject ? (
          <p className="text-sm">
            <span className="font-medium text-muted-foreground">Subject: </span>
            <span className="text-foreground">{draft.subject}</span>
          </p>
        ) : null}
        <p className="rounded-lg border border-border bg-muted/40 px-4 py-3 text-sm leading-relaxed whitespace-pre-wrap text-foreground">
          {draft.body}
        </p>
        <div className="rounded-lg border border-border px-4 py-3">
          <h3 className="text-xs font-semibold tracking-wide text-muted-foreground uppercase">
            Suggested next action
          </h3>
          <p className="mt-1 text-sm text-foreground">{draft.next_action}</p>
        </div>
        <div>
          <Button variant="outline" size="sm" onClick={() => void copy()}>
            {copied ? <Check aria-hidden="true" /> : <Copy aria-hidden="true" />}
            {copied ? 'Copied' : 'Copy draft'}
          </Button>
        </div>
      </CardBody>
    </Card>
  )
}
