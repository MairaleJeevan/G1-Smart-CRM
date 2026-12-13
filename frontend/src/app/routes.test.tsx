import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { renderApp } from '@/test/render-app'

import { SCREEN_PAGES } from './routes'
import { SCREENS } from './screens'

/** The real route table; API calls fail as if the backend were down (see render-app). */
function renderAt(path: string) {
  return renderApp(path).router
}

describe('routes', () => {
  it('redirects / to the dashboard', async () => {
    const router = renderAt('/')

    expect(await screen.findByRole('heading', { level: 1, name: 'Dashboard' })).toBeVisible()
    expect(router.state.location.pathname).toBe('/dashboard')
  })

  it('gives every navigation screen a real page (no placeholders)', () => {
    expect(Object.keys(SCREEN_PAGES).sort()).toEqual(SCREENS.map((s) => s.id).sort())
  })

  it.each(SCREENS.map((s) => [s.path, s.title] as const))(
    '%s renders its page and an error state when the backend is down',
    async (path, title) => {
      renderAt(path)

      expect(await screen.findByRole('heading', { level: 1, name: title })).toBeVisible()
      expect(
        (await screen.findAllByRole('heading', { name: 'The demo backend could not be reached' }))
          .length,
      ).toBeGreaterThan(0)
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
    renderAt('/companies')

    const nav = await screen.findByRole('navigation', { name: 'Main' })
    expect(within(nav).getByRole('link', { name: 'Companies' })).toHaveAttribute(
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
    renderAt('/companies')

    const banner = await screen.findByRole('note', { name: 'Demo mode' })
    expect(banner).toHaveTextContent(/Not production-ready/)
    expect(banner).toHaveTextContent(/no sign-in/)
    expect(screen.getAllByText('Demo Mode').length).toBeGreaterThan(0)
  })
})
