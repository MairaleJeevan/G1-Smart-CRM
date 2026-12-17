/**
 * The demo AI endpoints (LLD 3.8.17 to 3.8.19, plus `GET /ai/status`). DEMO ONLY: they act
 * as the fixed demo Org Admin, like the rest of the demo CRM.
 *
 * Every AI result carries `ai_generated: true` (AI-C7) and is shown labelled as AI output.
 * The browser never sees the Anthropic key, the prompt or the tool calls: only the answer,
 * its record links and short progress stages.
 */
import { z } from 'zod'

import type { ApiClient } from '@/lib/api/client'

import { appApiClient } from '@/features/auth/app-client'

import { recordLinkSchema } from './schemas'

const enc = encodeURIComponent

// ------------------------------------------------------------------ schemas

export const AI_STATES = ['disabled', 'not_configured', 'ready'] as const
export type AIState = (typeof AI_STATES)[number]

export const aiStatusSchema = z.object({
  state: z.enum(AI_STATES),
  deployment_enabled: z.boolean(),
  organization_enabled: z.boolean(),
  key_configured: z.boolean(),
  /** `claude` or `ollama` (a model on the server's own computer). */
  provider: z.string().optional(),
  model: z.string(),
  features: z.array(z.string()),
  tools: z.array(z.string()),
  usage: z.object({
    month: z.string(),
    tokens_used: z.number(),
    limit: z.number(),
    percent: z.number(),
  }),
})
export type AIStatus = z.infer<typeof aiStatusSchema>

export const isLocalModel = (status: AIStatus) => status.provider === 'ollama'

export const CRITERIA = ['budget', 'authority', 'need', 'timeline', 'fit', 'engagement'] as const
export const RATINGS = ['strong', 'partial', 'weak', 'unknown'] as const
export type Rating = (typeof RATINGS)[number]
export type ScoreCategory = 'high' | 'medium' | 'low'

export const aiScoreSchema = z.object({
  lead_id: z.string(),
  score: z.number().int(),
  category: z.enum(['high', 'medium', 'low']),
  criteria: z.array(
    z.object({ criterion: z.enum(CRITERIA), rating: z.enum(RATINGS), reason: z.string() }),
  ),
  explanation: z.string(),
  positive_factors: z.array(z.string()),
  negative_factors: z.array(z.string()),
  missing_information: z.array(z.string()),
  recommended_action: z.object({ type: z.string(), description: z.string() }),
  model: z.string(),
  rubric_version: z.string(),
  prompt_version: z.string(),
  created_at: z.string(),
  ai_generated: z.literal(true),
})
export type AIScore = z.infer<typeof aiScoreSchema>

export const CHANNELS = ['email', 'call_script'] as const
export const PURPOSES = [
  'introduction',
  'follow_up_after_meeting',
  're_engagement',
  'proposal_follow_up',
  'custom',
] as const
export const TONES = ['formal', 'friendly', 'concise'] as const
export type Channel = (typeof CHANNELS)[number]
export type Purpose = (typeof PURPOSES)[number]
export type Tone = (typeof TONES)[number]

export interface FollowUpInput {
  readonly channel: Channel
  readonly purpose: Purpose
  readonly tone: Tone
  readonly extra_instructions?: string | null
  readonly language?: string
}

export const followUpDraftSchema = z.object({
  draft_id: z.string(),
  subject: z.string().nullable(),
  body: z.string(),
  next_action: z.string(),
  model: z.string(),
  ai_generated: z.literal(true),
})
export type FollowUpDraft = z.infer<typeof followUpDraftSchema>

export const conversationSummarySchema = z.object({
  id: z.string(),
  title: z.string(),
  last_message_at: z.string(),
  created_at: z.string(),
})
export type ConversationSummary = z.infer<typeof conversationSummarySchema>

export const messageSchema = z.object({
  id: z.string(),
  role: z.enum(['user', 'assistant']),
  content: z.string(),
  record_links: z.array(recordLinkSchema),
  created_at: z.string(),
})
export type ChatMessage = z.infer<typeof messageSchema>

export const conversationSchema = z.object({
  id: z.string(),
  title: z.string(),
  messages: z.array(messageSchema),
})
export type Conversation = z.infer<typeof conversationSchema>

/** The events of `POST /ai/chat` (LLD 6.14.3). Unknown events are ignored. */
export const chatEventSchema = z.discriminatedUnion('event', [
  z.object({
    event: z.literal('conversation'),
    data: z.object({ conversation_id: z.string(), question_message_id: z.string() }),
  }),
  z.object({
    event: z.literal('progress'),
    data: z.object({
      stage: z.string(),
      tool_calls_used: z.number(),
      tool: z.string().optional(),
    }),
  }),
  z.object({
    event: z.literal('answer'),
    data: z.object({
      message_id: z.string(),
      content: z.string(),
      record_links: z.array(recordLinkSchema),
      model: z.string(),
      ai_generated: z.literal(true),
    }),
  }),
  z.object({
    event: z.literal('error'),
    data: z.object({
      code: z.string(),
      message: z.string(),
      reference_id: z.string().nullable().optional(),
    }),
  }),
  z.object({ event: z.literal('done'), data: z.object({}).loose() }),
])
export type ChatEvent = z.infer<typeof chatEventSchema>

// ------------------------------------------------------------------ SSE

interface RawEvent {
  readonly event: string
  readonly data: string
}

/** Splits a text/event-stream body into events. Comments (keep-alives) are skipped. */
export async function* readEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<RawEvent> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let event = 'message'
  let data: string[] = []
  try {
    for (;;) {
      const { value, done } = await reader.read()
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true })
      if (done) buffer += '\n\n'
      let newline = buffer.search(/\r\n|\r|\n/)
      // A trailing CR may be the first half of CRLF: wait for the next chunk.
      while (newline >= 0 && (done || newline < buffer.length - 1 || buffer[newline] !== '\r')) {
        const line = buffer.slice(0, newline)
        const width = buffer.startsWith('\r\n', newline) ? 2 : 1
        buffer = buffer.slice(newline + width)
        if (line === '') {
          if (data.length) yield { event, data: data.join('\n') }
          event = 'message'
          data = []
        } else if (!line.startsWith(':')) {
          const colon = line.indexOf(':')
          const field = colon < 0 ? line : line.slice(0, colon)
          const text = colon < 0 ? '' : line.slice(colon + 1).replace(/^ /, '')
          if (field === 'event') event = text
          else if (field === 'data') data.push(text)
        }
        newline = buffer.search(/\r\n|\r|\n/)
      }
      if (done) break
    }
  } finally {
    reader.releaseLock()
  }
}

/** Parsed chat events. An event that does not follow the contract is skipped. */
export async function* chatEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<ChatEvent> {
  for await (const raw of readEvents(body)) {
    let data: unknown
    try {
      data = JSON.parse(raw.data)
    } catch {
      continue
    }
    const parsed = chatEventSchema.safeParse({ event: raw.event, data })
    if (parsed.success) yield parsed.data
  }
}

// ------------------------------------------------------------------ the API

function signalOption(signal: AbortSignal | undefined): { signal?: AbortSignal } {
  return signal ? { signal } : {}
}

export function createAiApi(client: ApiClient) {
  return {
    status: (signal?: AbortSignal) =>
      client.request('/ai/status', aiStatusSchema, signalOption(signal)),
    score: (leadId: string, signal?: AbortSignal) =>
      client.request(`/ai/leads/${enc(leadId)}/score`, aiScoreSchema, {
        method: 'POST',
        ...signalOption(signal),
      }),
    followUp: (leadId: string, body: FollowUpInput, signal?: AbortSignal) =>
      client.request(`/ai/leads/${enc(leadId)}/follow-up`, followUpDraftSchema, {
        method: 'POST',
        body,
        ...signalOption(signal),
      }),
    chat: async (
      body: { readonly question: string; readonly conversation_id?: string | null },
      signal?: AbortSignal,
    ) =>
      chatEvents(
        await client.stream('/ai/chat', { method: 'POST', body, ...signalOption(signal) }),
      ),
    conversations: (signal?: AbortSignal) =>
      client.request('/ai/conversations', z.array(conversationSummarySchema), signalOption(signal)),
    conversation: (conversationId: string, signal?: AbortSignal) =>
      client.request(
        `/ai/conversations/${enc(conversationId)}`,
        conversationSchema,
        signalOption(signal),
      ),
  }
}

export const aiApi = createAiApi(appApiClient)
