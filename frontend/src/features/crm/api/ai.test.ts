import { describe, expect, it } from 'vitest'

import { parseBlocks } from '../pages/copilot/answer-grammar'
import { chatEvents, readEvents } from './ai'

function streamOf(...chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder()
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk))
      controller.close()
    },
  })
}

async function collect<T>(events: AsyncIterable<T>): Promise<T[]> {
  const out: T[] = []
  for await (const event of events) out.push(event)
  return out
}

describe('readEvents', () => {
  it('splits events across chunks, skips comments and joins data lines', async () => {
    const events = await collect(
      readEvents(
        streamOf(
          ': keep-alive\n\nevent: a\nda',
          'ta: 1\ndata: 2\n\nevent: b\r\n',
          'data: x\r\n\r\n',
        ),
      ),
    )

    expect(events).toEqual([
      { event: 'a', data: '1\n2' },
      { event: 'b', data: 'x' },
    ])
  })

  it('handles a CRLF split between chunks and a last event without a blank line', async () => {
    const events = await collect(readEvents(streamOf('event: a\r', '\ndata: 1\r', '\n\r\ndata: 2')))

    expect(events).toEqual([
      { event: 'a', data: '1' },
      { event: 'message', data: '2' },
    ])
  })
})

describe('chatEvents', () => {
  it('keeps contract events and skips unknown or malformed ones', async () => {
    const events = await collect(
      chatEvents(
        streamOf(
          'event: progress\ndata: {"stage":"thinking","tool_calls_used":0}\n\n',
          'event: mystery\ndata: {}\n\n',
          'event: answer\ndata: not json\n\n',
          'event: done\ndata: {}\n\n',
        ),
      ),
    )

    expect(events.map((e) => e.event)).toEqual(['progress', 'done'])
  })
})

describe('parseBlocks', () => {
  it('reads paragraphs and one level of bullet and numbered lists', () => {
    expect(parseBlocks('Intro line\nsecond line\n\n- a\n- b\n1. one\n2. two\nAfter')).toEqual([
      { kind: 'paragraph', lines: ['Intro line', 'second line'] },
      { kind: 'bullets', items: ['a', 'b'] },
      { kind: 'numbers', items: ['one', 'two'] },
      { kind: 'paragraph', lines: ['After'] },
    ])
  })
})
