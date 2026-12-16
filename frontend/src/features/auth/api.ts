/**
 * The authentication and profile API (approved LLD 3.8.1, 3.8.2, 3.8.14). Every call goes
 * to the production `/api/v1` on the SPA's own origin. Login and refresh put the access
 * token in the in-memory session store; logout clears it.
 *
 * Tabs coordinate as LLD 7.8.3 and 7.8.7 describe (the approved OQ3-11 answer): one tab
 * refreshes at a time under a Web Lock, checks the principal with ME-API-01 before it
 * uses the new token, and shares it on the session channel. A sign-in or a change of
 * principal in another tab clears this tab's data before the new principal is shown.
 */
import { z } from 'zod'

import { createApiClient, type ApiClient } from '@/lib/api/client'
import { API_BASE_PATH, type PageMeta } from '@/lib/api/contract'
import { ApiError } from '@/lib/api/errors'

import { csrfHeaders } from './csrf'
import {
  loginResultSchema,
  meViewSchema,
  notificationSchema,
  organizationSummarySchema,
  refreshResultSchema,
  unreadCountSchema,
  type LoginResult,
  type MeView,
  type NotificationView,
  type ProfileChanges,
  type SignupAdmin,
  type SignupOrganization,
} from './schemas'
import { sessionStore, type SessionStore } from './session-store'
import {
  createTabSync,
  parseSessionMessage,
  principalKey,
  type SessionMessage,
  type TabSync,
} from './tab-sync'

/** A proactive refresh starts this long before the access token expires. */
export const REFRESH_MARGIN_SECONDS = 60

/** Without an answer in this time, a sign-out counts as not confirmed. */
export const LOGOUT_TIMEOUT_MS = 15_000

/** What the provider must do when the session changes underneath the page (7.8.7). */
export type SessionEvent =
  /** Steps 2–4: the store has no user now, so the provider has cleared the query cache. */
  | { readonly type: 'switching' }
  /** Step 6: the new principal is known. Go home when it differs from the previous one. */
  | { readonly type: 'switched'; readonly principalChanged: boolean }
  /** Another tab signed out, or the session ended while switching. */
  | { readonly type: 'signed-out' }

type RefreshOutcome = 'retry' | 'changed' | 'failed'

/** A client that sends the session's access token and refreshes once on a 401. */
export function createSessionClient(
  store: SessionStore,
  fetchFn?: (input: string, init: RequestInit) => Promise<Response>,
  refresh?: () => Promise<RefreshOutcome>,
  onForbidden?: () => void,
): ApiClient {
  return createApiClient(fetchFn, API_BASE_PATH, {
    accessToken: store.accessToken,
    principal: () => store.getState().user?.id ?? null,
    onUnauthorized: () => {
      store.expired()
    },
    ...(refresh ? { refresh } : {}),
    ...(onForbidden ? { onForbidden } : {}),
  })
}

/** The API refuses the credentials themselves (401, or 403 `csrf_failed`). */
const isRefused = (error: unknown) =>
  error instanceof ApiError && (error.status === 401 || error.status === 403)

const bearer = (token: string) => ({ Authorization: `Bearer ${token}` })

export function createAuthApi(
  client: ApiClient,
  store: SessionStore,
  sync: TabSync = createTabSync(),
  now: () => number = Date.now,
) {
  /** Epoch milliseconds at which the current access token expires. */
  let expiresAt = 0
  /** Increased by every token adopted from another tab (7.8.3 item 3). */
  let sharedTokens = 0
  /** Increased by every sign-in, sign-out and session change (7.8.7). Never broadcast. */
  let generation = 0
  let inflight: Promise<number> | null = null
  let lastReload = -Infinity
  /** The access token of the session being signed out. Never handed to other requests. */
  let leavingToken: string | null = null
  /** Who started that sign-out: it may end only their session. Null after a reload. */
  let leavingUser: MeView | null = null
  /** Aborted when another user signs in, to cancel a sign-out or start-up check. */
  let takeover = new AbortController()
  const listeners = new Set<(event: SessionEvent) => void>()

  const emit = (event: SessionEvent) => {
    for (const listener of listeners) listener(event)
  }
  const ownKey = () => {
    const user = store.getState().user
    return user ? principalKey(user.id) : null
  }
  const secondsLeft = () => Math.max(0, Math.floor((expiresAt - now()) / 1000))
  const share = (type: 'signed-in' | 'token', token: string, user: MeView) => {
    sync.post({
      v: 1,
      type,
      access_token: token,
      expires_at: expiresAt,
      principal: principalKey(user.id),
    })
  }

  /** ME-API-01 with a token that is not handed out yet (7.8.7 check 2). */
  const meWith = async (token: string) =>
    (await client.request('/users/me', meViewSchema, { headers: bearer(token) })).data

  /**
   * ORG-API-01: any user gets at least `OrganizationSummary` (D3-15), which carries the AI
   * switch. Without it AI controls stay hidden (LLD 7.9.2), so a failure is not fatal.
   */
  const organizationWith = async (token: string) => {
    try {
      return (
        await client.request('/organization', organizationSummarySchema, {
          headers: bearer(token),
        })
      ).data
    } catch {
      return null
    }
  }

  /** AUTH-API-06. Callers hold the refresh lock. */
  const rotate = async (signal?: AbortSignal) => {
    const { data } = await client.request('/auth/refresh', refreshResultSchema, {
      method: 'POST',
      headers: csrfHeaders(),
      ...(signal ? { signal } : {}),
    })
    return { token: data.access_token, expiresAt: now() + data.expires_in * 1000 }
  }

  function endSession(): void {
    generation += 1
    expiresAt = 0
    leavingToken = null
    leavingUser = null
    store.signedOut()
  }

  /** Another user is signing in: nothing still running may touch their cookies. */
  function takeOver(): void {
    takeover.abort()
    takeover = new AbortController()
  }

  /**
   * Ends the leaving user's session on the server, and nobody else's. Resolves to `null`
   * only when that is certain: AUTH-API-07 answered 204, or the API refuses the refresh
   * cookie, so nothing can reopen the session.
   *
   * When the access token is refused, the cookie gives another one, and ME-API-01 says whose
   * it is before it is used (7.8.7, D7-29 rule 3): the same user's sign-out is repeated
   * once; another user is not signed out, and this tab switches to them. After a reload
   * nobody is remembered: resolves to the user found, whose sign-out must be confirmed.
   */
  async function revoke(attempt: AbortSignal, newUser: AbortSignal): Promise<MeView | null> {
    const assertRunning = () => {
      if (attempt.aborted) throw new Error('The sign-out was cancelled.')
    }
    const post = async (token: string) => {
      assertRunning()
      await client.requestNoContent('/auth/logout', {
        method: 'POST',
        headers: { ...csrfHeaders(), ...bearer(token) },
        signal: attempt,
      })
    }
    if (leavingToken) {
      try {
        await post(leavingToken)
        return null
      } catch (error) {
        if (!isRefused(error)) throw error
      }
    }
    let next: { token: string; expiresAt: number }
    try {
      next = await sync.withRefreshLock(() => {
        assertRunning()
        // Not cut off by the time limit: a lost answer spends the cookie, whoever owns it.
        return rotate(newUser)
      })
    } catch (error) {
      if (isRefused(error)) return null
      throw error
    }
    assertRunning()
    const me = await meWith(next.token)
    assertRunning()
    if (leavingUser && leavingUser.id !== me.id) {
      await transition(next)
      throw new SessionChangedError()
    }
    const confirmed = leavingUser !== null
    leavingUser = me
    leavingToken = next.token
    if (!confirmed) return me
    await post(next.token)
    return null
  }

  /** One attempt to sign out. Resolves to whether the server confirmed it. */
  async function leave(): Promise<boolean> {
    generation += 1
    const mine = generation
    const newUser = takeover.signal
    const attempt = new AbortController()
    const stop = () => {
      attempt.abort()
    }
    const timer = setTimeout(stop, LOGOUT_TIMEOUT_MS)
    newUser.addEventListener('abort', stop)
    const cancelled = new Promise<never>((_resolve, reject) => {
      attempt.signal.addEventListener('abort', () => {
        reject(new Error('The sign-out was cancelled.'))
      })
    })
    try {
      const toConfirm = await Promise.race([revoke(attempt.signal, newUser), cancelled])
      if (mine !== generation) return false // Another user's sign-in took over.
      if (toConfirm) {
        store.signOutUnconfirmed(toConfirm)
        return false
      }
      endSession()
      sync.post({ v: 1, type: 'signed-out' })
      return true
    } catch {
      if (mine === generation) store.signOutUnconfirmed()
      return false
    } finally {
      clearTimeout(timer)
      newUser.removeEventListener('abort', stop)
    }
  }

  /**
   * The transition of 7.8.7: stop handing out tokens, clear this tab's data, adopt the new
   * token (from a message, or by refreshing under the lock), learn the principal, then
   * show it. If no valid session is found, the tab is signed out.
   */
  async function transition(source: { token: string; expiresAt: number } | null): Promise<void> {
    const previous = ownKey()
    const organization = store.getState().organization
    generation += 1
    const mine = generation
    // A sign-out that is still running must not end the next user's session.
    takeOver()
    leavingToken = null
    leavingUser = null
    store.switching()
    emit({ type: 'switching' })
    try {
      const next = source ?? (await sync.withRefreshLock(rotate))
      const me = await meWith(next.token)
      if (mine !== generation) return // A later change took over.
      expiresAt = next.expiresAt
      const changed = previous !== principalKey(me.id)
      const summary = changed || !organization ? await organizationWith(next.token) : organization
      if (mine !== generation) return
      store.signedIn(next.token, me, summary)
      emit({ type: 'switched', principalChanged: changed })
    } catch {
      if (mine !== generation) return
      endSession()
      emit({ type: 'signed-out' })
    }
  }

  /**
   * A single-flight refresh under the cross-tab lock. `proactive` skips the call when the
   * token is still fresh (another tab may have shared one). Resolves to the seconds left.
   * It never signs anyone in: if the session ended or changed meanwhile, the result is
   * dropped, so a late answer cannot bring a signed-out user back.
   */
  function refresh(reason: 'proactive' | 'reactive' = 'reactive'): Promise<number> {
    if (inflight) return inflight
    if (store.getState().status !== 'authenticated') {
      return Promise.reject(new SessionChangedError())
    }
    const sharedBefore = sharedTokens
    const mine = generation
    const assertSameSession = () => {
      if (mine !== generation) throw new SessionChangedError()
    }
    const run = sync.withRefreshLock(async () => {
      assertSameSession()
      // A token shared while this tab waited for the lock is used instead (7.8.3).
      if (sharedTokens > sharedBefore) return secondsLeft()
      if (reason === 'proactive' && secondsLeft() > REFRESH_MARGIN_SECONDS + 5) {
        return secondsLeft()
      }
      const previous = ownKey()
      const next = await rotate()
      assertSameSession()
      const me = await meWith(next.token)
      assertSameSession()
      if (previous !== null && previous !== principalKey(me.id)) {
        // Another tab signed in as someone else: switch before the token is used.
        await transition(next)
        throw new SessionChangedError()
      }
      expiresAt = next.expiresAt
      store.signedIn(next.token, me, store.getState().organization)
      share('token', next.token, me)
      return secondsLeft()
    })
    inflight = run
    void run
      .catch(() => undefined)
      .finally(() => {
        if (inflight === run) inflight = null
      })
    return run
  }

  /** The client's 401 hook (7.8.4). */
  async function refreshAfterUnauthorized(): Promise<RefreshOutcome> {
    try {
      await refresh('reactive')
      return 'retry'
    } catch (error) {
      if (error instanceof SessionChangedError) return 'changed'
      if (store.getState().status === 'authenticated') {
        sync.post({ v: 1, type: 'signed-out' }) // The session has ended for every tab.
      }
      return 'failed'
    }
  }

  function receive(raw: unknown): void {
    const parsed = parseSessionMessage(raw)
    if (parsed.kind === 'malformed') return
    const { status } = store.getState()
    const signingOut = status === 'signing-out' || status === 'signout-unconfirmed'
    if (parsed.kind === 'unknown') {
      if (signingOut) return // Refreshing would reopen the session the user is leaving.
      // Possibly a sign-in from a newer SPA: never adopt its token; refresh instead.
      void transition(null)
      return
    }
    const message: SessionMessage = parsed.message
    if (message.type === 'signed-out') {
      // Another tab's message does not confirm this tab's own sign-out.
      if (status === 'anonymous' || signingOut) return
      endSession()
      emit({ type: 'signed-out' })
      return
    }
    if (message.expires_at <= now()) return
    const source = { token: message.access_token, expiresAt: message.expires_at }
    if (message.type === 'token' && status !== 'authenticated') {
      // A tab without a session has no principal and no data to protect: its own start-up
      // check, or a `signed-in` message, decides. A routine refresh never signs it in.
      return
    }
    if (message.type === 'token' && message.principal === ownKey()) {
      expiresAt = source.expiresAt
      sharedTokens += 1
      store.tokenRefreshed(source.token)
      return
    }
    // Every sign-in, and a token of another principal, is a session change.
    void transition(source)
  }

  return {
    /** Start listening to other tabs. Returns a function that stops listening. */
    listen(): () => void {
      return sync.subscribe(receive)
    },
    onSessionEvent(listener: (event: SessionEvent) => void): () => void {
      listeners.add(listener)
      return () => {
        listeners.delete(listener)
      }
    },
    /** Seconds before the current access token expires. */
    secondsLeft,

    /** AUTH-API-04. An organization user is signed in; a Super Admin needs MFA. */
    async login(email: string, password: string): Promise<LoginResult> {
      takeOver()
      const { data } = await client.request('/auth/login', loginResultSchema, {
        method: 'POST',
        body: { email, password },
      })
      if ('access_token' in data) {
        generation += 1
        expiresAt = now() + data.expires_in * 1000
        store.signedIn(data.access_token, data.user, data.organization)
        share('signed-in', data.access_token, data.user)
      }
      return data
    },

    /** AUTH-API-06 then ME-API-01: restore a session from the refresh cookie. */
    async restore(): Promise<boolean> {
      const mine = generation
      const newUser = takeover.signal
      // A sign-out or sign-in meanwhile decides: a late answer neither replaces nor ends it.
      const assertCurrent = () => {
        if (mine !== generation || newUser.aborted) throw new SessionChangedError()
      }
      try {
        const next = await sync.withRefreshLock(() => {
          assertCurrent()
          return rotate(newUser)
        })
        assertCurrent()
        const me = await meWith(next.token)
        assertCurrent()
        const organization = await organizationWith(next.token)
        assertCurrent()
        expiresAt = next.expiresAt
        store.signedIn(next.token, me, organization)
        share('token', next.token, me)
        return true
      } catch {
        if (mine === generation) endSession()
        return false
      }
    },

    /** AUTH-API-06: rotate the access token (single flight, Web Lock, principal check). */
    refresh,
    refreshAfterUnauthorized,

    /** ME-API-01 again: permissions may have changed (LLD 7.9.2: on focus, after a 403). */
    async reloadMe(): Promise<void> {
      // At most one reload every few seconds: a burst of 403s or focus events is one call.
      if (store.getState().status !== 'authenticated' || now() - lastReload < 5000) return
      lastReload = now()
      try {
        const me = (await client.request('/users/me', meViewSchema)).data
        const token = store.accessToken()
        if (token && store.getState().user?.id === me.id) {
          store.signedIn(token, me, store.getState().organization)
        }
      } catch {
        // The next request reports any session problem.
      }
    },

    /** ORG-API-01 again, after an Org Admin changed the settings or the AI switch. */
    async reloadOrganization(): Promise<void> {
      const token = store.accessToken()
      const user = store.getState().user
      if (!token || !user) return
      const organization = await organizationWith(token)
      const current = store.accessToken()
      // Only for the same user, and with the token that is current now.
      if (organization && current && store.getState().user?.id === user.id) {
        store.signedIn(current, store.getState().user ?? user, organization)
      }
    },

    /** A page restored from the back-forward cache may have missed messages (7.8.7). */
    resumed(): void {
      if (store.getState().status === 'authenticated') void transition(null)
    },

    /**
     * AUTH-API-07. Every tab drops the user and their data at once, before the API answers.
     * Resolves to whether the server confirmed the sign-out; if not, the session is
     * `signout-unconfirmed` and `retryLogout` tries again, for the same user only.
     */
    logout(): Promise<boolean> {
      leavingToken = store.accessToken()
      leavingUser = store.getState().user
      expiresAt = 0
      store.signingOut()
      sync.post({ v: 1, type: 'signed-out' })
      return leave()
    },

    /** Try an unconfirmed sign-out again. */
    async retryLogout(): Promise<boolean> {
      if (store.getState().status !== 'signout-unconfirmed') return false
      store.signingOut()
      return leave()
    },

    /** AUTH-API-01: the answer is identical whether or not the email exists (AUTH-01a). */
    async signup(
      organization: SignupOrganization,
      admin: SignupAdmin,
      captchaToken: string,
    ): Promise<void> {
      await client.request('/auth/signup', z.unknown(), {
        method: 'POST',
        body: { organization, admin, captcha_token: captchaToken },
      })
    },

    /** AUTH-API-02. */
    async verifyEmail(token: string): Promise<void> {
      await client.requestNoContent('/auth/verify-email', { method: 'POST', body: { token } })
    },

    /** AUTH-API-03: identical in all cases. */
    async resendVerification(email: string, captchaToken: string): Promise<void> {
      await client.request('/auth/verify-email/resend', z.unknown(), {
        method: 'POST',
        body: { email, captcha_token: captchaToken },
      })
    },

    /** AUTH-API-08: the answer is identical whether or not the account exists. */
    async forgotPassword(email: string, captchaToken: string): Promise<void> {
      await client.request('/auth/forgot-password', z.unknown(), {
        method: 'POST',
        body: { email, captcha_token: captchaToken },
      })
    },

    /** AUTH-API-09: set a new password; every session of the user ends. */
    async resetPassword(token: string, newPassword: string): Promise<void> {
      await client.requestNoContent('/auth/reset-password', {
        method: 'POST',
        body: { token, new_password: newPassword },
      })
    },

    /** AUTH-API-10: the invited user then signs in. */
    async acceptInvitation(token: string, fullName: string, password: string): Promise<void> {
      await client.requestNoContent('/auth/accept-invite', {
        method: 'POST',
        body: { token, full_name: fullName, password },
      })
    },

    /** AUTH-API-11: identical whether or not the new address is registered (D3-14). */
    async requestEmailChange(currentPassword: string, newEmail: string): Promise<void> {
      await client.request('/auth/change-email', z.unknown(), {
        method: 'POST',
        body: { current_password: currentPassword, new_email: newEmail },
      })
    },

    /** AUTH-API-12. */
    async confirmEmailChange(token: string): Promise<void> {
      await client.requestNoContent('/auth/change-email/confirm', {
        method: 'POST',
        body: { token },
      })
    },

    /** ME-API-02. The session's user is replaced with the answer. */
    async updateProfile(changes: ProfileChanges): Promise<MeView> {
      const { data } = await client.request('/users/me', meViewSchema, {
        method: 'PATCH',
        body: changes,
      })
      const state = store.getState()
      const token = store.accessToken()
      // A late answer must not replace a user who signed in meanwhile.
      if (token && state.user?.id === data.id) {
        store.signedIn(token, data, state.organization)
      }
      return data
    },

    /** ME-API-03: the user's other sessions end (AUTH-11). */
    async changePassword(currentPassword: string, newPassword: string): Promise<void> {
      await client.requestNoContent('/users/me/password', {
        method: 'POST',
        body: { current_password: currentPassword, new_password: newPassword },
      })
    },

    /** NOTIF-API-01 (newest first). */
    async notifications(params: { readonly unreadOnly: boolean; readonly page: number }): Promise<{
      readonly data: readonly NotificationView[]
      readonly meta: PageMeta | undefined
    }> {
      const { data, meta } = await client.request('/notifications', notificationSchema.array(), {
        query: { unread_only: params.unreadOnly, page: params.page, page_size: 20 },
      })
      return { data, meta }
    },

    /** NOTIF-API-02. */
    async unreadCount(): Promise<number> {
      return (await client.request('/notifications/unread-count', unreadCountSchema)).data.unread
    },

    /** NOTIF-API-03 and 04. */
    async markRead(id: string): Promise<void> {
      await client.requestNoContent(`/notifications/${encodeURIComponent(id)}/read`, {
        method: 'POST',
      })
    },
    async markAllRead(): Promise<void> {
      await client.requestNoContent('/notifications/read-all', { method: 'POST' })
    },
  }
}

/** A refresh found another principal: the tab switched instead (7.8.7). */
export class SessionChangedError extends Error {
  constructor() {
    super('The signed-in account changed in another tab.')
    this.name = 'SessionChangedError'
  }
}

export type AuthApi = ReturnType<typeof createAuthApi>

let api: AuthApi | null = null

/** The client every production CRM request uses in session mode. */
export const sessionClient = createSessionClient(
  sessionStore,
  undefined,
  () => (api ? api.refreshAfterUnauthorized() : Promise.resolve('failed')),
  () => void api?.reloadMe(),
)

export const authApi: AuthApi = createAuthApi(sessionClient, sessionStore)
api = authApi

/** A one-time token arrives in the URL fragment `#token=…` (LLD 3.8.1). */
export function tokenFromFragment(hash: string): string | null {
  const params = new URLSearchParams(hash.startsWith('#') ? hash.slice(1) : hash)
  const token = params.get('token')
  return token && /^[A-Za-z0-9_-]{43}$/.test(token) ? token : null
}
