/**
 * The app in session mode (VITE_AUTH_MODE=session) against a fake production API:
 * protected routes, login, session expiry, logout with CSRF, password reset and the
 * notifications bell. The fake answers the approved LLD 3.8.1, 3.8.2 and 3.8.14 shapes.
 */
import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type * as EnvModule from '@/config/env'
import { LEAD, fakeCrm, type Call } from '@/test/fake-crm'
import { jsonResponse, renderApp } from '@/test/render-app'

import { sessionStore } from './session-store'

vi.mock('@/config/env', async (importOriginal) => {
  const actual = await importOriginal<typeof EnvModule>()
  return { ...actual, env: { ...actual.env, authMode: 'session' } }
})

const ME = {
  id: 'u-asha',
  full_name: 'Asha Rao',
  email: 'asha@example.com',
  role: 'org_admin',
  team_id: null,
  timezone: 'Asia/Kolkata',
  permissions: ['record.create'],
}
const ORG = {
  id: 'org-1',
  name: 'Acme Traders',
  currency: 'INR',
  default_country: 'IN',
  default_timezone: 'Asia/Kolkata',
  status: 'active',
  ai_enabled: false,
}
const TOKEN = 'a'.repeat(43)
const ok = (data: unknown) => jsonResponse(200, { data, warnings: [] })
const fail = (status: number, code: string) =>
  jsonResponse(status, { error: { code, message: code, details: [], reference_id: 'ref-1' } })
const noContent = () => new Response(null, { status: 204 })

/** The production API: auth answers here, CRM paths fall through to the fake CRM. */
function backend(extra?: (call: Call) => Response | undefined) {
  return fakeCrm((call) => {
    const custom = extra?.(call)
    if (custom) return custom
    switch (`${call.method} ${call.path}`) {
      case 'POST /auth/refresh':
        return fail(401, 'invalid_refresh') // no session at start-up
      case 'POST /auth/login':
        return ok({ access_token: 'access-1', expires_in: 900, user: ME, organization: ORG })
      case 'POST /auth/logout':
        return noContent()
      case 'GET /notifications/unread-count':
        return ok({ unread: 0 })
      default:
        return undefined
    }
  })
}

async function signIn(user: ReturnType<typeof userEvent.setup>) {
  await user.type(await screen.findByLabelText(/Email address/), 'asha@example.com')
  await user.type(screen.getByLabelText(/^Password/), 'correct horse 1')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))
}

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
