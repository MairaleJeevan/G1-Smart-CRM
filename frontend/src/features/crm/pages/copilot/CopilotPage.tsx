import { useSearchParams } from 'react-router'
import { BarChart3, Gauge, KeyRound, MailPlus, PowerOff, TrendingUp } from 'lucide-react'

import { StatusPanel } from '@/components/feedback/StatusPanel'
import { PageContainer } from '@/components/layout/PageContainer'
import { PageHeader } from '@/components/layout/PageHeader'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'

import { useCanUseAi } from '@/features/auth/auth-context'
import { LoadingRegion, QueryError, Skeleton } from '@/features/demo/components'

import { isLocalModel, type AIStatus } from '../../api/ai'
import { useAiStatus, useChat } from '../../api/ai-hooks'
import { Pill } from '../../ui/badges'
import { ChatPanel } from './ChatPanel'
import { FollowUpAssistant } from './FollowUpAssistant'
import { LeadIntelligence } from './LeadIntelligence'

/*
 * Questions about open-deal totals: the server reads the totals itself and checks the answer
 * against them, so they are quick and reliable even on a small local model. Other questions
 * can still be typed. Keep this list in step with the backend test of these exact questions
 * (tests/ai/unit/test_deal_first_call.py).
 */
const SALES_SUGGESTIONS = [
  'How many open deals are there and what is their total pipeline value?',
  'How many open deals are there in the organization?',
] as const

const REPORTING_SUGGESTIONS = [
  'What is the total value of our open pipeline?',
  'What is the total value of open deals?',
] as const

/**
 * The AI Copilot (LLD Section 6): Lead Intelligence (scoring), Follow-up Assistant (drafts),
 * and Sales Intelligence and Reporting (the assistant over read-only CRM tools).
 *
 * AI is off by default. The page asks `GET /ai/status` first and explains a disabled or
 * not-configured server without making an AI call. The key never reaches the browser.
 */
export function CopilotPage() {
  const status = useAiStatus()
  return (
    <PageContainer>
      <PageHeader
        title="AI Copilot"
        description="Scores leads, drafts follow-ups and answers questions about your CRM data. AI output is advice: it never changes records."
        actions={status.data ? <UsageBadge status={status.data} /> : null}
      />
      {status.isPending ? (
        <LoadingRegion label="Loading AI status">
          <Skeleton className="h-10 w-96 max-w-full" />
          <Skeleton className="mt-5 h-72 w-full" />
        </LoadingRegion>
      ) : status.isError ? (
        <QueryError error={status.error} onRetry={() => void status.refetch()} />
      ) : status.data.state === 'disabled' ? (
        <StatusPanel icon={PowerOff} title="AI is turned off">
          <p>
            The AI Copilot is disabled{' '}
            {status.data.deployment_enabled ? 'for this organization' : 'on this server'}. An
            administrator can enable it by setting{' '}
            <code className="font-mono text-foreground">G1CRM_AI_ENABLED=true</code> on the backend
            and restarting it.
          </p>
        </StatusPanel>
      ) : status.data.state === 'not_configured' ? (
        <StatusPanel icon={KeyRound} title="AI is enabled but not configured">
          <p>
            The server has no Anthropic API key. An administrator must set{' '}
            <code className="font-mono text-foreground">G1CRM_ANTHROPIC_API_KEY</code> in the
            backend environment and restart it. The key stays on the server: it is never sent to the
            browser.
          </p>
        </StatusPanel>
      ) : (
        <CopilotTabs local={isLocalModel(status.data)} />
      )}
    </PageContainer>
  )
}

function UsageBadge({ status }: { readonly status: AIStatus }) {
  if (status.state !== 'ready') return null
  const { tokens_used, limit, percent } = status.usage
  return (
    <div className="flex flex-col items-end gap-1 text-right">
      <Pill tone="violet">
        {isLocalModel(status) ? 'Local Ollama' : 'Model'}: {status.model}
      </Pill>
      <p className="text-xs text-muted-foreground">
        {tokens_used.toLocaleString()} of {limit.toLocaleString()} tokens this month (
        {Math.round(percent)}%)
      </p>
    </div>
  )
}

function CopilotTabs({ local }: { readonly local: boolean }) {
  // `?lead=` preselects a lead (the link on the lead page).
  const [params] = useSearchParams()
  const initialLeadId = params.get('lead') ?? ''
  // Chats live here so switching tabs keeps each conversation.
  const sales = useChat()
  const reporting = useChat()
  // Each capability needs its AI permission (LLD 3.5.4; UI-01 hides the rest).
  const score = useCanUseAi('ai.score')
  const followUp = useCanUseAi('ai.followup')
  const assistant = useCanUseAi('ai.assistant')
  const first = score ? 'lead-intelligence' : followUp ? 'follow-up' : 'sales'
  if (!score && !followUp && !assistant) {
    return (
      <StatusPanel icon={PowerOff} title="AI is not available to you">
        <p>Your role has no AI permission, or AI is turned off for your organization.</p>
      </StatusPanel>
    )
  }
  return (
    <Tabs defaultValue={first}>
      <TabsList aria-label="AI capabilities">
        {score ? (
          <TabsTrigger value="lead-intelligence">
            <Gauge aria-hidden="true" className="size-4" />
            Lead Intelligence
          </TabsTrigger>
        ) : null}
        {followUp ? (
          <TabsTrigger value="follow-up">
            <MailPlus aria-hidden="true" className="size-4" />
            Follow-up Assistant
          </TabsTrigger>
        ) : null}
        {assistant ? (
          <>
            <TabsTrigger value="sales">
              <TrendingUp aria-hidden="true" className="size-4" />
              Sales Intelligence
            </TabsTrigger>
            <TabsTrigger value="reporting">
              <BarChart3 aria-hidden="true" className="size-4" />
              Reporting
            </TabsTrigger>
          </>
        ) : null}
      </TabsList>
      {/* forceMount keeps each panel's state (results, drafts) when switching tabs. */}
      {score ? (
        <TabsContent value="lead-intelligence" forceMount className="data-[state=inactive]:hidden">
          <LeadIntelligence initialLeadId={initialLeadId} local={local} />
        </TabsContent>
      ) : null}
      {followUp ? (
        <TabsContent value="follow-up" forceMount className="data-[state=inactive]:hidden">
          <FollowUpAssistant initialLeadId={initialLeadId} local={local} />
        </TabsContent>
      ) : null}
      {assistant ? (
        <>
          <TabsContent value="sales" forceMount className="data-[state=inactive]:hidden">
            <ChatPanel
              chat={sales}
              title="Sales Intelligence"
              description="Ask about leads, deals, tasks and activity."
              suggestions={SALES_SUGGESTIONS}
              local={local}
            />
          </TabsContent>
          <TabsContent value="reporting" forceMount className="data-[state=inactive]:hidden">
            <ChatPanel
              chat={reporting}
              title="Reporting"
              description="Ask for summaries of sales, pipeline and team performance."
              suggestions={REPORTING_SUGGESTIONS}
              local={local}
            />
          </TabsContent>
        </>
      ) : null}
    </Tabs>
  )
}
