import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { renderApp } from '@/test/render-app'

import { DEMO_SCREEN_PAGES } from './routes'
import { SCREENS } from './screens'

/** The real route table; API calls fail as if the backend were down (see render-app). */
function renderAt(path: string) {
  return renderApp(path).router
}

const PLACEHOLDER_SCREENS = SCREENS.filter((s) => !(s.id in DEMO_SCREEN_PAGES))

describe('routes', () => {
  it('redirects / to the dashboard', async () => {
    const router = renderAt('/')

    expect(await screen.findByRole('heading', { level: 1, name: 'Dashboard' })).toBeVisible()
    expect(router.state.location.pathname).toBe('/dashboard')
  })

  it('serves Dashboard and Leads from the demo, and nothing else', () => {
    expect(Object.keys(DEMO_SCREEN_PAGES).sort()).toEqual(['dashboard', 'leads'])
  })

  it.each(PLACEHOLDER_SCREENS.map((s) => [s.path, s.title] as const))(
    '%s shows a "not available yet" page and no records',
    async (path, title) => {
      renderAt(path)

      expect(await screen.findByRole('heading', { level: 1, name: title })).toBeVisible()
      expect(
        screen.getByRole('heading', { name: 'This screen is not available yet' }),
      ).toBeVisible()
      expect(screen.queryByRole('table')).not.toBeInTheDocument()
    },
  )

  it('shows the not found page for an unknown address', async () => {
    renderAt('/no-such-page')

    expect(await screen.findByRole('heading', { level: 1, name: 'Page not found' })).toBeVisible()
    expect(screen.getByRole('link', { name: 'Go to the dashboard' })).toHaveAttribute(
      'href',
      '/dashboard',
    )
  })
})

describe('AppShell', () => {
  it('offers a skip link to the main content', async () => {
    renderAt('/leads')

    const skip = await screen.findByRole('link', { name: 'Skip to main content' })
    expect(skip).toHaveAttribute('href', '#main-content')
    expect(screen.getByRole('main')).toHaveAttribute('id', 'main-content')
  })

  it('marks the current page in the navigation', async () => {
    renderAt('/customers')

    const nav = await screen.findByRole('navigation', { name: 'Main' })
    expect(within(nav).getByRole('link', { name: 'Customers' })).toHaveAttribute(
      'aria-current',
      'page',
    )
    expect(within(nav).getByRole('link', { name: 'Leads' })).not.toHaveAttribute('aria-current')
  })

  it('opens the mobile menu and closes it after navigating', async () => {
    const user = userEvent.setup()
    const router = renderAt('/dashboard')

    await user.click(await screen.findByRole('button', { name: 'Open navigation menu' }))
    const dialog = await screen.findByRole('dialog', { name: 'Navigation' })
    await user.click(within(dialog).getByRole('link', { name: 'Tasks' }))

    expect(router.state.location.pathname).toBe('/tasks')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('labels the application as Demo Mode on every page', async () => {
    renderAt('/customers')

    const banner = await screen.findByRole('note', { name: 'Demo mode' })
    expect(banner).toHaveTextContent(/Not production-ready/)
    expect(banner).toHaveTextContent(/no sign-in/)
    expect(screen.getAllByText('Demo Mode').length).toBeGreaterThan(0)
  })
})
