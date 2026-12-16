/**
 * The signed-in session, in memory only (HLD 10.1, ADR-08): the access token is never
 * written to storage, so a page reload starts by asking the API for a new one with the
 * refresh cookie (AUTH-API-06).
 *
 * `status`:
 * - `unknown`: not checked yet (start-up);
 * - `anonymous`: no session;
 * - `authenticated`: an access token and the user are known;
 * - `expired`: the API refused the session (401); the user must sign in again;
 * - `switching`: another tab signed in or the principal changed (LLD 7.8.7). No token is
 *   handed out and the workspace is replaced by a neutral loading state until the new
 *   principal is known;
 * - `signing-out`: this tab asked the API to end the session and waits for the answer;
 * - `signout-unconfirmed`: the API did not confirm it, so the refresh cookie may still work.
 *   Both hand out no token and hold no user.
 */
import type { MeView, OrganizationSummary } from './schemas'

export type SessionStatus =
  | 'unknown'
  | 'anonymous'
  | 'authenticated'
  | 'expired'
  | 'switching'
  | 'signing-out'
  | 'signout-unconfirmed'

export interface SessionState {
  readonly status: SessionStatus
  readonly user: MeView | null
  readonly organization: OrganizationSummary | null
  /** With `signout-unconfirmed` after a reload: whose session a retry would end. */
  readonly confirmSignOut?: MeView
}

type Listener = (state: SessionState) => void

const ANONYMOUS: SessionState = { status: 'anonymous', user: null, organization: null }

export function createSessionStore() {
  let state: SessionState = { status: 'unknown', user: null, organization: null }
  let accessToken: string | null = null
  const listeners = new Set<Listener>()

  const publish = (next: SessionState) => {
    state = next
    for (const listener of listeners) listener(state)
  }

  return {
    getState: (): SessionState => state,
    accessToken: (): string | null => accessToken,
    subscribe(listener: Listener): () => void {
      listeners.add(listener)
      return () => {
        listeners.delete(listener)
      }
    },
    signedIn(token: string, user: MeView, organization: OrganizationSummary | null): void {
      accessToken = token
      publish({ status: 'authenticated', user, organization })
    },
    tokenRefreshed(token: string): void {
      accessToken = token
    },
    signedOut(): void {
      accessToken = null
      publish(ANONYMOUS)
    },
    /** Back to "not checked yet", as at start-up (a new page load; tests). */
    reset(): void {
      accessToken = null
      publish({ status: 'unknown', user: null, organization: null })
    },
    /** LLD 7.8.7 step 1: stop handing out tokens until the new principal is known. */
    switching(): void {
      accessToken = null
      publish({ status: 'switching', user: null, organization: null })
    },
    signingOut(): void {
      accessToken = null
      publish({ status: 'signing-out', user: null, organization: null })
    },
    signOutUnconfirmed(confirmSignOut?: MeView): void {
      accessToken = null
      publish({
        status: 'signout-unconfirmed',
        user: null,
        organization: null,
        ...(confirmSignOut ? { confirmSignOut } : {}),
      })
    },
    expired(): void {
      if (state.status !== 'authenticated') return
      accessToken = null
      publish({ status: 'expired', user: null, organization: null })
    },
  }
}

export type SessionStore = ReturnType<typeof createSessionStore>

/** The application's session. Tests create their own. */
export const sessionStore = createSessionStore()
