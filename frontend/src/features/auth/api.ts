/**
 * The authentication and profile API (approved LLD 3.8.1, 3.8.2, 3.8.14). Every call goes
 * to the production `/api/v1` on the SPA's own origin. Login and refresh put the access
 * token in the in-memory session store; logout clears it.
 */
import { z } from 'zod'

import { createApiClient, type ApiClient } from '@/lib/api/client'
import { API_BASE_PATH } from '@/lib/api/contract'

import { csrfHeaders } from './csrf'
import {
  loginResultSchema,
  meViewSchema,
  notificationSchema,
  refreshResultSchema,
  unreadCountSchema,
  type LoginResult,
  type NotificationView,
} from './schemas'
import { sessionStore, type SessionStore } from './session-store'

/** A client that sends the session's access token and ends the session on a 401. */
export function createSessionClient(
  store: SessionStore,
  fetchFn?: (input: string, init: RequestInit) => Promise<Response>,
): ApiClient {
  return createApiClient(fetchFn, API_BASE_PATH, {
    accessToken: store.accessToken,
    onUnauthorized: () => {
      store.expired()
    },
  })
}

export function createAuthApi(client: ApiClient, store: SessionStore) {
  return {
    /** AUTH-API-04. An organization user is signed in; a Super Admin needs MFA. */
    async login(email: string, password: string): Promise<LoginResult> {
      const { data } = await client.request('/auth/login', loginResultSchema, {
        method: 'POST',
        body: { email, password },
      })
      if ('access_token' in data) store.signedIn(data.access_token, data.user, data.organization)
      return data
    },

    /** AUTH-API-06 then ME-API-01: restore a session from the refresh cookie. */
    async restore(): Promise<boolean> {
      try {
        const { data } = await client.request('/auth/refresh', refreshResultSchema, {
          method: 'POST',
          headers: csrfHeaders(),
        })
        store.tokenRefreshed(data.access_token)
        const me = await client.request('/users/me', meViewSchema)
        store.signedIn(data.access_token, me.data, store.getState().organization)
        return true
      } catch {
        store.signedOut()
        return false
      }
    },

    /** AUTH-API-06: rotate the access token before it expires. Returns its lifetime. */
    async refresh(): Promise<number> {
      const { data } = await client.request('/auth/refresh', refreshResultSchema, {
        method: 'POST',
        headers: csrfHeaders(),
      })
      store.tokenRefreshed(data.access_token)
      return data.expires_in
    },

    /** AUTH-API-07. The local session ends even if the API cannot be reached. */
    async logout(): Promise<void> {
      try {
        await client.requestNoContent('/auth/logout', { method: 'POST', headers: csrfHeaders() })
      } finally {
        store.signedOut()
      }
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

    /** NOTIF-API-01 (first page, newest first). */
    async notifications(unreadOnly: boolean): Promise<readonly NotificationView[]> {
      const { data } = await client.request('/notifications', notificationSchema.array(), {
        query: { unread_only: unreadOnly, page: 1, page_size: 20 },
      })
      return data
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

export type AuthApi = ReturnType<typeof createAuthApi>

/** The client every production CRM request uses in session mode. */
export const sessionClient = createSessionClient(sessionStore)

export const authApi = createAuthApi(sessionClient, sessionStore)

/** A reset or invitation token arrives in the URL fragment `#token=…` (LLD 3.8.1). */
export function tokenFromFragment(hash: string): string | null {
  const params = new URLSearchParams(hash.startsWith('#') ? hash.slice(1) : hash)
  const token = params.get('token')
  return token && /^[A-Za-z0-9_-]{43}$/.test(token) ? token : null
}
