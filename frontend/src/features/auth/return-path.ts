/** Where a sign-out waits for the server; a page load here does not restore the session. */
export const SIGN_OUT_PATH = '/sign-out'

/** The page to return to after signing in: only a path inside the app, never a URL. */
export function returnPath(state: unknown): string {
  const from =
    typeof state === 'object' && state !== null && 'from' in state ? state.from : undefined
  return typeof from === 'string' && from.startsWith('/') && !from.startsWith('//')
    ? from
    : '/dashboard'
}
