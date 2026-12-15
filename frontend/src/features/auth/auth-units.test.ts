import { describe, expect, it, vi } from 'vitest'

import { crumbsFor } from '@/components/layout/crumb-trail'
import { createApiClient } from '@/lib/api/client'
import { ApiError } from '@/lib/api/errors'

import { tokenFromFragment } from './api'
import { csrfHeaders, readCsrfToken } from './csrf'
import { typeLabel } from './notification-labels'
import { returnPath } from './return-path'
import { passwordSchema } from './schemas'
import { createSessionStore } from './session-store'

const ME = {
  id: 'u',
  full_name: 'A',
  email: 'a@example.com',
  role: 'org_admin',
  team_id: null,
  timezone: 'UTC',
  permissions: [],
}

describe('session store', () => {
  it('keeps the token in memory and ends an authenticated session once', () => {
    const store = createSessionStore()
    const listener = vi.fn()
    store.subscribe(listener)
    expect(store.getState().status).toBe('unknown')

    store.signedIn('t1', ME, null)
    expect(store.accessToken()).toBe('t1')
    store.tokenRefreshed('t2')
    expect(store.accessToken()).toBe('t2')

    store.expired()
    store.expired()
    expect(store.getState().status).toBe('expired')
    expect(store.accessToken()).toBeNull()
    expect(listener).toHaveBeenCalledTimes(2)
  })

  it('does not turn an anonymous visitor into an expired session', () => {
    const store = createSessionStore()
    store.signedOut()
    store.expired()
    expect(store.getState().status).toBe('anonymous')
  })
})

describe('API client with a session', () => {
  it('sends the bearer token and reports a 401', async () => {
    const onUnauthorized = vi.fn()
    const fetchFn = vi.fn(() =>
      Promise.resolve(
        new Response(
          JSON.stringify({
            error: {
              code: 'authentication_required',
              message: 'x',
              details: [],
              reference_id: 'r',
            },
          }),
          { status: 401, headers: { 'Content-Type': 'application/json' } },
        ),
      ),
    )
    const client = createApiClient(fetchFn, '/api/v1', { accessToken: () => 'tok', onUnauthorized })

    await expect(client.requestNoContent('/x')).rejects.toBeInstanceOf(ApiError)
    const init = (fetchFn.mock.calls[0] as unknown as [string, RequestInit])[1]
    expect(new Headers(init.headers).get('Authorization')).toBe('Bearer tok')
    expect(onUnauthorized).toHaveBeenCalledOnce()
  })

  it('sends no credential header without a session', async () => {
    const fetchFn = vi.fn(() => Promise.resolve(new Response(null, { status: 204 })))
    await createApiClient(fetchFn, '/demo/api/v1').requestNoContent('/x')
    const init = (fetchFn.mock.calls[0] as unknown as [string, RequestInit])[1]
    expect(new Headers(init.headers).has('Authorization')).toBe(false)
  })
})

describe('helpers', () => {
  it('reads the CSRF cookie', () => {
    expect(readCsrfToken('a=1; __Host-g1_csrf=abc.def; b=2')).toBe('abc.def')
    expect(readCsrfToken('a=1')).toBeNull()
    expect(csrfHeaders('a=1')).toEqual({})
  })

  it('accepts only a 43-character base64url token from the fragment', () => {
    const token = 'A'.repeat(43)
    expect(tokenFromFragment(`#token=${token}`)).toBe(token)
    expect(tokenFromFragment('#token=short')).toBeNull()
    expect(tokenFromFragment('')).toBeNull()
  })

  it.each([
    [{ from: '/leads?status=new' }, '/leads?status=new'],
    [{ from: '//evil.example' }, '/dashboard'],
    [{ from: 'https://evil.example' }, '/dashboard'],
    [null, '/dashboard'],
  ])('returns only to a path inside the app (%o)', (state, expected) => {
    expect(returnPath(state)).toBe(expected)
  })

  it('applies the AUTH-03 password policy', () => {
    expect(passwordSchema.safeParse('abcdefghij1').success).toBe(true)
    expect(passwordSchema.safeParse('abcdefghij').success).toBe(false)
    expect(passwordSchema.safeParse('1234567890').success).toBe(false)
    expect(passwordSchema.safeParse('a1').success).toBe(false)
  })

  it('builds breadcrumbs for list and detail pages', () => {
    expect(crumbsFor('/leads')).toEqual([{ label: 'Leads' }])
    expect(crumbsFor('/deals/d1')).toEqual([{ label: 'Deals', to: '/deals' }, { label: 'Deal' }])
    expect(crumbsFor('/nowhere')).toEqual([])
  })

  it('shows notification codes as words', () => {
    expect(typeLabel('lead_assigned')).toBe('Lead assigned')
  })
})
