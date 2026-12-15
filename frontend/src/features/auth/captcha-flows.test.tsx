/**
 * The CAPTCHA-protected forms with a stand-in provider: what they would send once a
 * provider is chosen (OQ7-1). No provider script is loaded; the token is fixed.
 */
import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type * as EnvModule from '@/config/env'

import type * as CaptchaModule from './captcha'
import { renderApp } from '@/test/render-app'
import { backend, fail, ok } from '@/test/session-fixtures'

import { sessionStore } from './session-store'

vi.mock('@/config/env', async (importOriginal) => {
  const actual = await importOriginal<typeof EnvModule>()
  return { ...actual, env: { ...actual.env, authMode: 'session' } }
})
vi.mock('./captcha', async (importOriginal) => {
  const actual = await importOriginal<typeof CaptchaModule>()
  return { ...actual, captchaProvider: { token: () => Promise.resolve('captcha-token') } }
})

beforeEach(() => {
  sessionStore.reset()
})

async function fillSignup(user: ReturnType<typeof userEvent.setup>) {
  await user.type(await screen.findByLabelText(/^Organization name/), 'Acme Traders')
  await user.type(screen.getByLabelText(/^Business email/), 'hello@acme.example')
  await user.type(screen.getByLabelText(/^Contact number/), '+91 98765 43210')
  await user.type(screen.getByLabelText(/^Country/), 'in')
  await user.type(screen.getByLabelText(/^Currency/), 'inr')
  await user.selectOptions(screen.getByLabelText(/^Time zone/), 'UTC')
  await user.type(screen.getByLabelText(/^Full name/), 'Asha Rao')
  await user.type(screen.getByLabelText(/^Email address/), 'asha@acme.example')
  await user.type(screen.getByLabelText(/^Password/), 'first admin 1')
  await user.type(screen.getByLabelText(/^Repeat the password/), 'first admin 1')
}

describe('signup (AUTH-API-01)', () => {
  it('shows each field error next to its field and sends nothing', async () => {
    const user = userEvent.setup()
    const api = backend()
    renderApp('/signup', api.handler)

    await user.click(await screen.findByRole('button', { name: 'Create organization' }))

    expect(screen.getByLabelText(/^Organization name/)).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByText('Enter a two-letter country code, for example IN.')).toBeVisible()
    expect(screen.getByText('Enter a three-letter currency code, for example INR.')).toBeVisible()
    expect(screen.getByText('Use at least 10 characters.')).toBeVisible()
    expect(api.calls.some((c) => c.path === '/auth/signup')).toBe(false)
  })

  it('sends the approved SignupRequest and always shows the same confirmation', async () => {
    const user = userEvent.setup()
    const api = backend((call) =>
      call.path === '/auth/signup' ? ok({ status: 'accepted' }) : undefined,
    )
    renderApp('/signup', api.handler)
    await fillSignup(user)
    await user.click(screen.getByRole('button', { name: 'Create organization' }))

    expect(await screen.findByRole('heading', { name: 'Check your email' })).toBeVisible()
    expect(api.calls.find((c) => c.path === '/auth/signup')?.body).toEqual({
      organization: {
        name: 'Acme Traders',
        business_email: 'hello@acme.example',
        contact_number: '+91 98765 43210',
        default_country: 'IN',
        currency: 'INR',
        default_timezone: 'UTC',
      },
      admin: { full_name: 'Asha Rao', email: 'asha@acme.example', password: 'first admin 1' },
      captcha_token: 'captcha-token',
    })
  })

  it('shows a failed CAPTCHA and the rate limit plainly', async () => {
    const user = userEvent.setup()
    let status = 422
    const api = backend((call) =>
      call.path === '/auth/signup'
        ? fail(status, status === 422 ? 'captcha_failed' : 'rate_limited')
        : undefined,
    )
    renderApp('/signup', api.handler)
    await fillSignup(user)
    await user.click(screen.getByRole('button', { name: 'Create organization' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('The CAPTCHA check failed')

    status = 429
    await user.type(screen.getByLabelText(/^Password/), 'first admin 1')
    await user.type(screen.getByLabelText(/^Repeat the password/), 'first admin 1')
    await user.click(screen.getByRole('button', { name: 'Create organization' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Too many attempts')
  })
})

describe('resend verification (AUTH-API-03)', () => {
  it('sends the address with a CAPTCHA token and shows the same answer in all cases', async () => {
    const user = userEvent.setup()
    const api = backend((call) =>
      call.path === '/auth/verify-email/resend' ? ok({ status: 'accepted' }) : undefined,
    )
    renderApp('/verify-email', api.handler)

    await user.type(await screen.findByLabelText(/^Email address/), 'asha@acme.example')
    await user.click(screen.getByRole('button', { name: 'Send a new link' }))

    expect(await screen.findByRole('status')).toHaveTextContent('If that address belongs')
    expect(api.calls.find((c) => c.path === '/auth/verify-email/resend')?.body).toEqual({
      email: 'asha@acme.example',
      captcha_token: 'captcha-token',
    })
  })
})
