import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { describe, expect, it } from 'vitest'

import { routes } from './routes'
import { SCREENS } from './screens'

function renderAt(path: string) {
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(<RouterProvider router={router} />)
  return router
}

describe('routes', () => {
  it('redirects / to the dashboard', async () => {
    const router = renderAt('/')

    expect(await screen.findByRole('heading', { level: 1, name: 'Dashboard' })).toBeVisible()
    expect(router.state.location.pathname).toBe('/dashboard')
  })

  it.each(SCREENS.map((s) => [s.path, s.title] as const))(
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

  it('says the build is not connected to the API', async () => {
    renderAt('/dashboard')

    expect(await screen.findByText('Foundation preview')).toBeVisible()
  })
})
