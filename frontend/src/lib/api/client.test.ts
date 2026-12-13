import { describe, expect, it, vi } from 'vitest'
import { z } from 'zod'

import { buildUrl, createApiClient } from './client'
import { ApiError, CLIENT_ERROR_CODES } from './errors'

function jsonResponse(status: number, body: unknown, headers: Record<string, string> = {}) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json', ...headers },
  })
}

/** A client whose fetch resolves with `response`, or rejects with `{ rejectWith }`. */
function clientReturning(response: Response | { readonly rejectWith: Error }) {
  const fetchFn = vi.fn<(input: string, init: RequestInit) => Promise<Response>>(() =>
    response instanceof Response ? Promise.resolve(response) : Promise.reject(response.rejectWith),
  )
  return { client: createApiClient(fetchFn), fetchFn }
}

async function rejectionOf(promise: Promise<unknown>): Promise<ApiError> {
  const error: unknown = await promise.then(
    () => undefined,
    (reason: unknown) => reason,
  )
  expect(error).toBeInstanceOf(ApiError)
  return error as ApiError
}

const itemSchema = z.object({ id: z.string() })

describe('buildUrl', () => {
  it('prefixes the API base path and repeats multi-value parameters (LLD 3.6)', () => {
    expect(buildUrl('/leads', { status: ['new', 'contacted'], page: 2, q: undefined })).toBe(
      '/api/v1/leads?status=new&status=contacted&page=2',
    )
  })

  it.each(['leads', '/api/v1/leads', '/leads/../users'])('rejects the path %s', (path) => {
    expect(() => buildUrl(path)).toThrow()
  })
})

describe('createApiClient', () => {
  it('returns data, meta and warnings from the success envelope (LLD 3.3.2)', async () => {
    const meta = { page: 1, page_size: 25, total_items: 1, total_pages: 1 }
    const { client } = clientReturning(
      jsonResponse(200, { data: [{ id: 'a', unknown_field: true }], meta, warnings: [] }),
    )

    const result = await client.request('/things', z.array(itemSchema))

    expect(result).toEqual({ data: [{ id: 'a' }], meta, warnings: [] })
  })

  it('sends same-origin, uncached, non-redirecting requests without an Authorization header', async () => {
    const { client, fetchFn } = clientReturning(
      jsonResponse(201, { data: { id: 'a' }, warnings: [] }),
    )

    await client.request('/things', itemSchema, { method: 'POST', body: { name: 'x' } })

    const [url, init] = fetchFn.mock.calls[0] ?? []
    expect(url).toBe('/api/v1/things')
    expect(init).toMatchObject({
      method: 'POST',
      credentials: 'same-origin',
      cache: 'no-store',
      redirect: 'error',
      body: '{"name":"x"}',
    })
    const headers = new Headers(init?.headers)
    expect(headers.get('Content-Type')).toBe('application/json; charset=utf-8')
    expect(headers.has('Authorization')).toBe(false)
  })

  it('turns an ERR-01 body into an ApiError with its reference ID (UI-03)', async () => {
    const { client } = clientReturning(
      jsonResponse(422, {
        error: {
          code: 'validation_failed',
          message: 'Some fields are invalid.',
          details: [{ field: 'email', code: 'invalid_email', message: 'Enter a valid email.' }],
          reference_id: 'req-123',
        },
      }),
    )

    const error = await rejectionOf(client.request('/things', itemSchema))

    expect(error).toMatchObject({
      status: 422,
      code: 'validation_failed',
      referenceId: 'req-123',
      details: [{ field: 'email', code: 'invalid_email', message: 'Enter a valid email.' }],
    })
    expect(error.isClientError).toBe(true)
  })

  it('reports a non-JSON error with the X-Request-ID header', async () => {
    const { client } = clientReturning(
      new Response('<html>Bad gateway</html>', {
        status: 502,
        headers: { 'Content-Type': 'text/html', 'X-Request-ID': 'req-502' },
      }),
    )

    const error = await rejectionOf(client.request('/things', itemSchema))

    expect(error).toMatchObject({
      status: 502,
      code: CLIENT_ERROR_CODES.unexpectedResponse,
      referenceId: 'req-502',
    })
    expect(error.isClientError).toBe(false)
  })

  it('rejects a success body that does not match the expected schema', async () => {
    const { client } = clientReturning(jsonResponse(200, { data: { id: 7 }, warnings: [] }))

    const error = await rejectionOf(client.request('/things', itemSchema))

    expect(error.code).toBe(CLIENT_ERROR_CODES.unexpectedResponse)
  })

  it('reports a network failure as a client network error', async () => {
    const { client } = clientReturning({ rejectWith: new TypeError('Failed to fetch') })

    const error = await rejectionOf(client.request('/things', itemSchema))

    expect(error).toMatchObject({ status: 0, code: CLIENT_ERROR_CODES.network })
  })

  it('lets an abort through unchanged', async () => {
    const abort = new DOMException('Aborted', 'AbortError')
    const { client } = clientReturning({ rejectWith: abort })

    await expect(client.request('/things', itemSchema)).rejects.toBe(abort)
  })

  it('accepts 204 for requestNoContent and refuses anything else', async () => {
    const ok = clientReturning(new Response(null, { status: 204 }))
    await expect(
      ok.client.requestNoContent('/things/a', { method: 'DELETE' }),
    ).resolves.toBeUndefined()

    const notEmpty = clientReturning(jsonResponse(200, { data: null, warnings: [] }))
    const error = await rejectionOf(notEmpty.client.requestNoContent('/things/a'))
    expect(error.code).toBe(CLIENT_ERROR_CODES.unexpectedResponse)
  })
})

describe('success envelope', () => {
  it('requires the data and warnings members', async () => {
    for (const body of [{ warnings: [] }, { data: { id: 'a' } }]) {
      const { client } = clientReturning(jsonResponse(200, body))
      const error = await rejectionOf(client.request('/things', itemSchema))
      expect(error.code).toBe(CLIENT_ERROR_CODES.unexpectedResponse)
    }
  })
})

describe('base path', () => {
  it('sends requests under another same-origin base path, such as the demo endpoints', async () => {
    const fetchFn = vi.fn<(input: string, init: RequestInit) => Promise<Response>>(() =>
      Promise.resolve(jsonResponse(200, { data: { id: 'a' }, warnings: [] })),
    )
    const client = createApiClient(fetchFn, '/demo/api/v1')

    await client.request('/leads', itemSchema, { query: { status: ['new', 'lost'] } })

    expect(fetchFn.mock.calls[0]?.[0]).toBe('/demo/api/v1/leads?status=new&status=lost')
  })

  it('rejects a path that repeats the base path', () => {
    expect(() => buildUrl('/demo/api/v1/leads', undefined, '/demo/api/v1')).toThrow()
  })
})

describe('stream', () => {
  it('asks for an event stream and resolves to the open body', async () => {
    const { client, fetchFn } = clientReturning(
      new Response('event: done\ndata: {}\n\n', {
        status: 200,
        headers: { 'Content-Type': 'text/event-stream; charset=utf-8' },
      }),
    )

    const body = await client.stream('/ai/chat', { method: 'POST', body: { question: 'Hi' } })

    expect(await new Response(body).text()).toBe('event: done\ndata: {}\n\n')
    const init = fetchFn.mock.calls[0]?.[1]
    expect(new Headers(init?.headers).get('Accept')).toBe('text/event-stream')
    expect(init?.body).toBe('{"question":"Hi"}')
  })

  it('turns an ERR-01 answer before the stream opens into an ApiError', async () => {
    const { client } = clientReturning(
      jsonResponse(403, {
        error: { code: 'ai_disabled', message: 'AI is off.', details: [], reference_id: 'ref-1' },
      }),
    )

    const error = await rejectionOf(client.stream('/ai/chat', { method: 'POST' }))

    expect(error.code).toBe('ai_disabled')
  })

  it('rejects a success that is not an event stream', async () => {
    const { client } = clientReturning(jsonResponse(200, { data: {}, warnings: [] }))

    const error = await rejectionOf(client.stream('/ai/chat'))

    expect(error.code).toBe(CLIENT_ERROR_CODES.unexpectedResponse)
  })
})
