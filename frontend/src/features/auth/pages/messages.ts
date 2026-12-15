import { ApiError, CLIENT_ERROR_CODES } from '@/lib/api/errors'

/** Plain messages for the authentication errors of LLD 3.8.1 (and the client's own). */
export function authErrorMessage(error: unknown): string {
  if (!(error instanceof ApiError)) return 'Something went wrong. Try again.'
  if (error.status === 429) return 'Too many attempts. Wait a few minutes, then try again.'
  switch (error.code) {
    case 'invalid_credentials':
      return 'The email address or password is incorrect.'
    case 'email_not_verified':
      return 'Verify your email address first: use the link we sent you.'
    case 'account_inactive':
      return 'This account is not active. Ask your organization admin.'
    case 'invalid_token':
      return 'This link is invalid or has expired. Ask for a new one.'
    case 'captcha_failed':
      return 'The CAPTCHA check failed. Try again.'
    case CLIENT_ERROR_CODES.network:
      return 'The server could not be reached. Check your connection and try again.'
    default:
      return error.referenceId
        ? `Something went wrong (reference ID ${error.referenceId}). Try again.`
        : 'Something went wrong. Try again.'
  }
}

/** The ERR-01 `details` of one field, for example `body.new_password`. */
export function fieldError(error: unknown, field: string): string | undefined {
  if (!(error instanceof ApiError)) return undefined
  return error.details.find((d) => d.field === field)?.message
}
