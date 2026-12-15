import type { ErrorDetail } from './contract'

/**
 * Codes produced by this client, never by the API. They are kept apart from the API's
 * error codes (LLD 3.4) so a UI message can never be mistaken for a server decision.
 */
export const CLIENT_ERROR_CODES = {
  /** The request did not reach the API (offline, DNS, connection reset). */
  network: 'client_network_error',
  /** The API answered with a body that does not follow LLD 3.3.2 or 3.4. */
  unexpectedResponse: 'client_unexpected_response',
  /** The signed-in principal changed in another tab while the request waited (LLD 7.8.7). */
  sessionChanged: 'client_session_changed',
} as const

/**
 * An API call that did not succeed. `code`, `details` and `referenceId` come from the
 * ERR-01 body when the API sent one. `referenceId` is shown to the user (UI-03).
 */
export class ApiError extends Error {
  override readonly name = 'ApiError'

  readonly status: number
  readonly code: string
  readonly details: readonly ErrorDetail[]
  readonly referenceId: string | null

  constructor(
    status: number,
    code: string,
    message: string,
    details: readonly ErrorDetail[] = [],
    referenceId: string | null = null,
  ) {
    super(message)
    this.status = status
    this.code = code
    this.details = details
    this.referenceId = referenceId
  }

  /** True for any 4xx answer: retrying the same request cannot succeed. */
  get isClientError(): boolean {
    return this.status >= 400 && this.status < 500
  }
}
