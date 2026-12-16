/** Demo mode (the default): no sign-in, the shell's demo badge, breadcrumbs, account pages. */
import { screen, waitFor, within } from '@testing-library/react'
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

  it.each(['/login', '/signup', '/forgot-password', '/verify-email', '/session-expired'])(
    'explains on %s that the demo needs no sign-in',
    async (path) => {
      renderApp(path, fakeCrm().handler)
      expect(await screen.findByRole('link', { name: 'Open the demo workspace' })).toHaveAttribute(
        'href',
        '/dashboard',
      )
    },
  )

  it('lists every screen and every create action (the demo acts as its Org Admin)', async () => {
    renderApp('/leads', fakeCrm().handler)
    expect(await screen.findByRole('button', { name: 'New lead' })).toBeVisible()
    const nav = mainNav()
    expect(within(nav).getByRole('link', { name: 'Reports' })).toBeVisible()
    expect(within(nav).getByRole('link', { name: 'AI Copilot' })).toBeVisible()
  })

  it('explains that the profile needs real accounts', async () => {
    renderApp('/profile', fakeCrm().handler)
    expect(await screen.findByRole('heading', { name: 'Your profile' })).toBeVisible()
    expect(screen.getByText(/no profile to edit/)).toBeVisible()
  })

  it('has no sign-out to finish: /sign-out opens the workspace', async () => {
    const api = fakeCrm()
    const { router } = renderApp('/sign-out', api.handler)
    await waitFor(() => {
      expect(router.state.location.pathname).toBe('/dashboard')
    })
    expect(api.calls.some((c) => c.path.startsWith('/auth/'))).toBe(false)
  })

  it('never sends a login from the demo', async () => {
    renderApp('/login', fakeCrm().handler)
    expect(await screen.findByRole('button', { name: 'Sign in' })).toBeDisabled()
  })
})

/** The sidebar's navigation (the menu sheet holds a second copy when open). */
function mainNav(): HTMLElement {
  const [nav] = screen.getAllByRole('navigation', { name: 'Main' })
  if (!nav) throw new Error('No main navigation')
  return nav
}
