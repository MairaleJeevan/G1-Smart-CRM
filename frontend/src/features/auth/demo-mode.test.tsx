/** Demo mode (the default): no sign-in, the shell's demo badge, breadcrumbs, account pages. */
import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { LEAD, fakeCrm } from '@/test/fake-crm'
import { renderApp } from '@/test/render-app'

describe('demo mode', () => {
  it('opens the workspace without sign-in and shows no account or notifications', async () => {
    const { router } = renderApp('/dashboard', fakeCrm().handler)

    expect(await screen.findByRole('region', { name: 'Key figures' })).toBeVisible()
    expect(router.state.location.pathname).toBe('/dashboard')
    expect(screen.getAllByText('Demo').length).toBeGreaterThan(0)
    expect(screen.queryByRole('button', { name: /^Account/ })).toBeNull()
    expect(screen.queryByRole('button', { name: /^Notifications/ })).toBeNull()
  })

  it('shows breadcrumbs on a detail page', async () => {
    renderApp(`/leads/${LEAD.id}`, fakeCrm().handler)

    const trail = await screen.findByRole('navigation', { name: 'Breadcrumb' })
    expect(within(trail).getByRole('link', { name: 'Leads' })).toHaveAttribute('href', '/leads')
    expect(within(trail).getByText('Lead')).toHaveAttribute('aria-current', 'page')
  })

  it.each(['/login', '/forgot-password', '/session-expired'])(
    'explains on %s that the demo needs no sign-in',
    async (path) => {
      renderApp(path, fakeCrm().handler)
      expect(await screen.findByRole('link', { name: 'Open the demo workspace' })).toHaveAttribute(
        'href',
        '/dashboard',
      )
    },
  )

  it('never sends a login from the demo', async () => {
    renderApp('/login', fakeCrm().handler)
    expect(await screen.findByRole('button', { name: 'Sign in' })).toBeDisabled()
  })
})
