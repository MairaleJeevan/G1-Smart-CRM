import { act, fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { LEAD, fakeCrm } from '@/test/fake-crm'
import { jsonResponse, renderApp, type FetchHandler } from '@/test/render-app'

import type { AIState } from '../../api/ai'

const T = '2026-12-10T10:00:00Z'

function status(
  state: AIState,
  deploymentEnabled = state !== 'disabled',
  ai: Record<string, unknown> = {},
) {
  return jsonResponse(200, {
    data: {
      state,
      deployment_enabled: deploymentEnabled,
      organization_enabled: state !== 'disabled',
      key_configured: state === 'ready',
      model: 'claude-opus-5-5',
      ...ai,
      features: ['scoring', 'followup', 'assistant'],
      tools: ['search_leads'],
      usage: { month: '2026-12', tokens_used: 1200, limit: 2_000_000, percent: 0.06 },
    },
    warnings: [],
  })
}

const SCORE = {
  lead_id: LEAD.id,
  score: 78,
  category: 'high',
  criteria: [
    { criterion: 'budget', rating: 'strong', reason: 'Budget of 4.5 lakh stated.' },
    { criterion: 'authority', rating: 'strong', reason: 'Decision maker.' },
    { criterion: 'need', rating: 'partial', reason: 'Fleet CRM need.' },
    { criterion: 'timeline', rating: 'strong', reason: 'One to three months.' },
    { criterion: 'fit', rating: 'unknown', reason: 'No profile set.' },
    { criterion: 'engagement', rating: 'weak', reason: 'One activity.' },
  ],
  explanation: 'A well qualified lead with a clear budget.',
  positive_factors: ['Clear budget'],
  negative_factors: ['Little engagement'],
  missing_information: ['Competitors'],
  recommended_action: { type: 'schedule_meeting', description: 'Book a demo this week.' },
  model: 'claude-opus-5-5',
  rubric_version: 'rubric-v1',
  prompt_version: 'scoring-v1',
  created_at: T,
  ai_generated: true,
}

const DRAFT = {
  draft_id: 'd-1',
  subject: 'Next steps for your fleet CRM',
  body: 'Hello Arjun,\n\nThank you for your time.',
  next_action: 'Call on Friday.',
  model: 'claude-opus-5-5',
  ai_generated: true,
}

/** An event-stream response delivered in several chunks, split mid-event on purpose. */
function sse(events: readonly (readonly [string, unknown])[]) {
  const text =
    ': keep-alive\n\n' +
    events.map(([event, data]) => `event: ${event}\ndata: ${JSON.stringify(data)}\n\n`).join('')
  const bytes = new TextEncoder().encode(text)
  const cut = Math.floor(bytes.length / 2)
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(bytes.slice(0, cut))
      controller.enqueue(bytes.slice(cut))
      controller.close()
    },
  })
  return new Response(body, { status: 200, headers: { 'Content-Type': 'text/event-stream' } })
}

const LINK = { type: 'lead', id: LEAD.id, label: 'Arjun Desai', visible: true, archived: false }

function aiBackend(state: AIState = 'ready', chat?: () => Response) {
  return fakeCrm((call) => {
    if (call.path === '/ai/status') return status(state)
    if (call.method === 'POST' && call.path === `/ai/leads/${LEAD.id}/score`) {
      return jsonResponse(200, { data: SCORE, warnings: [] })
    }
    if (call.method === 'POST' && call.path === `/ai/leads/${LEAD.id}/follow-up`) {
      return jsonResponse(200, { data: DRAFT, warnings: [] })
    }
    if (call.path === '/ai/conversations') return jsonResponse(200, { data: [], warnings: [] })
    if (call.method === 'POST' && call.path === '/ai/chat' && chat) return chat()
    return undefined
  })
}

/** Calls that run the AI (status and saved-conversation reads do not). */
const aiCalls = (backend: ReturnType<typeof fakeCrm>) =>
  backend.calls.filter((c) => c.path.startsWith('/ai/') && c.method === 'POST')

describe('AI Copilot', () => {
  it('explains that AI is off without making an AI call', async () => {
    const backend = aiBackend('disabled')
    renderApp('/copilot', backend.handler)

    expect(await screen.findByRole('heading', { name: 'AI is turned off' })).toBeVisible()
    expect(screen.getByText('G1CRM_AI_ENABLED=true')).toBeVisible()
    expect(screen.queryByRole('tab')).not.toBeInTheDocument()
    expect(aiCalls(backend)).toEqual([])
  })

  it('explains a missing API key without showing any key', async () => {
    const backend = aiBackend('not_configured')
    renderApp('/copilot', backend.handler)

    expect(
      await screen.findByRole('heading', { name: 'AI is enabled but not configured' }),
    ).toBeVisible()
    expect(screen.getByText('G1CRM_ANTHROPIC_API_KEY')).toBeVisible()
    expect(aiCalls(backend)).toEqual([])
  })

  it('scores a lead and shows the explained, labelled result', async () => {
    const user = userEvent.setup()
    const backend = aiBackend()
    renderApp('/copilot', backend.handler)

    const tabs = await screen.findByRole('tablist', { name: 'AI capabilities' })
    for (const name of [
      'Lead Intelligence',
      'Follow-up Assistant',
      'Sales Intelligence',
      'Reporting',
    ]) {
      expect(within(tabs).getByRole('tab', { name })).toBeVisible()
    }
    const panel = screen.getByRole('tabpanel', { name: 'Lead Intelligence' })
    await within(panel).findByRole('option', { name: /Arjun Desai/ })
    await user.selectOptions(within(panel).getByLabelText(/^Lead/), LEAD.id)
    await user.click(within(panel).getByRole('button', { name: 'Score with AI' }))

    expect(await screen.findByText('78')).toBeVisible()
    expect(screen.getByText('High potential')).toBeVisible()
    expect(screen.getByText(/AI generated · claude-opus-5-5/)).toBeVisible()
    const table = screen.getByRole('table', { name: 'Criteria ratings' })
    expect(within(table).getByRole('rowheader', { name: 'Budget' })).toBeVisible()
    expect(screen.getByText('Book a demo this week.')).toBeVisible()
    expect(aiCalls(backend)).toEqual([
      expect.objectContaining({ method: 'POST', path: `/ai/leads/${LEAD.id}/score` }),
    ])
  })

  it('preselects the lead given in the address (the link on the lead page)', async () => {
    renderApp(`/copilot?lead=${LEAD.id}`, aiBackend().handler)

    const panel = await screen.findByRole('tabpanel', { name: 'Lead Intelligence' })
    await within(panel).findByRole('option', { name: /Arjun Desai/ })
    expect(within(panel).getByLabelText<HTMLSelectElement>(/^Lead/).value).toBe(LEAD.id)
  })

  it('shows the server message when scoring fails', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm((call) => {
      if (call.path === '/ai/status') return status('ready')
      if (call.path.endsWith('/score')) {
        return jsonResponse(503, {
          error: {
            code: 'ai_unavailable',
            message: 'The AI service is not available right now.',
            details: [],
            reference_id: 'ref-ai',
          },
        })
      }
      return undefined
    })
    renderApp(`/copilot?lead=${LEAD.id}`, backend.handler)

    const panel = await screen.findByRole('tabpanel', { name: 'Lead Intelligence' })
    await within(panel).findByRole('option', { name: /Arjun Desai/ })
    await user.click(within(panel).getByRole('button', { name: 'Score with AI' }))

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('The AI service is not available right now.')
    expect(alert).toHaveTextContent('ref-ai')
  })

  it('drafts a follow-up and requires instructions for a custom purpose', async () => {
    const user = userEvent.setup()
    const backend = aiBackend()
    renderApp(`/copilot?lead=${LEAD.id}`, backend.handler)

    await user.click(await screen.findByRole('tab', { name: 'Follow-up Assistant' }))
    const panel = screen.getByRole('tabpanel', { name: 'Follow-up Assistant' })
    await within(panel).findByRole('option', { name: /Arjun Desai/ })
    await user.selectOptions(within(panel).getByLabelText('Purpose'), 'custom')
    const submit = within(panel).getByRole('button', { name: 'Draft with AI' })
    expect(submit).toBeDisabled()

    await user.type(within(panel).getByLabelText(/Extra instructions/), 'Mention the pilot.')
    await user.selectOptions(within(panel).getByLabelText('Tone'), 'formal')
    await user.click(submit)

    expect(await within(panel).findByText('Next steps for your fleet CRM')).toBeVisible()
    expect(within(panel).getByText('Call on Friday.')).toBeVisible()
    expect(within(panel).getByRole('button', { name: 'Copy draft' })).toBeVisible()
    expect(backend.calls.find((c) => c.path.endsWith('/follow-up'))?.body).toEqual({
      channel: 'email',
      purpose: 'custom',
      tone: 'formal',
      extra_instructions: 'Mention the pilot.',
    })
  })

  it('streams an assistant answer with progress, record links and escaped text', async () => {
    const user = userEvent.setup()
    const backend = aiBackend('ready', () =>
      sse([
        ['conversation', { conversation_id: 'c-1', question_message_id: 'm-1' }],
        ['progress', { stage: 'thinking', tool_calls_used: 0 }],
        ['progress', { stage: 'tool', tool: 'search_leads', tool_calls_used: 1 }],
        [
          'answer',
          {
            message_id: 'm-2',
            content:
              'Your best lead is [[1]].\n\n- **Budget** is clear\n- <img src=x onerror=alert(1)>\n\nUnknown [[7]] stays.',
            record_links: [LINK],
            model: 'claude-opus-5-5',
            ai_generated: true,
          },
        ],
        ['done', {}],
      ]),
    )
    renderApp('/copilot', backend.handler)

    await user.click(await screen.findByRole('tab', { name: 'Sales Intelligence' }))
    const panel = screen.getByRole('tabpanel', { name: 'Sales Intelligence' })
    await user.type(within(panel).getByLabelText('Your question'), 'Who is my best lead?{Enter}')

    const log = within(panel).getByRole('log', { name: 'Conversation' })
    expect(await within(log).findByRole('link', { name: 'Arjun Desai' })).toHaveAttribute(
      'href',
      `/leads/${LEAD.id}`,
    )
    expect(within(log).getByText('Who is my best lead?')).toBeVisible()
    expect(within(log).getByText('Budget').tagName).toBe('STRONG')
    expect(within(log).getByText('<img src=x onerror=alert(1)>')).toBeVisible()
    expect(log.querySelector('img')).toBeNull()
    expect(within(log).getByText(/Unknown \[\[7\]\] stays\./)).toBeVisible()
    expect(within(log).getByText('AI generated')).toBeVisible()
    expect(backend.calls.find((c) => c.path === '/ai/chat')?.body).toEqual({
      question: 'Who is my best lead?',
      conversation_id: null,
    })
  })

  it('sends the conversation ID with a follow-up question', async () => {
    const user = userEvent.setup()
    const answer = (id: string) =>
      sse([
        ['conversation', { conversation_id: 'c-1', question_message_id: `q-${id}` }],
        [
          'answer',
          {
            message_id: id,
            content: `Answer ${id}`,
            record_links: [],
            model: 'claude-opus-5-5',
            ai_generated: true,
          },
        ],
        ['done', {}],
      ])
    let count = 0
    const backend = aiBackend('ready', () => answer(String(++count)))
    renderApp('/copilot', backend.handler)

    await user.click(await screen.findByRole('tab', { name: 'Reporting' }))
    const panel = screen.getByRole('tabpanel', { name: 'Reporting' })
    await user.click(
      within(panel).getByRole('button', { name: 'What is the total value of open deals?' }),
    )
    expect(await within(panel).findByText('Answer 1')).toBeVisible()
    await user.type(within(panel).getByLabelText('Your question'), 'And last month?{Enter}')
    expect(await within(panel).findByText('Answer 2')).toBeVisible()

    const chats = backend.calls.filter((c) => c.path === '/ai/chat').map((c) => c.body)
    expect(chats).toEqual([
      { question: 'What is the total value of open deals?', conversation_id: null },
      { question: 'And last month?', conversation_id: 'c-1' },
    ])
  })

  it('shows an error event from the stream with its reference ID', async () => {
    const user = userEvent.setup()
    const backend = aiBackend('ready', () =>
      sse([
        ['conversation', { conversation_id: 'c-1', question_message_id: 'm-1' }],
        [
          'error',
          {
            code: 'question_too_broad',
            message: 'The question needs too much data. Narrow it down.',
            reference_id: 'ref-chat',
          },
        ],
        ['done', {}],
      ]),
    )
    renderApp('/copilot', backend.handler)

    await user.click(await screen.findByRole('tab', { name: 'Sales Intelligence' }))
    const panel = screen.getByRole('tabpanel', { name: 'Sales Intelligence' })
    await user.type(within(panel).getByLabelText('Your question'), 'Everything{Enter}')

    const alert = await within(panel).findByRole('alert')
    expect(alert).toHaveTextContent('The question needs too much data. Narrow it down.')
    expect(alert).toHaveTextContent('ref-chat')
    expect(within(panel).getByLabelText('Your question')).toBeEnabled()
  })
})

const LOCAL = { provider: 'ollama', model: 'qwen3:4b', key_configured: false }
const ANSWER = [
  ['conversation', { conversation_id: 'c-1', question_message_id: 'm-1' }],
  [
    'answer',
    {
      message_id: 'm-2',
      content: 'There are 9 open deals.',
      record_links: [],
      model: 'qwen3:4b',
      ai_generated: true,
    },
  ],
  ['done', {}],
] as const

/** A chat stream that reports progress and then stays open, like a slow local model. */
function slowChat() {
  let controller: ReadableStreamDefaultController<Uint8Array> | undefined
  const send = (event: string, data: unknown) =>
    controller?.enqueue(
      new TextEncoder().encode(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`),
    )
  const response = () => {
    const body = new ReadableStream<Uint8Array>({
      start(c) {
        controller = c
        send('progress', { stage: 'thinking', tool_calls_used: 0 })
      },
    })
    return new Response(body, { status: 200, headers: { 'Content-Type': 'text/event-stream' } })
  }
  return { response, send }
}

function localBackend(chat: () => Response = () => sse(ANSWER)) {
  return fakeCrm((call) => {
    if (call.path === '/ai/status') return status('ready', true, LOCAL)
    if (call.path === '/ai/conversations') return jsonResponse(200, { data: [], warnings: [] })
    if (call.path === '/ai/chat') return chat()
    return undefined
  })
}

/** Calls to `path` get no response until the browser cancels them, as with a real `fetch`. */
function hanging(path: string): FetchHandler {
  const backend = localBackend()
  return (url, init) =>
    url.includes(path)
      ? new Promise((_, reject) => {
          init?.signal?.addEventListener('abort', () => {
            reject(new DOMException('Aborted', 'AbortError'))
          })
        })
      : backend.handler(url, init)
}

async function openSales(user: ReturnType<typeof userEvent.setup>) {
  await user.click(await screen.findByRole('tab', { name: 'Sales Intelligence' }))
  return screen.getByRole('tabpanel', { name: 'Sales Intelligence' })
}

const QUESTION = 'How many open deals are there and what is their total pipeline value?'

describe('AI Copilot: the provider', () => {
  it('names a local model and never Anthropic', async () => {
    renderApp('/copilot', localBackend().handler)

    expect(await screen.findByText('Local Ollama: qwen3:4b')).toBeVisible()
    expect(document.body).not.toHaveTextContent(/anthropic|claude/i)
  })

  it.each([{}, { provider: 'claude' }])('does not call Claude local (%o)', async (ai) => {
    const backend = fakeCrm((call) =>
      call.path === '/ai/status' ? status('ready', true, ai) : undefined,
    )
    renderApp('/copilot', backend.handler)

    expect(await screen.findByText('Model: claude-opus-5-5')).toBeVisible()
    expect(document.body).not.toHaveTextContent(/ollama|local/i)
  })
})

describe('AI Copilot: suggested questions', () => {
  it('suits an Org Admin who owns no records', async () => {
    const user = userEvent.setup()
    renderApp('/copilot', localBackend().handler)

    const sales = await openSales(user)
    expect(within(sales).getByRole('button', { name: QUESTION })).toBeVisible()
    await user.click(screen.getByRole('tab', { name: 'Reporting' }))
    const reporting = screen.getByRole('tabpanel', { name: 'Reporting' })
    expect(
      within(reporting).getByRole('button', {
        name: 'What is the total value of our open pipeline?',
      }),
    ).toBeVisible()
    expect(screen.queryByRole('button', { name: /\bmy\b/i })).not.toBeInTheDocument()
  })
})

describe('AI Copilot: waiting and cancelling', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it('counts the time and explains that a local model is slow', async () => {
    const user = userEvent.setup()
    renderApp('/copilot', localBackend(slowChat().response).handler)
    const panel = await openSales(user)

    vi.useFakeTimers({ toFake: ['Date', 'setInterval', 'clearInterval'] })
    fireEvent.click(within(panel).getByRole('button', { name: QUESTION }))
    const timer = await within(panel).findByRole('timer', { name: 'Elapsed time' })
    expect(timer).toHaveTextContent('0:00')
    act(() => {
      vi.advanceTimersByTime(65_000)
    })

    expect(timer).toHaveTextContent('1:05')
    expect(within(panel).getByText(/runs locally on this computer/)).toBeVisible()
    expect(await within(panel).findByText('Thinking…')).toBeVisible()
  })

  it('cancels a question, ignores late events and can ask it again', async () => {
    const user = userEvent.setup()
    const slow = slowChat()
    let chats = 0
    const backend = localBackend(() => (++chats === 1 ? slow.response() : sse(ANSWER)))
    renderApp('/copilot', backend.handler)
    const panel = await openSales(user)
    await user.click(within(panel).getByRole('button', { name: QUESTION }))
    await within(panel).findByText('Thinking…')

    await user.click(within(panel).getByRole('button', { name: 'Cancel' }))

    expect(await within(panel).findByText('Cancelled. No answer was received.')).toBeVisible()
    expect(within(panel).queryByRole('timer')).not.toBeInTheDocument()
    expect(within(panel).queryByRole('alert')).not.toBeInTheDocument()
    expect(within(panel).getByLabelText('Your question')).toBeEnabled()
    await act(async () => {
      slow.send('answer', { ...ANSWER[1][1], content: 'Too late.' })
      await Promise.resolve()
    })
    expect(within(panel).queryByText('Too late.')).not.toBeInTheDocument()

    await user.click(within(panel).getByRole('button', { name: 'Ask again' }))

    expect(await within(panel).findByText('There are 9 open deals.')).toBeVisible()
    expect(within(panel).getAllByText(QUESTION)).toHaveLength(1)
    expect(within(panel).queryByText(/Cancelled/)).not.toBeInTheDocument()
    expect(within(panel).queryByRole('button', { name: 'Ask again' })).not.toBeInTheDocument()
  })

  it('cancels before the server has answered at all', async () => {
    const user = userEvent.setup()
    renderApp('/copilot', hanging('/ai/chat'))
    const panel = await openSales(user)
    await user.click(within(panel).getByRole('button', { name: QUESTION }))

    await user.click(await within(panel).findByRole('button', { name: 'Cancel' }))

    expect(await within(panel).findByText('Cancelled. No answer was received.')).toBeVisible()
    expect(within(panel).getByLabelText('Your question')).toBeEnabled()
  })

  it.each([
    ['an error event', () => sse([['error', { code: 'ai_unavailable', message: 'Not now.' }]])],
    ['a connection that ends early', () => sse([ANSWER[0]])],
  ])('offers to ask again after %s', async (_, failed) => {
    const user = userEvent.setup()
    let chats = 0
    renderApp('/copilot', localBackend(() => (++chats === 1 ? failed() : sse(ANSWER))).handler)
    const panel = await openSales(user)
    await user.click(within(panel).getByRole('button', { name: QUESTION }))

    expect(await within(panel).findByRole('alert')).toBeVisible()
    await user.click(within(panel).getByRole('button', { name: 'Ask again' }))

    expect(await within(panel).findByText('There are 9 open deals.')).toBeVisible()
    expect(within(panel).queryByRole('alert')).not.toBeInTheDocument()
  })

  it.each([
    ['Lead Intelligence', 'Score with AI'],
    ['Follow-up Assistant', 'Draft with AI'],
  ])('cancels a request in %s', async (tab, action) => {
    const user = userEvent.setup()
    const { fetchMock } = renderApp(`/copilot?lead=${LEAD.id}`, hanging('/ai/leads/'))
    await user.click(await screen.findByRole('tab', { name: tab }))
    const panel = screen.getByRole('tabpanel', { name: tab })
    await within(panel).findByRole('option', { name: /Arjun Desai/ })
    await user.click(within(panel).getByRole('button', { name: action }))
    expect(await within(panel).findByRole('timer')).toBeVisible()

    await user.click(within(panel).getByRole('button', { name: 'Cancel' }))

    expect(await within(panel).findByText(/^Cancelled\./)).toBeVisible()
    await waitFor(() => {
      expect(within(panel).getByRole('button', { name: action })).toBeEnabled()
    })
    expect(within(panel).queryByRole('alert')).not.toBeInTheDocument()
    const request = fetchMock.mock.calls.find(([url]) => url.includes('/ai/leads/'))
    expect(request?.[1]?.signal?.aborted).toBe(true)
  })
})
