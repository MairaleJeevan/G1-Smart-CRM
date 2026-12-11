import { render, screen } from '@testing-library/react'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { describe, expect, it, vi } from 'vitest'

import { ApiError } from '@/lib/api/errors'

import { RouteErrorPage } from './RouteErrorPage'

function renderThrowing(error: unknown) {
  const router = createMemoryRouter([
    {
      path: '/',
      loader: () => {
        throw error
      },
      element: null,
      errorElement: <RouteErrorPage />,
    },
  ])
  render(<RouterProvider router={router} />)
}

describe('RouteErrorPage', () => {
  it('shows the API reference ID and not the raw message (UI-03)', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined)
    renderThrowing(new ApiError(500, 'internal_error', 'secret internal detail', [], 'req-789'))

    expect(await screen.findByText('req-789')).toBeVisible()
    expect(screen.getByRole('heading', { level: 1, name: 'Something went wrong' })).toBeVisible()
    expect(screen.queryByText(/secret internal detail/)).not.toBeInTheDocument()
  })

  it('shows no reference ID for a non-API error', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined)
    renderThrowing(new Error('boom'))

    expect(await screen.findByText('This page could not be shown')).toBeVisible()
    expect(screen.queryByText(/Reference ID/)).not.toBeInTheDocument()
    expect(screen.queryByText(/boom/)).not.toBeInTheDocument()
  })
})
