/**
 * The app in session mode (VITE_AUTH_MODE=session) against a fake production API:
 * protected routes, login, session expiry, logout with CSRF, password reset and the
 * notifications bell. The fake answers the approved LLD 3.8.1, 3.8.2 and 3.8.14 shapes.
 */
import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type * as EnvModule from '@/config/env'
import { LEAD } from '@/test/fake-crm'
import { jsonResponse, renderApp, type FetchHandler } from '@/test/render-app'
import { ME, ORG, TOKEN, backend, fail, noContent, ok, signIn } from '@/test/session-fixtures'

import { sessionStore } from './session-store'

vi.mock('@/config/env', async (importOriginal) => {
  const actual = await importOriginal<typeof EnvModule>()
  return { ...actual, env: { ...actual.env, authMode: 'session' } }
})

beforeEach(() => {
  sessionStore.reset()
  // jsdom refuses `__Host-` cookies over http; the browser sets this one from the API.
  vi.spyOn(document, 'cookie', 'get').mockReturnValue('__Host-g1_csrf=csrf-value')
})

describe('protected routes', () => {
  it('send a visitor without a session to the login page', async () => {
    const api = backend()
    const { router } = renderApp('/leads', api.handler)

    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeVisible()
    expect(router.state.location.pathname).toBe('/login')
    expect(api.calls.some((c) => c.path === '/leads')).toBe(false) // no CRM data was asked for
  })

  it('return the user to the page they asked for, sending the bearer token', async () => {
    const user = userEvent.setup()
    const api = backend()
    const { router, fetchMock } = renderApp('/leads', api.handler)

    await signIn(user)

    expect(await screen.findByRole('table', { name: 'Leads' })).toBeVisible()
    expect(router.state.location.pathname).toBe('/leads')
    const leadsCall = fetchMock.mock.calls.find(([url]) => url.startsWith('/api/v1/leads'))
    expect(new Headers(leadsCall?.[1]?.headers).get('Authorization')).toBe('Bearer access-1')
    expect(screen.getByRole('button', { name: 'Account: Asha Rao' })).toBeVisible()
    expect(screen.queryByText('Demo')).toBeNull()
  })

  it('restore a session from the refresh cookie at start-up', async () => {
    const api = backend((call) =>
      call.path === '/auth/refresh'
        ? ok({ access_token: 'access-2', expires_in: 900 })
        : call.path === '/users/me'
          ? ok(ME)
          : undefined,
    )
    const { fetchMock } = renderApp('/leads', api.handler)

    expect(await screen.findByRole('table', { name: 'Leads' })).toBeVisible()
    const refresh = fetchMock.mock.calls.find(([url]) => url === '/api/v1/auth/refresh')
    expect(new Headers(refresh?.[1]?.headers).get('X-CSRF-Token')).toBe('csrf-value')
  })
})

describe('a session change in another tab (LLD 7.8.7)', () => {
  it('replaces the workspace with a neutral loading state while switching', async () => {
    const user = userEvent.setup()
    renderApp('/leads', backend().handler)
    await signIn(user)
    expect(await screen.findByRole('table', { name: 'Leads' })).toBeVisible()

    act(() => {
      sessionStore.switching()
    })

    expect(screen.getByText('Your session changed. Loading…')).toBeInTheDocument()
    expect(screen.queryByRole('table', { name: 'Leads' })).toBeNull()
    expect(sessionStore.accessToken()).toBeNull()
  })
})

describe('login', () => {
  it('checks the fields before sending anything', async () => {
    const user = userEvent.setup()
    const api = backend()
    renderApp('/login', api.handler)

    await user.click(await screen.findByRole('button', { name: 'Sign in' }))

    expect(screen.getByText('Enter your email address.')).toBeVisible()
    expect(screen.getByText('Enter your password.')).toBeVisible()
    expect(api.calls.some((c) => c.path === '/auth/login')).toBe(false)
  })

  it('shows a plain message for wrong credentials and keeps no password', async () => {
    const user = userEvent.setup()
    const api = backend((call) =>
      call.path === '/auth/login' ? fail(401, 'invalid_credentials') : undefined,
    )
    renderApp('/login', api.handler)

    await signIn(user)

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The email address or password is incorrect.',
    )
    expect(screen.getByLabelText(/^Password/)).toHaveValue('')
  })

  it('does not open a session for a Super Admin (MFA, platform console)', async () => {
    const user = userEvent.setup()
    const api = backend((call) =>
      call.path === '/auth/login'
        ? ok({ mfa_required: true, mfa_token: 'mfa', expires_in: 120 })
        : undefined,
    )
    const { router } = renderApp('/login', api.handler)

    await signIn(user)

    expect(await screen.findByRole('alert')).toHaveTextContent('platform console')
    expect(router.state.location.pathname).toBe('/login')
    expect(sessionStore.getState().status).toBe('anonymous')
  })
})

describe('an ended session', () => {
  it('goes to the session-expired page when the API answers 401', async () => {
    const user = userEvent.setup()
    const api = backend((call) =>
      call.path === `/leads/${LEAD.id}` ? fail(401, 'authentication_required') : undefined,
    )
    const { router } = renderApp(`/leads/${LEAD.id}`, api.handler)

    await signIn(user)

    expect(await screen.findByRole('heading', { name: 'Your session has ended' })).toBeVisible()
    expect(router.state.location.pathname).toBe('/session-expired')
  })

  it('signs out with the CSRF header and returns to the login page', async () => {
    const user = userEvent.setup()
    const api = backend()
    const { router, fetchMock } = renderApp('/dashboard', api.handler)
    await signIn(user)

    await user.click(await screen.findByRole('button', { name: 'Account: Asha Rao' }))
    const menu = await screen.findByRole('dialog', { name: 'Account' })
    expect(within(menu).getByText('Acme Traders')).toBeVisible()
    await user.click(within(menu).getByRole('button', { name: 'Sign out' }))

    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeVisible()
    expect(router.state.location.pathname).toBe('/login')
    const logout = fetchMock.mock.calls.find(([url]) => url === '/api/v1/auth/logout')
    expect(new Headers(logout?.[1]?.headers).get('X-CSRF-Token')).toBe('csrf-value')
  })
})

describe('password reset', () => {
  it('refuses a link without a valid token', async () => {
    renderApp('/reset-password', backend().handler)
    expect(await screen.findByRole('alert')).toHaveTextContent('incomplete or invalid')
  })

  it('validates the new password and posts the token from the fragment in the body', async () => {
    const user = userEvent.setup()
    const api = backend((call) => (call.path === '/auth/reset-password' ? noContent() : undefined))
    renderApp(`/reset-password#token=${TOKEN}`, api.handler)

    await user.type(await screen.findByLabelText(/^New password/), 'short')
    await user.click(screen.getByRole('button', { name: 'Set new password' }))
    expect(screen.getByText('Use at least 10 characters.')).toBeVisible()

    await user.clear(screen.getByLabelText(/^New password/))
    await user.type(screen.getByLabelText(/^New password/), 'a new secret 42')
    await user.type(screen.getByLabelText(/^Repeat the new password/), 'a new secret 42')
    await user.click(screen.getByRole('button', { name: 'Set new password' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Your password has been changed')
    const call = api.calls.find((c) => c.path === '/auth/reset-password')
    expect(call?.body).toEqual({ token: TOKEN, new_password: 'a new secret 42' })
    expect(call?.query.toString()).toBe('')
  })

  it('cannot ask for a reset link until a CAPTCHA provider is chosen', async () => {
    renderApp('/forgot-password', backend().handler)
    expect(await screen.findByRole('note')).toHaveTextContent('CAPTCHA provider')
    expect(screen.getByRole('button', { name: 'Send reset link' })).toBeDisabled()
  })
})

describe('CRM data of the previous user', () => {
  const VIEWER = {
    ...ME,
    id: 'u-vikram',
    full_name: 'Vikram Shah',
    email: 'vikram@example.com',
    role: 'viewer',
    permissions: [],
  }
  const ADMIN_LEAD = /Arjun/
  const isLeadList = (url: string) => url.startsWith('/api/v1/leads?') || url === '/api/v1/leads'

  /** The API for whoever signs in next, with answers the test can hold back. */
  function twoUsers() {
    const state = { account: ME as typeof VIEWER, expired: false }
    const held = new Map<string, (response: Response) => void>()
    const hold = new Set<string>()
    const api = backend((call) => {
      if (call.path === '/auth/login') {
        state.expired = false
        return ok({
          access_token: `access-${state.account.id}`,
          expires_in: 900,
          user: state.account,
          organization: ORG,
        })
      }
      if (state.expired && !call.path.startsWith('/auth/')) {
        return fail(401, 'authentication_required')
      }
      return undefined
    })
    const keyOf = (url: string, init?: RequestInit) => {
      if (isLeadList(url)) return 'leads'
      if (url.endsWith('/auth/logout')) return 'logout'
      return url.endsWith('/users/me') && init?.method === 'PATCH' ? 'profile' : ''
    }
    const handler: FetchHandler = (url, init) => {
      const key = keyOf(url, init)
      if (!hold.has(key)) return api.handler(url, init)
      return new Promise((resolve) => held.set(key, resolve))
    }
    return { state, hold, held, handler }
  }

  async function chooseSignOut(user: ReturnType<typeof userEvent.setup>) {
    await user.click(await screen.findByRole('button', { name: 'Account: Asha Rao' }))
    const menu = await screen.findByRole('dialog', { name: 'Account' })
    await user.click(within(menu).getByRole('button', { name: 'Sign out' }))
  }

  /** Signs the viewer in and opens the leads while their own answer is still pending. */
  async function viewerOpensLeads(
    user: ReturnType<typeof userEvent.setup>,
    api: ReturnType<typeof twoUsers>,
    router: ReturnType<typeof renderApp>['router'],
  ) {
    api.state.account = VIEWER
    api.hold.add('leads')
    await signIn(user)
    expect(await screen.findByRole('button', { name: 'Account: Vikram Shah' })).toBeVisible()
    await act(() => router.navigate('/leads'))
    await waitFor(() => {
      expect(api.held.has('leads')).toBe(true)
    })
  }

  it('is not shown to a viewer who signs in after an admin signs out', async () => {
    const user = userEvent.setup()
    const api = twoUsers()
    const { router } = renderApp('/leads', api.handler)
    await signIn(user)
    expect((await screen.findAllByText(ADMIN_LEAD)).length).toBeGreaterThan(0)

    await chooseSignOut(user)
    await viewerOpensLeads(user, api, router)

    expect(screen.queryAllByText(ADMIN_LEAD)).toHaveLength(0)
    await act(async () => {
      api.held.get('leads')?.(
        jsonResponse(200, {
          data: [{ ...LEAD, id: 'l-viewer', first_name: 'Nisha', last_name: 'Iyer' }],
          meta: { page: 1, page_size: 25, total_items: 1, total_pages: 1 },
          warnings: [],
        }),
      )
      await Promise.resolve()
    })
    expect((await screen.findAllByText(/Nisha/)).length).toBeGreaterThan(0)
    expect(screen.queryAllByText(ADMIN_LEAD)).toHaveLength(0)
  })

  it('disappears when sign-out begins, before the API answers', async () => {
    const user = userEvent.setup()
    const api = twoUsers()
    const { router, fetchMock, queryClient } = renderApp('/leads', api.handler)
    await signIn(user)
    expect((await screen.findAllByText(ADMIN_LEAD)).length).toBeGreaterThan(0)
    api.hold.add('logout')

    await chooseSignOut(user)

    await waitFor(() => {
      expect(api.held.has('logout')).toBe(true)
    })
    expect(screen.queryAllByText(ADMIN_LEAD)).toHaveLength(0)
    expect(queryClient.getQueryCache().getAll()).toHaveLength(0)
    expect(sessionStore.accessToken()).toBeNull()
    expect(router.state.location.pathname).toBe('/sign-out') // no login page yet
    // The request still proves who is signing out.
    const logout = fetchMock.mock.calls.find(([url]) => url === '/api/v1/auth/logout')
    const headers = new Headers(logout?.[1]?.headers)
    expect(headers.get('Authorization')).toBe('Bearer access-u-asha')
    expect(headers.get('X-CSRF-Token')).toBe('csrf-value')

    act(() => {
      api.held.get('logout')?.(noContent())
    })
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeVisible()
  })

  it('is cleared when the session expires, and not shown to the next user', async () => {
    const user = userEvent.setup()
    const api = twoUsers()
    const { router, queryClient } = renderApp('/leads', api.handler)
    await signIn(user)
    expect((await screen.findAllByText(ADMIN_LEAD)).length).toBeGreaterThan(0)

    api.state.expired = true
    await act(() => router.navigate('/contacts'))

    expect(await screen.findByRole('heading', { name: 'Your session has ended' })).toBeVisible()
    expect(queryClient.getQueryCache().getAll()).toHaveLength(0)

    await act(() => router.navigate('/login'))
    await viewerOpensLeads(user, api, router)
    expect(screen.queryAllByText(ADMIN_LEAD)).toHaveLength(0)
  })

  it.each([
    ['succeeds', () => ok({ ...ME, full_name: 'Asha Rao Mehta' })],
    ['is refused with a 401', () => fail(401, 'authentication_required')],
  ])('does not touch the viewer when a late profile save %s', async (_case, lateAnswer) => {
    const user = userEvent.setup()
    const api = twoUsers()
    const { fetchMock } = renderApp('/profile', api.handler)
    await signIn(user)
    const name = await screen.findByLabelText(/Full name/)
    await user.clear(name)
    await user.type(name, 'Asha Rao Mehta')
    api.hold.add('profile')
    await user.click(screen.getByRole('button', { name: 'Save details' }))
    await waitFor(() => {
      expect(api.held.has('profile')).toBe(true)
    })

    await chooseSignOut(user)
    api.state.account = VIEWER
    await signIn(user)
    expect(await screen.findByRole('button', { name: 'Account: Vikram Shah' })).toBeVisible()
    const before = sessionStore.getState()
    const refreshes = () =>
      fetchMock.mock.calls.filter(([url]) => url.endsWith('/auth/refresh')).length
    const refreshesBefore = refreshes()

    await act(async () => {
      api.held.get('profile')?.(lateAnswer())
      await new Promise((resolve) => setTimeout(resolve, 50))
    })

    expect(sessionStore.getState()).toEqual(before)
    expect(sessionStore.getState().user).toMatchObject({ id: 'u-vikram', role: 'viewer' })
    expect(sessionStore.accessToken()).toBe('access-u-vikram')
    expect(screen.getByRole('button', { name: 'Account: Vikram Shah' })).toBeVisible()
    // The admin's change is not sent again with the viewer's token.
    expect(refreshes()).toBe(refreshesBefore)
    const saves = fetchMock.mock.calls.filter(([, init]) => init?.method === 'PATCH')
    expect(saves).toHaveLength(1)
  })
})

describe('a sign-out the server does not confirm', () => {
  const WARNING = 'Sign-out not confirmed'

  async function signOut(user: ReturnType<typeof userEvent.setup>) {
    await user.click(await screen.findByRole('button', { name: 'Account: Asha Rao' }))
    const menu = await screen.findByRole('dialog', { name: 'Account' })
    await user.click(within(menu).getByRole('button', { name: 'Sign out' }))
  }

  it.each([
    ['a server error', () => fail(500, 'internal_error')],
    ['a network error', () => Promise.reject(new TypeError('Failed to fetch'))],
  ])('warns the user after %s, and a retry finishes it', async (_case, failure) => {
    const user = userEvent.setup()
    const api = backend()
    let down = true
    const { router, fetchMock, queryClient } = renderApp('/leads', (url, init) =>
      down && url.endsWith('/auth/logout') ? failure() : api.handler(url, init),
    )
    await signIn(user)
    expect(await screen.findByRole('table', { name: 'Leads' })).toBeVisible()

    await signOut(user)

    expect(await screen.findByRole('heading', { name: WARNING })).toBeVisible()
    expect(screen.getByRole('alert')).toHaveTextContent('has not confirmed that you are signed out')
    expect(queryClient.getQueryCache().getAll()).toHaveLength(0)
    expect(sessionStore.accessToken()).toBeNull()

    // Neither the login page nor the workspace opens meanwhile.
    for (const path of ['/login', '/leads']) {
      await act(() => router.navigate(path))
      expect(await screen.findByRole('heading', { name: WARNING })).toBeVisible()
    }

    await user.click(screen.getByRole('button', { name: 'Try again' })) // still down
    expect(await screen.findByRole('heading', { name: WARNING })).toBeVisible()

    down = false
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeVisible()
    const logouts = fetchMock.mock.calls.filter(([url]) => url.endsWith('/auth/logout'))
    expect(logouts).toHaveLength(3)
    for (const [, init] of logouts) {
      expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer access-1')
    }
  })

  it('does not restore the session when the page is reloaded, and can still finish', async () => {
    const user = userEvent.setup()
    const api = backend((call) =>
      call.path === '/auth/refresh' // the server still accepts the cookie
        ? ok({ access_token: 'access-2', expires_in: 900 })
        : call.path === '/users/me'
          ? ok(ME)
          : undefined,
    )
    const { router, fetchMock } = renderApp('/sign-out', api.handler) // a new page load

    expect(await screen.findByRole('heading', { name: WARNING })).toBeVisible()
    expect(api.calls).toHaveLength(0)
    await act(() => router.navigate('/leads'))
    expect(await screen.findByRole('heading', { name: WARNING })).toBeVisible()

    await user.click(screen.getByRole('button', { name: 'Try again' }))

    // The reload forgot who was leaving, so the user confirms whose session it is.
    const confirm = await screen.findByRole('button', { name: 'Sign out Asha Rao' })
    expect(screen.getByRole('alert')).toHaveTextContent('asha@example.com')
    expect(api.calls.map((c) => c.path)).toEqual(['/auth/refresh', '/users/me'])
    expect(sessionStore.accessToken()).toBeNull()
    await user.click(confirm)

    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeVisible()
    // The cookie gave a token for the sign-out only: no CRM data was read.
    expect(api.calls.map((c) => c.path)).toEqual(['/auth/refresh', '/users/me', '/auth/logout'])
    const logout = fetchMock.mock.calls.find(([url]) => url.endsWith('/auth/logout'))
    expect(new Headers(logout?.[1]?.headers).get('Authorization')).toBe('Bearer access-2')
  })
})

describe('notifications', () => {
  it('shows the unread count, the list, and marks everything as read', async () => {
    const user = userEvent.setup()
    let unread = 2
    const api = backend((call) => {
      if (call.path === '/notifications/unread-count') return ok({ unread })
      if (call.path === '/notifications')
        return ok([
          {
            id: 'n1',
            type: 'lead_assigned',
            actor: { id: 'u-priya', full_name: 'Priya Nair' },
            target: { type: 'lead', id: LEAD.id, label: 'Arjun Desai', visible: true },
            created_at: '2026-12-10T10:00:00Z',
            read_at: null,
          },
          {
            id: 'n2',
            type: 'task_overdue',
            actor: null,
            target: { type: 'task', id: 't9', label: null, visible: false },
            created_at: '2026-12-09T10:00:00Z',
            read_at: null,
          },
        ])
      if (call.path === '/notifications/read-all') {
        unread = 0
        return noContent()
      }
      return undefined
    })
    renderApp('/dashboard', api.handler)
    await signIn(user)

    await user.click(await screen.findByRole('button', { name: 'Notifications, 2 unread' }))
    const panel = await screen.findByRole('dialog', { name: 'Notifications' })
    expect(await within(panel).findByRole('link', { name: /Lead assigned/ })).toHaveAttribute(
      'href',
      `/leads/${LEAD.id}`,
    )
    expect(within(panel).getByText(/Record no longer visible to you/)).toBeVisible()

    await user.click(within(panel).getByRole('button', { name: 'Mark all as read' }))
    expect(await screen.findByRole('button', { name: 'Notifications' })).toBeVisible()
  })
})
