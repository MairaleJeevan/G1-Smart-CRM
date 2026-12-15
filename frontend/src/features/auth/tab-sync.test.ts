/**
 * Cross-tab session coordination (LLD 7.8.3, 7.8.7; the approved OQ3-11 answer). Two
 * "tabs" are two session stores and auth APIs joined by an in-memory channel and a fake
 * Web Lock; the API is a fake `fetch` that rotates the refresh cookie on every refresh.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { z } from 'zod'

import { createAuthApi, createSessionClient, type AuthApi, type SessionEvent } from './api'
import { createSessionStore, type SessionStore } from './session-store'
import {
  createTabSync,
  parseSessionMessage,
  REFRESH_LOCK,
  SESSION_CHANNEL,
  type TabSyncEnvironment,
} from './tab-sync'

const ME = {
  id: 'u-asha',
  full_name: 'Asha Rao',
  email: 'asha@example.com',
  role: 'sales_executive',
  team_id: null,
  timezone: 'Asia/Kolkata',
  permissions: ['record.create'],
}
const OTHER = { ...ME, id: 'u-ravi', full_name: 'Ravi Kumar', email: 'ravi@example.com' }
const ORG = {
  id: 'org-1',
  name: 'Acme Traders',
  currency: 'INR',
  default_country: 'IN',
  default_timezone: 'Asia/Kolkata',
  status: 'active',
  ai_enabled: true,
}

const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
const ok = (data: unknown) => json(200, { data, warnings: [] })
const fail = (status: number, code: string) =>
  json(status, { error: { code, message: code, details: [], reference_id: null } })

/** The browser: one channel bus, one lock, one refresh cookie shared by every tab. */
function browser() {
  const posted: unknown[] = []
  const tabs = new Set<(data: unknown) => void>()
  let lockQueue = Promise.resolve()
  const lockNames: string[] = []
  let cookie = 1
  let principal = ME
  const refreshCalls: string[] = []

  function environment(): TabSyncEnvironment {
    let deliver: ((event: MessageEvent) => void) | null = null
    const receive = (data: unknown) => deliver?.({ data } as MessageEvent)
    return {
      createChannel(name) {
        expect(name).toBe(SESSION_CHANNEL)
        tabs.add(receive)
        return {
          postMessage(message) {
            posted.push(message)
            for (const tab of tabs) if (tab !== receive) tab(structuredClone(message))
          },
          addEventListener(_type, listener) {
            deliver = listener
          },
          removeEventListener() {
            deliver = null
          },
        }
      },
      locks: {
        request(name, _options, task) {
          lockNames.push(name)
          const run = lockQueue.then(task)
          lockQueue = run.then(
            () => undefined,
            () => undefined,
          )
          return run
        },
      },
    }
  }

  const fetchFn = vi.fn((url: string, init: RequestInit) => {
    const headers = new Headers(init.headers)
    const path = url.replace('/api/v1', '')
    if (path === '/auth/refresh') {
      refreshCalls.push(headers.get('X-CSRF-Token') ?? '')
      cookie += 1
      return Promise.resolve(ok({ access_token: `token-${String(cookie)}`, expires_in: 900 }))
    }
    if (path === '/users/me') return Promise.resolve(ok(principal))
    if (path === '/organization') return Promise.resolve(ok(ORG))
    if (path === '/leads') {
      return Promise.resolve(
        headers.get('Authorization') === 'Bearer stale'
          ? fail(401, 'authentication_required')
          : ok([]),
      )
    }
    return Promise.resolve(fail(404, 'not_found'))
  })

  function tab(): { api: AuthApi; store: SessionStore; events: SessionEvent[] } {
    const store = createSessionStore()
    let api: AuthApi | null = null
    const client = createSessionClient(
      store,
      (url, init) => fetchFn(url, init),
      () => (api ? api.refreshAfterUnauthorized() : Promise.resolve('failed')),
    )
    api = createAuthApi(client, store, createTabSync(environment()))
    const events: SessionEvent[] = []
    api.onSessionEvent((event) => events.push(event))
    api.listen()
    return { api, store, events }
  }

  return {
    tab,
    posted,
    lockNames,
    refreshCalls,
    fetchFn,
    calls: () => fetchFn.mock.calls,
    signInElsewhere(user: typeof ME) {
      principal = user
    },
    /** A message from a tab outside the test (another window). */
    async rawPost(message: unknown) {
      for (const deliverTo of tabs) deliverTo(structuredClone(message))
      await Promise.resolve()
    },
  }
}

beforeEach(() => {
  vi.spyOn(document, 'cookie', 'get').mockReturnValue('__Host-g1_csrf=csrf-value')
})
afterEach(() => {
  vi.restoreAllMocks()
})

describe('session messages', () => {
  it('accepts only the three messages of this version', () => {
    const token = { v: 1, type: 'token', access_token: 't', expires_at: 1, principal: 'user:u' }
    expect(parseSessionMessage(token).kind).toBe('valid')
    expect(parseSessionMessage({ v: 1, type: 'signed-out' }).kind).toBe('valid')
    expect(parseSessionMessage({ ...token, type: 'signed-in' }).kind).toBe('valid')
  })

  it('ignores malformed messages and flags unknown ones', () => {
    expect(parseSessionMessage(null).kind).toBe('malformed')
    expect(parseSessionMessage('token').kind).toBe('malformed')
    expect(parseSessionMessage({ type: 'token' }).kind).toBe('malformed')
    expect(
      parseSessionMessage({ v: 1, type: 'token', access_token: '', expires_at: 1, principal: 'x' })
        .kind,
    ).toBe('malformed')
    expect(parseSessionMessage({ v: 2, type: 'token' }).kind).toBe('unknown')
    expect(parseSessionMessage({ v: 1, type: 'renamed' }).kind).toBe('unknown')
  })

  it('works alone when the browser has neither BroadcastChannel nor Web Locks', async () => {
    const sync = createTabSync({})
    sync.post({ v: 1, type: 'signed-out' })
    expect(sync.subscribe(() => undefined)).toBeTypeOf('function')
    await expect(sync.withRefreshLock(() => Promise.resolve(7))).resolves.toBe(7)
  })
})

describe('refresh across tabs', () => {
  it('refreshes under the Web Lock with the CSRF header and shares only token data', async () => {
    const b = browser()
    const a = b.tab()
    const other = b.tab()
    await a.api.restore()
    await other.api.restore()
    b.posted.length = 0

    await a.api.refresh('reactive')

    expect(b.lockNames.every((name) => name === REFRESH_LOCK)).toBe(true)
    expect(b.refreshCalls.at(-1)).toBe('csrf-value')
    expect(b.posted).toHaveLength(1)
    const message = b.posted[0] as Record<string, unknown>
    expect(Object.keys(message).sort()).toEqual([
      'access_token',
      'expires_at',
      'principal',
      'type',
      'v',
    ])
    expect(message).toMatchObject({ v: 1, type: 'token', principal: 'user:u-asha' })
    expect(JSON.stringify(b.posted)).not.toContain('csrf-value')
    expect(JSON.stringify(b.posted)).not.toContain('Asha')
    // The other tab adopted the shared token: same principal, no transition.
    expect(other.store.accessToken()).toBe(a.store.accessToken())
    expect(other.events).toEqual([])
  })

  it('serializes two tabs that refresh at once: the waiting tab uses the shared token', async () => {
    const b = browser()
    const a = b.tab()
    const other = b.tab()
    await a.api.restore()
    await other.api.restore()
    const before = b.refreshCalls.length

    await Promise.all([a.api.refresh('reactive'), other.api.refresh('reactive')])

    expect(b.refreshCalls.length - before).toBe(1) // the spent cookie was never presented twice
    expect(other.store.accessToken()).toBe(a.store.accessToken())
  })

  it('shares one refresh among the requests of a tab (single flight)', async () => {
    const b = browser()
    const a = b.tab()
    await a.api.restore()
    const before = b.refreshCalls.length

    await Promise.all([a.api.refresh(), a.api.refresh(), a.api.refresh()])

    expect(b.refreshCalls.length - before).toBe(1)
  })

  it('skips a proactive refresh while the token is fresh', async () => {
    const b = browser()
    const a = b.tab()
    await a.api.restore()
    const before = b.refreshCalls.length

    await expect(a.api.refresh('proactive')).resolves.toBeGreaterThan(800)
    expect(b.refreshCalls.length).toBe(before)
  })

  it('refreshes once after a 401 and repeats the request once', async () => {
    const b = browser()
    const a = b.tab()
    await a.api.restore()
    a.store.tokenRefreshed('stale')
    const client = createSessionClient(
      a.store,
      (url, init) => b.fetchFn(url, init),
      () => a.api.refreshAfterUnauthorized(),
    )

    await client.request('/leads', z.unknown())

    const leadCalls = b.calls().filter(([url]) => url.startsWith('/api/v1/leads'))
    expect(leadCalls).toHaveLength(2)
    expect(new Headers(leadCalls[1]?.[1].headers).get('Authorization')).not.toBe('Bearer stale')
  })
})

describe('changes of session in another tab', () => {
  it('detects a change of principal at its own refresh and switches before using the token', async () => {
    const b = browser()
    const a = b.tab()
    await a.api.restore()
    b.signInElsewhere(OTHER) // the shared cookie now belongs to Ravi's session

    await expect(a.api.refresh('reactive')).rejects.toThrow('changed in another tab')

    expect(a.events).toEqual([{ type: 'switching' }, { type: 'switched', principalChanged: true }])
    expect(a.store.getState().user?.id).toBe('u-ravi')
  })

  it('runs the transition for every sign-in message, even of the same user', async () => {
    const b = browser()
    const other = b.tab()
    await other.api.restore()

    await b.rawPost({
      v: 1,
      type: 'signed-in',
      access_token: 'token-new',
      expires_at: Date.now() + 900_000,
      principal: 'user:u-asha',
    })

    await vi.waitFor(() => {
      expect(other.events).toEqual([
        { type: 'switching' },
        { type: 'switched', principalChanged: false },
      ])
    })
    expect(other.store.accessToken()).toBe('token-new')
  })

  it('switches to the new principal when a token of another user is shared', async () => {
    const b = browser()
    const other = b.tab()
    await other.api.restore()
    b.signInElsewhere(OTHER)

    await b.rawPost({
      v: 1,
      type: 'token',
      access_token: 'token-ravi',
      expires_at: Date.now() + 900_000,
      principal: 'user:u-ravi',
    })

    await vi.waitFor(() => {
      expect(other.events.at(-1)).toEqual({ type: 'switched', principalChanged: true })
    })
    expect(other.events[0]).toEqual({ type: 'switching' })
    expect(other.store.getState().user?.id).toBe('u-ravi')
  })

  it('ends the session when another tab signs out', async () => {
    const b = browser()
    const a = b.tab()
    const other = b.tab()
    await a.api.restore()
    await other.api.restore()

    await a.api.logout().catch(() => undefined)

    expect(other.store.getState().status).toBe('anonymous')
    expect(other.events).toEqual([{ type: 'signed-out' }])
  })

  it('never adopts a token from a message of an unknown version', async () => {
    const b = browser()
    const a = b.tab()
    await a.api.restore()
    const before = b.refreshCalls.length

    await b.rawPost({ v: 2, type: 'token', access_token: 'evil', expires_at: Date.now() + 1e6 })

    await vi.waitFor(() => {
      expect(a.events.at(-1)).toEqual({ type: 'switched', principalChanged: false })
    })
    expect(a.store.accessToken()).not.toBe('evil')
    expect(b.refreshCalls.length).toBe(before + 1) // it refreshed under the lock instead
  })
})
