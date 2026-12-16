/**
 * Cross-tab session coordination (LLD 7.8.3, 7.8.7; the approved OQ3-11 answer). Two
 * "tabs" are two session stores and auth APIs joined by an in-memory channel and a fake
 * Web Lock; the API is a fake `fetch` that rotates the refresh cookie on every refresh.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { z } from 'zod'

import {
  createAuthApi,
  createSessionClient,
  LOGOUT_TIMEOUT_MS,
  type AuthApi,
  type SessionEvent,
} from './api'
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
  /** The answers to the next sign-outs; afterwards 204. */
  const logoutAnswers: ((init: RequestInit) => Response | Promise<Response>)[] = []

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
    if (path === '/auth/logout') {
      const answer = logoutAnswers.shift()
      return Promise.resolve(answer ? answer(init) : new Response(null, { status: 204 }))
    }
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
    logoutAnswers,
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

  it('drops a refresh that was running when the user signed out', async () => {
    const b = browser()
    const a = b.tab()
    await a.api.restore()
    const statuses: string[] = []
    a.store.subscribe((state) => statuses.push(state.status))
    let answer: (response: Response) => void = () => undefined
    b.fetchFn.mockImplementationOnce(() => new Promise((resolve) => (answer = resolve)))
    const running = a.api.refresh('reactive')
    await vi.waitFor(() => {
      expect(b.calls().at(-1)?.[0]).toBe('/api/v1/auth/refresh')
    })

    await a.api.logout().catch(() => undefined)
    answer(ok({ access_token: 'late', expires_in: 900 }))

    await expect(running).rejects.toThrow('changed')
    expect(statuses).toEqual(['signing-out', 'anonymous'])
    expect(a.store.accessToken()).toBeNull()
  })

  it('does not refresh for a late 401 while the user signs out', async () => {
    const b = browser()
    const a = b.tab()
    await a.api.restore()
    const before = b.refreshCalls.length

    const leaving = a.api.logout().catch(() => undefined)
    await expect(a.api.refreshAfterUnauthorized()).resolves.toBe('changed')
    await leaving

    expect(b.refreshCalls.length).toBe(before)
    expect(a.store.getState().status).toBe('anonymous')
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

describe('a sign-out that fails', () => {
  const never = () => new Promise<Response>(() => undefined)
  const logouts = (b: ReturnType<typeof browser>) =>
    b
      .calls()
      .filter(([url]) => url.endsWith('/auth/logout'))
      .map(([, init]) => new Headers(init.headers).get('Authorization'))

  afterEach(() => {
    vi.useRealTimers()
  })

  it('is not reported as done, and drops the other tabs at once all the same', async () => {
    const b = browser()
    const a = b.tab()
    const other = b.tab()
    await a.api.restore()
    await other.api.restore()
    b.logoutAnswers.push(() => fail(503, 'unavailable'))

    await expect(a.api.logout()).resolves.toBe(false)
    expect(a.store.getState()).toMatchObject({ status: 'signout-unconfirmed', user: null })
    expect(a.store.accessToken()).toBeNull()
    expect(other.store.getState().status).toBe('anonymous')

    await expect(a.api.retryLogout()).resolves.toBe(true)
    expect(a.store.getState().status).toBe('anonymous')
  })

  it('refreshes first when the access token has expired (LLD 4.6.7)', async () => {
    const b = browser()
    const a = b.tab()
    await a.api.restore()
    const old = a.store.accessToken()
    b.logoutAnswers.push(() => fail(401, 'authentication_required'))

    await expect(a.api.logout()).resolves.toBe(true)

    const sent = logouts(b)
    expect(sent).toHaveLength(2)
    expect(sent[0]).toBe(`Bearer ${old ?? ''}`)
    expect(sent[1]).not.toBe(sent[0])
    expect(a.store.accessToken()).toBeNull()
  })

  it('is done when the server also refuses the refresh cookie', async () => {
    const b = browser()
    const a = b.tab()
    await a.api.restore()
    b.logoutAnswers.push(() => {
      b.fetchFn.mockImplementationOnce(() => Promise.resolve(fail(401, 'invalid_refresh')))
      return fail(401, 'authentication_required')
    })

    await expect(a.api.logout()).resolves.toBe(true)
    expect(a.store.getState().status).toBe('anonymous')
  })

  it('is not done when the refresh cookie could not be checked', async () => {
    const b = browser()
    const a = b.tab()
    await a.api.restore()
    b.logoutAnswers.push(() => {
      b.fetchFn.mockImplementationOnce(() => Promise.resolve(fail(500, 'internal_error')))
      return fail(401, 'authentication_required')
    })

    await expect(a.api.logout()).resolves.toBe(false)
    expect(a.store.getState().status).toBe('signout-unconfirmed')
  })

  it('stops waiting for a server that never answers', async () => {
    const b = browser()
    const a = b.tab()
    await a.api.restore()
    vi.useFakeTimers()
    b.logoutAnswers.push(never)

    const leaving = a.api.logout()
    await vi.advanceTimersByTimeAsync(LOGOUT_TIMEOUT_MS)

    await expect(leaving).resolves.toBe(false)
    expect(a.store.getState().status).toBe('signout-unconfirmed')
  })

  it('cannot end the session of a user who signs in meanwhile in another tab', async () => {
    const b = browser()
    const a = b.tab()
    await a.api.restore()
    let signal: AbortSignal | null | undefined
    let answer: (response: Response) => void = () => undefined
    b.logoutAnswers.push((init) => {
      signal = init.signal
      return new Promise((resolve) => (answer = resolve))
    })
    const leaving = a.api.logout()
    b.signInElsewhere(OTHER)
    b.posted.length = 0

    await b.rawPost({
      v: 1,
      type: 'signed-in',
      access_token: 'token-ravi',
      expires_at: Date.now() + 900_000,
      principal: 'user:u-ravi',
    })
    await vi.waitFor(() => {
      expect(a.store.getState().user?.id).toBe('u-ravi')
    })
    answer(fail(401, 'authentication_required')) // late

    await expect(leaving).resolves.toBe(false)
    await new Promise((resolve) => setTimeout(resolve, 20))
    expect(signal?.aborted).toBe(true)
    expect(a.store.getState()).toMatchObject({ status: 'authenticated', user: { id: 'u-ravi' } })
    expect(a.store.accessToken()).toBe('token-ravi')
    expect(logouts(b)).toHaveLength(1) // not repeated with the new user's cookie
    expect(b.posted).toEqual([])
  })

  it('is not undone or confirmed by messages of other tabs', async () => {
    const b = browser()
    const a = b.tab()
    await a.api.restore()
    b.logoutAnswers.push(() => fail(500, 'internal_error'))
    await a.api.logout()
    const refreshes = b.refreshCalls.length

    await b.rawPost({ v: 1, type: 'signed-out' })
    await b.rawPost({ v: 2, type: 'renamed' })

    expect(a.store.getState().status).toBe('signout-unconfirmed')
    expect(b.refreshCalls.length).toBe(refreshes)
  })
})

describe('whose session a sign-out may end (LLD 7.8.7, D7-29 rule 3)', () => {
  const count = (b: ReturnType<typeof browser>, path: string) =>
    b.calls().filter(([url]) => url.endsWith(path)).length

  /** Tab A's sign-out failed; then Ravi signed in elsewhere and the cookie is Ravi's. */
  async function pendingWhileOtherSignsIn() {
    const b = browser()
    const a = b.tab()
    await a.api.restore()
    b.logoutAnswers.push(() => fail(503, 'unavailable'))
    await expect(a.api.logout()).resolves.toBe(false)
    b.signInElsewhere(OTHER)
    b.posted.length = 0
    return { a, b }
  }

  it('makes no call at all in a retry once this tab knows of the new user', async () => {
    const { a, b } = await pendingWhileOtherSignsIn()
    await b.rawPost({
      v: 1,
      type: 'signed-in',
      access_token: 'token-ravi',
      expires_at: Date.now() + 900_000,
      principal: 'user:u-ravi',
    })
    await vi.waitFor(() => {
      expect(a.store.getState().user?.id).toBe('u-ravi')
    })
    const refreshes = b.refreshCalls.length
    const logouts = count(b, '/auth/logout')

    await expect(a.api.retryLogout()).resolves.toBe(false)

    expect(b.refreshCalls.length).toBe(refreshes)
    expect(count(b, '/auth/logout')).toBe(logouts)
    expect(a.store.accessToken()).toBe('token-ravi')
  })

  it.each([
    [401, 'authentication_required'],
    [403, 'csrf_failed'],
  ])(
    'never signs out the new user after a %i, even if the message was missed',
    async (status, code) => {
      const { a, b } = await pendingWhileOtherSignsIn()
      b.logoutAnswers.push(() => fail(status, code))
      const logouts = count(b, '/auth/logout')
      const refreshes = b.refreshCalls.length

      await expect(a.api.retryLogout()).resolves.toBe(false)
      await vi.waitFor(() => {
        expect(a.store.getState()).toMatchObject({
          status: 'authenticated',
          user: { id: 'u-ravi' },
        })
      })
      expect(count(b, '/auth/logout')).toBe(logouts + 1) // the refused one, with Asha's token
      expect(b.refreshCalls.length).toBe(refreshes + 1) // only to learn whose session it is
      expect(b.posted).toEqual([]) // no tab is told to sign out
      expect(a.store.getState()).toMatchObject({ status: 'authenticated', user: { id: 'u-ravi' } })
      expect(a.events.at(-1)).toEqual({ type: 'switched', principalChanged: true })
    },
  )

  it('signs nobody out when the owner of the session cannot be learned', async () => {
    const { a, b } = await pendingWhileOtherSignsIn()
    b.logoutAnswers.push(() => {
      b.fetchFn
        .mockImplementationOnce(() => Promise.resolve(ok({ access_token: 'x', expires_in: 900 })))
        .mockImplementationOnce(() => Promise.resolve(fail(500, 'internal_error')))
      return fail(403, 'csrf_failed')
    })
    const logouts = count(b, '/auth/logout')

    await expect(a.api.retryLogout()).resolves.toBe(false)

    expect(count(b, '/auth/logout')).toBe(logouts + 1)
    expect(a.store.getState().status).toBe('signout-unconfirmed')
  })

  it('finishes the sign-out of the user who started it', async () => {
    const b = browser()
    const a = b.tab()
    await a.api.restore()
    b.logoutAnswers.push(
      () => fail(503, 'unavailable'),
      () => fail(403, 'csrf_failed'),
    )
    await a.api.logout()

    await expect(a.api.retryLogout()).resolves.toBe(true)

    expect(count(b, '/auth/logout')).toBe(3)
    expect(a.store.getState().status).toBe('anonymous')
  })

  it('does not cut off a refresh when the time is up: that would spend the cookie', async () => {
    const b = browser()
    const a = b.tab()
    await a.api.restore()
    vi.useFakeTimers()
    let signal: AbortSignal | null | undefined
    b.logoutAnswers.push(() => {
      b.fetchFn.mockImplementationOnce((_url, init) => {
        signal = init.signal
        return new Promise(() => undefined)
      })
      return fail(401, 'authentication_required')
    })

    const leaving = a.api.logout()
    await vi.advanceTimersByTimeAsync(LOGOUT_TIMEOUT_MS)
    await expect(leaving).resolves.toBe(false)
    vi.useRealTimers()

    expect(count(b, '/auth/refresh')).toBe(2)
    expect(signal?.aborted ?? false).toBe(false)
  })

  it('after a reload, names the session and waits for a confirmation', async () => {
    const b = browser()
    const a = b.tab() // a new page load: nobody is remembered
    a.store.signOutUnconfirmed()

    await expect(a.api.retryLogout()).resolves.toBe(false)

    expect(a.store.getState()).toMatchObject({
      status: 'signout-unconfirmed',
      user: null,
      confirmSignOut: { id: 'u-asha' },
    })
    expect(a.store.accessToken()).toBeNull()
    expect(count(b, '/auth/logout')).toBe(0)

    // Ravi signs in elsewhere before the confirmation: still not signed out.
    b.signInElsewhere(OTHER)
    b.logoutAnswers.push(() => fail(403, 'csrf_failed'))
    await expect(a.api.retryLogout()).resolves.toBe(false)
    await vi.waitFor(() => {
      expect(a.store.getState()).toMatchObject({ status: 'authenticated', user: { id: 'u-ravi' } })
    })
    expect(count(b, '/auth/logout')).toBe(1)
  })
})

describe('a start-up check that is still running', () => {
  /** Holds back one answer of the start-up check. */
  async function restoring(heldPath: string) {
    const b = browser()
    const a = b.tab()
    const real = b.fetchFn.getMockImplementation()
    let release: () => void = () => undefined
    let signal: AbortSignal | null | undefined
    let held = false
    b.fetchFn.mockImplementation((url, init) => {
      if (held || !url.endsWith(heldPath) || !real) {
        return real ? real(url, init) : Promise.reject(new Error('no fetch'))
      }
      held = true
      signal = init.signal
      return new Promise((resolve, reject) => {
        release = () => {
          real(url, init).then(resolve, reject)
        }
      })
    })
    const restore = a.api.restore()
    await vi.waitFor(() => {
      expect(held).toBe(true)
    })
    const statuses: string[] = []
    a.store.subscribe((state) => statuses.push(state.status))
    b.posted.length = 0
    return {
      a,
      b,
      restore,
      statuses,
      release: () => {
        release()
      },
      signal: () => signal,
    }
  }

  it.each(['/auth/refresh', '/users/me', '/organization'])(
    'does not bring the user back after a sign-out (late %s)',
    async (path) => {
      const t = await restoring(path)

      await t.b.rawPost({ v: 1, type: 'signed-out' })
      t.release()

      await expect(t.restore).resolves.toBe(false)
      expect(t.statuses).toEqual(['anonymous'])
      expect(t.a.store.accessToken()).toBeNull()
      expect(t.b.posted).toEqual([]) // the token is not shared either
    },
  )

  it.each([true, false])(
    'neither replaces nor ends the session of a user who signed in (answered: %s)',
    async (answered) => {
      const t = await restoring('/auth/refresh')
      t.b.fetchFn.mockImplementationOnce(() =>
        Promise.resolve(
          ok({ access_token: 'token-ravi', expires_in: 900, user: OTHER, organization: ORG }),
        ),
      )

      await t.a.api.login('ravi@example.com', 'secret')
      if (!answered) {
        t.b.fetchFn.mockImplementation(() => Promise.resolve(fail(401, 'invalid_refresh')))
      }
      t.release()

      await expect(t.restore).resolves.toBe(false)
      expect(t.signal()?.aborted).toBe(true) // so its late cookie is not stored
      expect(t.a.store.getState()).toMatchObject({
        status: 'authenticated',
        user: { id: 'u-ravi' },
      })
      expect(t.a.store.accessToken()).toBe('token-ravi')
    },
  )
})
