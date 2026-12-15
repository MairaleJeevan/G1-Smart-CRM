/**
 * Account workflows in session mode against the fake production API (approved LLD 3.8.1,
 * 3.8.2): email verification, invitation acceptance, email-change confirmation, the
 * profile page, and the forms that wait for a CAPTCHA provider (OQ7-1).
 */
import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type * as EnvModule from '@/config/env'
import { renderApp } from '@/test/render-app'
import { ME, TOKEN, backend, fail, noContent, ok, signIn } from '@/test/session-fixtures'

import { sessionStore } from './session-store'

vi.mock('@/config/env', async (importOriginal) => {
  const actual = await importOriginal<typeof EnvModule>()
  return { ...actual, env: { ...actual.env, authMode: 'session' } }
})

beforeEach(() => {
  sessionStore.reset()
  vi.spyOn(document, 'cookie', 'get').mockReturnValue('__Host-g1_csrf=csrf-value')
})

describe('links between the account pages', () => {
  it('lead from sign-in to signup and to a new verification link', async () => {
    const user = userEvent.setup()
    const api = backend((call) =>
      call.path === '/auth/login' ? fail(403, 'email_not_verified') : undefined,
    )
    const { router } = renderApp('/login', api.handler)
    expect(await screen.findByRole('link', { name: 'Create an organization' })).toHaveAttribute(
      'href',
      '/signup',
    )

    await signIn(user)
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Verify your email address first')
    await user.click(within(alert).getByRole('link', { name: 'Send a new link' }))

    expect(await screen.findByRole('heading', { name: 'Verify your email' })).toBeVisible()
    expect(router.state.location.pathname).toBe('/verify-email')
  })
})

describe('forms that need a CAPTCHA (OQ7-1 open)', () => {
  it('signup shows every AUTH-01 field but cannot be sent', async () => {
    const user = userEvent.setup()
    const api = backend()
    renderApp('/signup', api.handler)

    expect(await screen.findByRole('heading', { name: 'Create your organization' })).toBeVisible()
    for (const label of [
      /^Organization name/,
      /^Business email/,
      /^Contact number/,
      /^Country/,
      /^Currency/,
      /^Time zone/,
      /^Full name/,
      /^Email address/,
      /^Password/,
    ]) {
      expect(screen.getByLabelText(label)).toBeVisible()
    }
    expect(screen.getByRole('note')).toHaveTextContent('CAPTCHA provider')
    const submit = screen.getByRole('button', { name: 'Create organization' })
    expect(submit).toBeDisabled()
    await user.click(submit)
    expect(api.calls.some((c) => c.path === '/auth/signup')).toBe(false)
  })

  it('resending a verification link cannot be sent either', async () => {
    renderApp('/verify-email', backend().handler)
    expect(await screen.findByRole('note')).toHaveTextContent('CAPTCHA provider')
    expect(screen.getByRole('button', { name: 'Send a new link' })).toBeDisabled()
  })
})

describe('email verification', () => {
  it('posts the fragment token once, removes it from the address bar, and confirms', async () => {
    const api = backend((call) => (call.path === '/auth/verify-email' ? noContent() : undefined))
    const { router } = renderApp(`/verify-email#token=${TOKEN}`, api.handler)

    expect(await screen.findByRole('heading', { name: 'Email verified' })).toBeVisible()
    const calls = api.calls.filter((c) => c.path === '/auth/verify-email')
    expect(calls).toHaveLength(1)
    expect(calls[0]?.body).toEqual({ token: TOKEN })
    expect(router.state.location.hash).toBe('')
    expect(screen.getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/login')
  })

  it('explains an expired link and offers a new one', async () => {
    const api = backend((call) =>
      call.path === '/auth/verify-email' ? fail(422, 'invalid_token') : undefined,
    )
    renderApp(`/verify-email#token=${TOKEN}`, api.handler)

    expect(await screen.findByRole('alert')).toHaveTextContent('invalid or has expired')
    expect(screen.getByRole('button', { name: 'Send a new link' })).toBeVisible()
  })
})

describe('invitation acceptance', () => {
  it('refuses a link without a token', async () => {
    renderApp('/accept-invitation', backend().handler)
    expect(await screen.findByRole('alert')).toHaveTextContent('incomplete or invalid')
  })

  it('validates the fields, then posts the token, name and password', async () => {
    const user = userEvent.setup()
    const api = backend((call) => (call.path === '/auth/accept-invite' ? noContent() : undefined))
    const { router } = renderApp(`/accept-invitation#token=${TOKEN}`, api.handler)

    await user.click(await screen.findByRole('button', { name: 'Join organization' }))
    expect(screen.getByText('Use at least 2 characters.')).toBeVisible()
    expect(screen.getByText('Use at least 10 characters.')).toBeVisible()
    expect(router.state.location.hash).toBe('')

    await user.type(screen.getByLabelText(/^Full name/), '  Meera Iyer ')
    await user.type(screen.getByLabelText(/^Password/), 'invited user 7')
    await user.type(screen.getByLabelText(/^Repeat the password/), 'invited user 7')
    await user.click(screen.getByRole('button', { name: 'Join organization' }))

    expect(await screen.findByRole('status')).toHaveTextContent('Your account is ready')
    expect(api.calls.find((c) => c.path === '/auth/accept-invite')?.body).toEqual({
      token: TOKEN,
      full_name: 'Meera Iyer',
      password: 'invited user 7',
    })
  })

  it('shows an expired or cancelled invitation as an invalid link', async () => {
    const user = userEvent.setup()
    const api = backend((call) =>
      call.path === '/auth/accept-invite' ? fail(422, 'invalid_token') : undefined,
    )
    renderApp(`/accept-invitation#token=${TOKEN}`, api.handler)

    await user.type(await screen.findByLabelText(/^Full name/), 'Meera Iyer')
    await user.type(screen.getByLabelText(/^Password/), 'invited user 7')
    await user.type(screen.getByLabelText(/^Repeat the password/), 'invited user 7')
    await user.click(screen.getByRole('button', { name: 'Join organization' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('invalid or has expired')
    expect(screen.getByLabelText(/^Password/)).toHaveValue('')
  })
})

describe('email change confirmation', () => {
  it('confirms the new address', async () => {
    const api = backend((call) =>
      call.path === '/auth/change-email/confirm' ? noContent() : undefined,
    )
    renderApp(`/confirm-email-change#token=${TOKEN}`, api.handler)

    expect(await screen.findByRole('heading', { name: 'Email address changed' })).toBeVisible()
    expect(api.calls.find((c) => c.path === '/auth/change-email/confirm')?.body).toEqual({
      token: TOKEN,
    })
  })

  it('explains a 409 conflict', async () => {
    const api = backend((call) =>
      call.path === '/auth/change-email/confirm' ? fail(409, 'conflict') : undefined,
    )
    renderApp(`/confirm-email-change#token=${TOKEN}`, api.handler)
    expect(await screen.findByRole('alert')).toHaveTextContent('no longer available')
  })
})

describe('profile', () => {
  it('opens from the account menu and saves only the changed fields', async () => {
    const user = userEvent.setup()
    const api = backend((call) =>
      call.method === 'PATCH' && call.path === '/users/me'
        ? ok({ ...ME, full_name: 'Asha R.' })
        : undefined,
    )
    const { router } = renderApp('/dashboard', api.handler)
    await signIn(user)

    await user.click(await screen.findByRole('button', { name: 'Account: Asha Rao' }))
    await user.click(await screen.findByRole('link', { name: 'Your profile' }))
    expect(await screen.findByRole('heading', { name: 'Your profile' })).toBeVisible()
    expect(router.state.location.pathname).toBe('/profile')

    const name = screen.getByLabelText(/^Full name/)
    await user.clear(name)
    await user.type(name, 'Asha R.')
    await user.click(screen.getByRole('button', { name: 'Save details' }))

    expect(await screen.findByText('Saved.')).toBeVisible()
    const patch = api.calls.find((c) => c.method === 'PATCH' && c.path === '/users/me')
    expect(patch?.body).toEqual({ full_name: 'Asha R.' })
    expect(screen.getByRole('button', { name: 'Account: Asha R.' })).toBeVisible()
  })

  it('shows a wrong current password next to the field and keeps no password', async () => {
    const user = userEvent.setup()
    const api = backend((call) =>
      call.path === '/users/me/password' ? fail(422, 'current_password_incorrect') : undefined,
    )
    renderApp('/profile', api.handler)
    await signIn(user)

    const card = await screen.findByRole('region', { name: 'Password' })
    await user.type(within(card).getByLabelText(/^Current password/), 'wrong password 1')
    await user.type(within(card).getByLabelText(/^New password/), 'brand new pass 2')
    await user.type(within(card).getByLabelText(/^Repeat the new password/), 'brand new pass 2')
    await user.click(within(card).getByRole('button', { name: 'Change password' }))

    expect(await within(card).findByText('The current password is incorrect.')).toBeVisible()
    expect(within(card).getByLabelText(/^Current password/)).toHaveAttribute('aria-invalid', 'true')
    expect(within(card).getByLabelText(/^New password/)).toHaveValue('')
    expect(api.calls.find((c) => c.path === '/users/me/password')?.body).toEqual({
      current_password: 'wrong password 1',
      new_password: 'brand new pass 2',
    })
  })

  it('refuses a new password equal to the current one without calling the API', async () => {
    const user = userEvent.setup()
    const api = backend()
    renderApp('/profile', api.handler)
    await signIn(user)

    const card = await screen.findByRole('region', { name: 'Password' })
    await user.type(within(card).getByLabelText(/^Current password/), 'same password 1')
    await user.type(within(card).getByLabelText(/^New password/), 'same password 1')
    await user.type(within(card).getByLabelText(/^Repeat the new password/), 'same password 1')
    await user.click(within(card).getByRole('button', { name: 'Change password' }))

    expect(within(card).getByText('Choose a password you are not using now.')).toBeVisible()
    expect(api.calls.some((c) => c.path === '/users/me/password')).toBe(false)
  })

  it('requests an email change with the current password', async () => {
    const user = userEvent.setup()
    const api = backend((call) =>
      call.path === '/auth/change-email' ? ok({ status: 'accepted' }) : undefined,
    )
    renderApp('/profile', api.handler)
    await signIn(user)

    const card = await screen.findByRole('region', { name: 'Email address' })
    await user.type(within(card).getByLabelText(/^New email address/), 'asha.rao@example.com')
    await user.type(within(card).getByLabelText(/^Current password/), 'correct horse 1')
    await user.click(within(card).getByRole('button', { name: 'Change email' }))

    expect(await within(card).findByRole('status')).toHaveTextContent('confirmation link')
    expect(api.calls.find((c) => c.path === '/auth/change-email')?.body).toEqual({
      current_password: 'correct horse 1',
      new_email: 'asha.rao@example.com',
    })
  })
})
