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
 * What it deliberately does not do yet: authentication. No `Authorization` header and
 * no refresh or CSRF handling are added until LLD Section 4 is approved. The access
 * token will then be attached here, from memory only (HLD 10.1, ADR-08).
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
   * A file download (for example the CSV export, LLD 3.8.13): resolves to the body and the
   * file name of its `Content-Disposition`. A failure is an ordinary ERR-01 `ApiError`, so
   * the UI can show it with its reference ID instead of saving an error body as a file.
   */
  download(path: string, accept: string, options?: RequestOptions): Promise<DownloadedFile>
}

export interface DownloadedFile {
  readonly blob: Blob
  /** From `Content-Disposition`, or `null` when the response names no file. */
  readonly filename: string | null
}

/** The `filename` of a `Content-Disposition` header (quoted or plain); no path parts. */
export function dispositionFilename(header: string | null): string | null {
  const match = /filename\s*=\s*(?:"([^"]*)"|([^;\s]+))/i.exec(header ?? '')
  const name = (match?.[1] ?? match?.[2] ?? '').split(/[\\/]/).pop()?.trim() ?? ''
  return name.length > 0 ? name : null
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
): ApiClient {
  async function send(
    path: string,
    options: RequestOptions,
    accept = 'application/json',
  ): Promise<Response> {
    const headers = new Headers({ Accept: accept })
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

    let response: Response
    try {
      response = await fetchFn(buildUrl(path, options.query, basePath), init)
    } catch (error) {
      if (isAbortError(error)) throw error
      throw new ApiError(0, CLIENT_ERROR_CODES.network, 'The server could not be reached.')
    }
    if (!response.ok) throw await toApiError(response)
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

    async download(path, accept, options = {}) {
      const response = await send(path, options, accept)
      const type = (response.headers.get('content-type') ?? '').toLowerCase()
      const expected = accept.toLowerCase().split(';')[0]?.trim() ?? ''
      if (response.status === 204 || !type.startsWith(expected)) {
        throw unexpected(response, 'The server returned an unexpected response.')
      }
      return {
        blob: await response.blob(),
        filename: dispositionFilename(response.headers.get('content-disposition')),
      }
    },
  }
}

/** The application's client. Tests create their own with a fake `fetch`. */
export const apiClient = createApiClient()
