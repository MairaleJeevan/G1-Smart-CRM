import { History, MessageSquarePlus, RotateCw, SendHorizontal } from 'lucide-react'
import { useId, useState, type KeyboardEvent, type SyntheticEvent } from 'react'

import { Button } from '@/components/ui/button'
import { Card, CardBody, CardHeader } from '@/components/ui/card'
import { Textarea } from '@/components/ui/input'
import { cn } from '@/lib/utils'

import type { ChatMessage } from '../../api/ai'
import { useConversations, type useChat } from '../../api/ai-hooks'
import { formatDateTime } from '../../format'
import { FormAlert } from '../../ui/form'
import { AnswerText } from './AnswerText'
import { AiGeneratedLabel, AiWaiting, Hint } from './shared'

const MAX_QUESTION = 1000

type Chat = ReturnType<typeof useChat>

interface ChatPanelProps {
  readonly chat: Chat
  readonly title: string
  readonly description: string
  readonly suggestions: readonly string[]
  readonly local: boolean
}

/**
 * Sales Intelligence and Reporting: questions answered by the assistant from read-only CRM
 * tools (LLD 3.8.19, AIAS). The assistant can read, never change, CRM records.
 */
export function ChatPanel({ chat, title, description, suggestions, local }: ChatPanelProps) {
  const [question, setQuestion] = useState('')
  const inputId = useId()

  const send = (text: string) => {
    const trimmed = text.trim()
    if (!trimmed || chat.busy) return
    setQuestion('')
    void chat.ask(trimmed)
  }
  const last = chat.messages.at(-1)
  const unanswered = !chat.busy && last?.role === 'user' ? last.content : null
  const submit = (event: SyntheticEvent) => {
    event.preventDefault()
    send(question)
  }
  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      send(question)
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_18rem]">
      <Card className="flex min-h-[28rem] flex-col">
        <CardHeader
          title={title}
          description={description}
          action={
            <Button variant="outline" size="sm" onClick={chat.reset} disabled={chat.busy}>
              <MessageSquarePlus aria-hidden="true" />
              New chat
            </Button>
          }
        />
        <CardBody className="flex flex-1 flex-col gap-4">
          <div
            className="flex flex-1 flex-col gap-4"
            role="log"
            aria-live="polite"
            aria-label="Conversation"
          >
            {chat.messages.length === 0 && !chat.busy ? (
              <div className="flex flex-col gap-3">
                <p className="text-sm text-muted-foreground">Try one of these:</p>
                <div className="flex flex-wrap gap-2">
                  {suggestions.map((s) => (
                    <Button
                      key={s}
                      variant="outline"
                      size="sm"
                      className="h-auto py-1.5 text-left whitespace-normal"
                      onClick={() => {
                        send(s)
                      }}
                    >
                      {s}
                    </Button>
                  ))}
                </div>
              </div>
            ) : null}
            {chat.messages.map((message) => (
              <MessageBubble key={message.id} message={message} />
            ))}
            {chat.progress ? (
              chat.canCancel ? (
                <AiWaiting label={chat.progress} local={local} onCancel={chat.cancel} />
              ) : (
                <p className="text-sm text-muted-foreground" role="status">
                  {chat.progress}
                </p>
              )
            ) : null}
            {chat.error ? (
              <FormAlert>
                <p>{chat.error.message}</p>
                {chat.error.referenceId ? (
                  <p className="mt-1 text-xs">
                    Reference ID: <span className="font-mono">{chat.error.referenceId}</span>
                  </p>
                ) : null}
              </FormAlert>
            ) : null}
            {chat.cancelled ? (
              <p role="status" className="text-sm text-muted-foreground">
                Cancelled. No answer was received.
              </p>
            ) : null}
            {unanswered && (chat.error ?? chat.cancelled) ? (
              <Button
                variant="outline"
                size="sm"
                className="self-start"
                onClick={() => {
                  send(unanswered)
                }}
              >
                <RotateCw aria-hidden="true" />
                Ask again
              </Button>
            ) : null}
          </div>

          <form className="flex flex-col gap-2" onSubmit={submit}>
            <label htmlFor={inputId} className="sr-only">
              Your question
            </label>
            <div className="flex items-end gap-2">
              <Textarea
                id={inputId}
                rows={2}
                maxLength={MAX_QUESTION}
                placeholder="Ask about your leads, deals, tasks or performance…"
                value={question}
                onChange={(e) => {
                  setQuestion(e.target.value)
                }}
                onKeyDown={onKeyDown}
                disabled={chat.busy}
              />
              <Button type="submit" disabled={chat.busy || !question.trim()}>
                <SendHorizontal aria-hidden="true" />
                Ask
              </Button>
            </div>
            <Hint>
              Answers come from CRM records you can see, through read-only tools. The assistant
              cannot change records. Check important figures in the CRM.
            </Hint>
          </form>
        </CardBody>
      </Card>
      <RecentConversations chat={chat} />
    </div>
  )
}

function MessageBubble({ message }: { readonly message: ChatMessage }) {
  if (message.role === 'user') {
    return (
      <div className="ml-auto max-w-[85%] rounded-lg bg-primary px-4 py-2.5 text-sm whitespace-pre-wrap text-primary-foreground">
        <span className="sr-only">You asked: </span>
        {message.content}
      </div>
    )
  }
  return (
    <article className="max-w-[95%] rounded-lg border border-border bg-muted/30 px-4 py-3">
      <div className="mb-2">
        <AiGeneratedLabel />
      </div>
      <AnswerText text={message.content} links={message.record_links} />
    </article>
  )
}

function RecentConversations({ chat }: { readonly chat: Chat }) {
  const conversations = useConversations()
  const items = conversations.data ?? []
  return (
    <Card>
      <CardHeader title="Recent conversations" description="Private to you. Kept in memory." />
      <CardBody>
        {conversations.isError ? (
          <p className="text-sm text-muted-foreground">Conversations could not be loaded.</p>
        ) : items.length === 0 ? (
          <p className="text-sm text-muted-foreground">No conversations yet.</p>
        ) : (
          <ul className="flex flex-col gap-1">
            {items.map((c) => (
              <li key={c.id}>
                <button
                  type="button"
                  disabled={chat.busy}
                  onClick={() => void chat.open(c.id)}
                  className={cn(
                    'flex w-full items-start gap-2 rounded-md px-2 py-1.5 text-left text-sm hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none disabled:opacity-50',
                    chat.conversationId === c.id && 'bg-accent',
                  )}
                >
                  <History aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
                  <span className="min-w-0">
                    <span className="block truncate font-medium text-foreground">{c.title}</span>
                    <span className="block text-xs text-muted-foreground">
                      {formatDateTime(c.last_message_at)}
                    </span>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </CardBody>
    </Card>
  )
}
