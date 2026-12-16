/**
 * Minimal fetch wrapper for the G1 Smart CRM API (LLD Section 3).
 *
 * What it does:
 * - prefixes every path with `/api/v1` on the SPA's own origin (no CORS, D3-40), or with
 *   another same-origin base path given to `createApiClient` (the demo endpoints);
 * - sends and accepts JSON (LLD 3.3.1), never caches (LLD 3.7 item 8), never follows
 *   redirects (LLD 3.2: the API sends none);
 * - validates the success envelope and the expected `data` with a Zod schema;
 * - turns every failure into an `ApiError`, with the ERR-01 code, details and
 *   reference ID when present (UI-03).
 *
 * Authentication (LLD 3.10.1, approved Section 3): when the client is given a
 * `SessionHooks`, it sends the in-memory access token as `Authorization: Bearer …`. On a
 * 401 it asks the session layer for one refresh and repeats the request once (LLD 7.8.4:
 * the API refuses authentication before any work, so a write is never applied twice).
 * A 401 that remains is reported to `onUnauthorized`, which ends the session.
 * The token never touches storage (HLD 10.1, ADR-08). Without hooks (the demo endpoints)
 * no credential header is sent.
 */
import type { z } from 'zod'

import {
  API_BASE_PATH,
  successEnvelopeSchema,
  errorBodySchema,
  type ApiWarning,
  type PageMeta,
} from './contract'
import { ApiError, CLIENT_ERROR_CODES } from './errors'

export type HttpMethod = 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'

/** Query values. Arrays repeat the parameter, as LLD 3.6 requires for multi-value filters. */
export type QueryValue = string | number | boolean | readonly (string | number)[] | undefined
export type Query = Readonly<Record<string, QueryValue>>

export interface RequestOptions {
  readonly method?: HttpMethod
  readonly query?: Query
  readonly body?: unknown
  readonly signal?: AbortSignal
  /** Extra headers, for example `X-CSRF-Token` on refresh and logout (LLD 3.10.1). */
  readonly headers?: Readonly<Record<string, string>>
}

/** How an authenticated client reads the access token and reports a lost session. */
export interface SessionHooks {
  /** The current access token, or `null` when there is none. Memory only. */
  readonly accessToken: () => string | null
  /**
   * Who is signed in now. A 401 for a request sent as someone else says nothing about the
   * current session: it neither refreshes, repeats the request, nor ends that session.
   */
  readonly principal?: () => string | null
  /** Called with a 401 answer that a refresh did not cure (LLD 3.4, 7.8.4). */
  readonly onUnauthorized?: (error: ApiError) => void
  /** Called with every 403, so the session can refetch its permissions (LLD 7.9.2). */
  readonly onForbidden?: (error: ApiError) => void
  /**
   * Refresh the access token after a 401 (single flight, LLD 7.8.3). `retry`: send the
   * request again once; `changed`: the principal changed meanwhile (7.8.7), so the request
   * is dropped; `failed`: the session has ended.
   */
  readonly refresh?: () => Promise<'retry' | 'changed' | 'failed'>
}

export interface ApiResult<T> {
  readonly data: T
  readonly meta: PageMeta | undefined
  readonly warnings: readonly ApiWarning[]
}

export interface ApiClient {
  /** A request answered with the success envelope (200, 201 or 202). */
  request<S extends z.ZodType>(
    path: string,
    schema: S,
    options?: RequestOptions,
  ): Promise<ApiResult<z.infer<S>>>
  /** A request answered with 204 No Content. */
  requestNoContent(path: string, options?: RequestOptions): Promise<void>
  /**
   * A request answered with `text/event-stream` (the AI assistant, LLD 3.8.19): resolves to
   * the open body. A failure before the stream opens is an ordinary ERR-01 `ApiError`.
   */
  stream(path: string, options?: RequestOptions): Promise<ReadableStream<Uint8Array>>
  /**
   * A request answered with a CSV file (LLD 7.6.4). It is fetched, not linked, because the
   * API needs the bearer header.
   */
  download(path: string, options?: RequestOptions): Promise<Blob>
}

type FetchFn = (input: string, init: RequestInit) => Promise<Response>

export function buildUrl(path: string, query?: Query, basePath: string = API_BASE_PATH): string {
  if (
    !path.startsWith('/') ||
    path.startsWith('/api/') ||
    path.startsWith(`${basePath}/`) ||
    path.includes('..')
  ) {
    throw new Error(`API paths are relative to ${basePath} and start with "/"`)
  }
  const params = new URLSearchParams()
  for (const [name, value] of Object.entries(query ?? {})) {
    if (value === undefined) continue
    const values = Array.isArray(value) ? value : [value]
    for (const item of values) params.append(name, String(item))
  }
  const search = params.toString()
  return `${basePath}${path}${search ? `?${search}` : ''}`
}

/** A cancelled request (TanStack Query cancels on unmount). Checked by name: realm-safe. */
function isAbortError(error: unknown): boolean {
  return (
    typeof error === 'object' && error !== null && 'name' in error && error.name === 'AbortError'
  )
}

function isJson(response: Response): boolean {
  return (response.headers.get('content-type') ?? '').toLowerCase().startsWith('application/json')
}

async function readJson(response: Response): Promise<unknown> {
  try {
    return (await response.json()) as unknown
  } catch {
    return undefined
  }
}

function unexpected(response: Response, message: string): ApiError {
  return new ApiError(
    response.status,
    CLIENT_ERROR_CODES.unexpectedResponse,
    message,
    [],
    response.headers.get('x-request-id'),
  )
}

async function toApiError(response: Response): Promise<ApiError> {
  const body = isJson(response) ? await readJson(response) : undefined
  const parsed = errorBodySchema.safeParse(body)
  if (!parsed.success) {
    return unexpected(response, 'The server returned an unexpected response.')
  }
  const { code, message, details, reference_id } = parsed.data.error
  return new ApiError(response.status, code, message, details, reference_id)
}

/** `basePath` must be a same-origin path; it defaults to the production `/api/v1`. */
export function createApiClient(
  fetchFn: FetchFn = (input, init) => fetch(input, init),
  basePath: string = API_BASE_PATH,
  session?: SessionHooks,
): ApiClient {
  async function attempt(path: string, options: RequestOptions, accept: string): Promise<Response> {
    const headers = new Headers({ Accept: accept })
    for (const [name, value] of Object.entries(options.headers ?? {})) headers.set(name, value)
    // An explicit Authorization header (the session layer's own "me" check) wins.
    const token = headers.has('Authorization') ? null : (session?.accessToken() ?? null)
    if (token) headers.set('Authorization', `Bearer ${token}`)
    const init: RequestInit = {
      method: options.method ?? 'GET',
      headers,
      credentials: 'same-origin',
      cache: 'no-store',
      redirect: 'error',
    }
    if (options.body !== undefined) {
      headers.set('Content-Type', 'application/json; charset=utf-8')
      init.body = JSON.stringify(options.body)
    }
    if (options.signal) init.signal = options.signal
    try {
      return await fetchFn(buildUrl(path, options.query, basePath), init)
    } catch (error) {
      if (isAbortError(error)) throw error
      throw new ApiError(0, CLIENT_ERROR_CODES.network, 'The server could not be reached.')
    }
  }

  /** Authentication calls and explicit-token calls are never refreshed and retried. */
  const mayRefresh = (path: string, options: RequestOptions) =>
    Boolean(session?.refresh) &&
    !path.startsWith('/auth/') &&
    !Object.keys(options.headers ?? {}).some((name) => name.toLowerCase() === 'authorization')

  async function send(
    path: string,
    options: RequestOptions,
    accept = 'application/json',
  ): Promise<Response> {
    const sentAs = session?.principal?.()
    const changed = () =>
      new ApiError(
        0,
        CLIENT_ERROR_CODES.sessionChanged,
        'The signed-in account changed in another tab.',
      )
    let response = await attempt(path, options, accept)
    if (response.status === 401 && session?.principal?.() !== sentAs) throw changed()
    if (response.status === 401 && session?.refresh && mayRefresh(path, options)) {
      const outcome = await session.refresh()
      if (outcome === 'changed') throw changed()
      if (outcome === 'retry') response = await attempt(path, options, accept)
      if (response.status === 401 && session.principal?.() !== sentAs) throw changed()
    }
    if (!response.ok) {
      const error = await toApiError(response)
      if (response.status === 401) session?.onUnauthorized?.(error)
      if (response.status === 403) session?.onForbidden?.(error)
      throw error
    }
    return response
  }

  return {
    async request(path, schema, options = {}) {
      const response = await send(path, options)
      if (response.status === 204 || !isJson(response)) {
        throw unexpected(response, 'The server returned no data.')
      }
      const envelope = successEnvelopeSchema.safeParse(await readJson(response))
      const data = envelope.success ? schema.safeParse(envelope.data.data) : undefined
      if (!envelope.success || !data?.success) {
        throw unexpected(response, 'The server returned data in an unexpected format.')
      }
      return {
        data: data.data,
        meta: envelope.data.meta,
        warnings: envelope.data.warnings,
      }
    },

    async requestNoContent(path, options = {}) {
      const response = await send(path, options)
      if (response.status !== 204) {
        throw unexpected(response, 'The server returned an unexpected response.')
      }
    },

    async stream(path, options = {}) {
      const response = await send(path, options, 'text/event-stream')
      const type = (response.headers.get('content-type') ?? '').toLowerCase()
      if (!type.startsWith('text/event-stream') || !response.body) {
        throw unexpected(response, 'The server returned an unexpected response.')
      }
      return response.body
    },

    async download(path, options = {}) {
      const response = await send(path, options, 'text/csv')
      const type = (response.headers.get('content-type') ?? '').toLowerCase()
      if (!type.startsWith('text/csv')) {
        throw unexpected(response, 'The server returned an unexpected response.')
      }
      return response.blob()
    },
  }
}

/** The application's client. Tests create their own with a fake `fetch`. */
export const apiClient = createApiClient()
