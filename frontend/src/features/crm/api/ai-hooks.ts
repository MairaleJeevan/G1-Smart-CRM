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

/**
 * One AI request that can be cancelled. Cancelling only stops the browser waiting: the server
 * may finish the request first, and refuses a second one until then.
 */
function useCancellable<Input, Result>(
  run: (input: Input, signal: AbortSignal) => Promise<{ readonly data: Result }>,
) {
  const queryClient = useQueryClient()
  const abort = useRef<AbortController | null>(null)
  const [cancelled, setCancelled] = useState(false)
  const mutation = useMutation({
    mutationFn: async (input: Input) => {
      const controller = new AbortController()
      abort.current = controller
      return (await run(input, controller.signal)).data
    },
    onMutate: () => {
      setCancelled(false)
    },
    onSettled: () => queryClient.invalidateQueries({ queryKey: aiKeys.status }),
  })
  const { reset: resetMutation } = mutation
  const reset = useCallback(() => {
    abort.current?.abort()
    abort.current = null
    setCancelled(false)
    resetMutation()
  }, [resetMutation])
  const cancel = useCallback(() => {
    reset()
    setCancelled(true)
  }, [reset])
  return { ...mutation, reset, cancel, cancelled }
}

export function useScoreLead() {
  return useCancellable((leadId: string, signal) => aiApi.score(leadId, signal))
}

export function useFollowUp() {
  return useCancellable(({ leadId, input }: { leadId: string; input: FollowUpInput }, signal) =>
    aiApi.followUp(leadId, input, signal),
  )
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
  /** A question is waiting for its answer (opening a saved chat is not cancellable). */
  readonly canCancel: boolean
  /** The user cancelled the last question. */
  readonly cancelled: boolean
}

const EMPTY: ChatState = {
  conversationId: null,
  messages: [],
  progress: null,
  busy: false,
  error: null,
  canCancel: false,
  cancelled: false,
}

const NO_ANSWER: ChatError = {
  code: 'no_answer',
  message: 'The connection ended before the answer arrived. Try again.',
  referenceId: null,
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
        canCancel: true,
        cancelled: false,
        progress: 'Starting…',
        messages: [
          // Asking again after a failure replaces the unanswered question.
          ...(s.messages.at(-1)?.role === 'user' && s.messages.at(-1)?.content === question
            ? s.messages.slice(0, -1)
            : s.messages),
          {
            id: `pending-${now}`,
            role: 'user',
            content: question,
            record_links: [],
            created_at: now,
          },
        ],
      }))
      let settled = false
      try {
        const events = await aiApi.chat(
          { question, conversation_id: state.conversationId },
          controller.signal,
        )
        for await (const event of events) {
          // Events that were already received must not revive a cancelled question.
          if (controller.signal.aborted) return
          if (event.event === 'answer' || event.event === 'error') settled = true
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
        if (!settled && !controller.signal.aborted) setState((s) => ({ ...s, error: NO_ANSWER }))
      } catch (error) {
        if (controller.signal.aborted) return
        setState((s) => ({ ...s, error: toChatError(error) }))
      } finally {
        if (abort.current === controller) abort.current = null
        if (!controller.signal.aborted) {
          setState((s) => ({ ...s, busy: false, canCancel: false, progress: null }))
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

  /** Stops waiting. The question stays on screen so it can be asked again. */
  const cancel = useCallback(() => {
    if (!abort.current) return
    abort.current.abort()
    abort.current = null
    setState((s) => ({
      ...s,
      busy: false,
      canCancel: false,
      progress: null,
      cancelled: true,
    }))
    void queryClient.invalidateQueries({ queryKey: aiKeys.all })
  }, [queryClient])

  return { ...state, ask, open, reset, cancel }
}
