import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { createMemoryRouter } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { vi } from 'vitest'

import { routes } from '@/app/routes'

/** Answers a request (URL with path and query, as the client sends it) with a response. */
export type FetchHandler = (url: string, init?: RequestInit) => Response | Promise<Response>

export function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

/** By default every request fails as if the backend were not running. */
const unreachable: FetchHandler = () => Promise.reject(new TypeError('Failed to fetch'))

/**
 * Renders the real route table at `path` with a fresh query client (no retries, so error
 * states appear at once) and a fake global `fetch`. Returns the router, the fetch mock and the query client.
 */
export function renderApp(path: string, handler: FetchHandler = unreachable) {
  const fetchMock = vi.fn((input: string, init?: RequestInit) =>
    Promise.resolve(handler(input, init)),
  )
  vi.stubGlobal('fetch', fetchMock)
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
  })
  const router = createMemoryRouter(routes, { initialEntries: [path] })
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  return { router, fetchMock, queryClient }
}
