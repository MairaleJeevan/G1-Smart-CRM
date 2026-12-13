/**
 * TanStack Query hooks and the chat state for the AI Copilot. AI queries live under their
 * own `ai` key: CRM writes do not change them, and an AI call never changes CRM data
 * (AI-C1: the AI writes nothing), so an AI call refreshes only the AI status (usage).
 */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useRef, useState } from 'react'

import { ApiError } from '@/lib/api/errors'

import { aiApi, type ChatMessage, type FollowUpInput } from './ai'

export const aiKeys = {
  all: ['ai'] as const,
  status: ['ai', 'status'] as const,
  conversations: ['ai', 'conversations'] as const,
  conversation: (id: string) => ['ai', 'conversations', id] as const,
}

export function useAiStatus() {
  return useQuery({
    queryKey: aiKeys.status,
    queryFn: async ({ signal }) => (await aiApi.status(signal)).data,
  })
}

/** A plain-language message for a failed AI request, with the server's wording. */
export function aiErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    const detail = error.details[0]
    return detail && detail.message !== error.message
      ? `${error.message} ${detail.message}`
      : error.message
  }
  return 'Something went wrong. Try again.'
}

export function useScoreLead() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async (leadId: string) => (await aiApi.score(leadId)).data,
    onSettled: () => queryClient.invalidateQueries({ queryKey: aiKeys.status }),
  })
}

export function useFollowUp() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async ({ leadId, input }: { leadId: string; input: FollowUpInput }) =>
      (await aiApi.followUp(leadId, input)).data,
    onSettled: () => queryClient.invalidateQueries({ queryKey: aiKeys.status }),
  })
}

export function useConversations() {
  return useQuery({
    queryKey: aiKeys.conversations,
    queryFn: async ({ signal }) => (await aiApi.conversations(signal)).data,
  })
}

// ------------------------------------------------------------------ chat

/** Short, user-facing words for the progress stages and read-only tools (no raw names). */
const TOOL_WORDS: Readonly<Record<string, string>> = {
  search_leads: 'Searching leads',
  get_lead_details: 'Reading a lead',
  search_customers: 'Searching companies',
  get_customer_details: 'Reading a company',
  search_contacts: 'Searching contacts',
  get_contact_details: 'Reading a contact',
  search_opportunities: 'Searching deals',
  get_opportunity_details: 'Reading a deal',
  get_pipeline_summary: 'Summarising the pipeline',
  get_pending_tasks: 'Checking pending tasks',
  list_activities: 'Reading activities',
  get_sales_summary: 'Summarising sales',
  get_team_performance: 'Comparing team performance',
}

export function progressText(stage: string, tool: string | undefined): string {
  if (tool) return `${TOOL_WORDS[tool] ?? 'Reading CRM data'}…`
  if (stage === 'thinking') return 'Thinking…'
  if (stage === 'answering') return 'Writing the answer…'
  return 'Working…'
}

export interface ChatError {
  readonly code: string
  readonly message: string
  readonly referenceId: string | null
}

export interface ChatState {
  readonly conversationId: string | null
  readonly messages: readonly ChatMessage[]
  readonly progress: string | null
  readonly busy: boolean
  readonly error: ChatError | null
}

const EMPTY: ChatState = {
  conversationId: null,
  messages: [],
  progress: null,
  busy: false,
  error: null,
}

function toChatError(error: unknown): ChatError {
  if (error instanceof ApiError) {
    return { code: error.code, message: aiErrorMessage(error), referenceId: error.referenceId }
  }
  return { code: 'client_error', message: 'Something went wrong. Try again.', referenceId: null }
}

/**
 * One assistant conversation. `ask` sends a question and follows the event stream; the
 * question is shown at once and the answer replaces the progress line when it arrives.
 */
export function useChat() {
  const queryClient = useQueryClient()
  const [state, setState] = useState<ChatState>(EMPTY)
  const abort = useRef<AbortController | null>(null)

  useEffect(
    () => () => {
      abort.current?.abort()
    },
    [],
  )

  const ask = useCallback(
    async (question: string) => {
      if (state.busy) return
      const controller = new AbortController()
      abort.current = controller
      const now = new Date().toISOString()
      setState((s) => ({
        ...s,
        busy: true,
        error: null,
        progress: 'Starting…',
        messages: [
          ...s.messages,
          {
            id: `pending-${now}`,
            role: 'user',
            content: question,
            record_links: [],
            created_at: now,
          },
        ],
      }))
      try {
        const events = await aiApi.chat(
          { question, conversation_id: state.conversationId },
          controller.signal,
        )
        for await (const event of events) {
          switch (event.event) {
            case 'conversation':
              setState((s) => ({ ...s, conversationId: event.data.conversation_id }))
              break
            case 'progress':
              setState((s) => ({ ...s, progress: progressText(event.data.stage, event.data.tool) }))
              break
            case 'answer':
              setState((s) => ({
                ...s,
                progress: null,
                messages: [
                  ...s.messages,
                  {
                    id: event.data.message_id,
                    role: 'assistant',
                    content: event.data.content,
                    record_links: event.data.record_links,
                    created_at: new Date().toISOString(),
                  },
                ],
              }))
              break
            case 'error':
              setState((s) => ({
                ...s,
                progress: null,
                error: {
                  code: event.data.code,
                  message: event.data.message,
                  referenceId: event.data.reference_id ?? null,
                },
              }))
              break
            case 'done':
              break
          }
        }
      } catch (error) {
        if (controller.signal.aborted) return
        setState((s) => ({ ...s, error: toChatError(error) }))
      } finally {
        if (abort.current === controller) abort.current = null
        if (!controller.signal.aborted) {
          setState((s) => ({ ...s, busy: false, progress: null }))
          void queryClient.invalidateQueries({ queryKey: aiKeys.all })
        }
      }
    },
    [queryClient, state.busy, state.conversationId],
  )

  /** Opens a saved conversation (it is re-read: links are re-checked for visibility). */
  const open = useCallback(async (conversationId: string) => {
    abort.current?.abort()
    abort.current = null
    setState({ ...EMPTY, busy: true, progress: 'Opening the conversation…' })
    try {
      const { data } = await aiApi.conversation(conversationId)
      setState({ ...EMPTY, conversationId: data.id, messages: data.messages })
    } catch (error) {
      setState({ ...EMPTY, error: toChatError(error) })
    }
  }, [])

  const reset = useCallback(() => {
    abort.current?.abort()
    abort.current = null
    setState(EMPTY)
  }, [])

  return { ...state, ask, open, reset }
}
