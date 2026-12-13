import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { jsonResponse, renderApp, type FetchHandler } from '@/test/render-app'

import type { LeadStatusCounts, LeadSummary, LeadView } from './api'

// Shapes and IDs as the backend demo returns them (backend/tests/api/test_demo_leads.py).
const PRIYA = { id: 'fba1f5c9-68ef-5a6d-9cbf-533ae0844ce4', full_name: 'Priya Nair' }
const ARJUN_ID = '39d8ea05-2685-5dce-92d4-2023ded55623'
const MEERA_ID = '0a9fd4b3-2a47-5c0e-9f6c-5c7cc0a1b111'

const COUNTS: LeadStatusCounts = {
  total: 9,
  new: 2,
  contacted: 2,
  qualified: 2,
  unqualified: 1,
  lost: 1,
  converted: 1,
}

const SUMMARIES: LeadSummary[] = [
  {
    id: ARJUN_ID,
    first_name: 'Arjun',
    last_name: 'Desai',
    company_name: 'Desai Logistics (demo)',
    status: 'new',
    owner: PRIYA,
    created_at: '2026-12-01T23:00:00Z',
  },
  {
    id: MEERA_ID,
    first_name: 'Meera',
    last_name: 'Kapoor',
    company_name: null,
    status: 'new',
    owner: null,
    created_at: '2026-11-30T10:00:00Z',
  },
]

const ARJUN: LeadView = {
  id: ARJUN_ID,
  first_name: 'Arjun',
  last_name: 'Desai',
  email: 'arjun.desai@example.com',
  phone: '+910000000002',
  company_name: 'Desai Logistics (demo)',
  source: 'referral',
  status: 'new',
  lost_reason: null,
  owner: PRIYA,
  created_at: '2026-12-01T23:00:00Z',
  updated_at: '2026-12-02T09:30:00Z',
}

const INFO = {
  mode: 'demo',
  storage: 'in-memory (lost on restart); no database',
  authentication: 'none: every request acts as the fixed demo Org Admin',
  acting_user: {
    id: '904f0c4c-1dbc-569f-93f3-5223ec5f6540',
    full_name: 'Asha Rao (demo Org Admin)',
  },
}

function page(data: unknown[], meta: { page: number; total_items: number; total_pages: number }) {
  return { data, meta: { page_size: 25, ...meta }, warnings: [] }
}

function notFound(referenceId: string) {
  return jsonResponse(404, {
    error: { code: 'not_found', message: 'Not found.', details: [], reference_id: referenceId },
  })
}

/** A fake demo backend: routes by path; unknown paths answer 404 like the real one. */
function demoBackend(overrides: Record<string, () => Response> = {}): FetchHandler {
  return (url) => {
    const path = url.split('?')[0] ?? url
    const override = overrides[path]
    if (override) return override()
    switch (path) {
      case '/demo/api/v1/dashboard':
        return jsonResponse(200, { data: COUNTS, warnings: [] })
      case '/demo/api/v1/info':
        return jsonResponse(200, { data: INFO, warnings: [] })
      case '/demo/api/v1/leads':
        return jsonResponse(200, page(SUMMARIES, { page: 1, total_items: 2, total_pages: 1 }))
      case `/demo/api/v1/leads/${ARJUN_ID}`:
        return jsonResponse(200, { data: ARJUN, warnings: [] })
      default:
        return notFound('ref-404')
    }
  }
}

describe('DashboardPage', () => {
  it('shows a loading state, then the counts from /demo/api/v1/dashboard', async () => {
    const { fetchMock } = renderApp('/dashboard', demoBackend())

    expect(screen.getByRole('status')).toHaveTextContent('Loading dashboard')

    const tiles = await screen.findByRole('link', { name: /Total leads/ })
    expect(tiles).toHaveTextContent('9')
    expect(tiles).toHaveAttribute('href', '/leads')
    expect(screen.getByRole('link', { name: /^Converted\s*1/ })).toHaveAttribute(
      'href',
      '/leads?status=converted',
    )
    const breakdown = screen.getByRole('region', { name: 'Leads by status' })
    expect(within(breakdown).getAllByRole('listitem')).toHaveLength(6)
    expect(await screen.findByText('Asha Rao (demo Org Admin)')).toBeVisible()
    expect(fetchMock).toHaveBeenCalledWith('/demo/api/v1/dashboard', expect.anything())
  })

  it('explains how to start the backend when it cannot be reached', async () => {
    renderApp('/dashboard')

    expect(
      await screen.findByRole('heading', { name: 'The demo backend could not be reached' }),
    ).toBeVisible()
    expect(screen.getByText(/G1CRM_DEMO_MODE=true/)).toBeVisible()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeVisible()
  })

  it('says demo mode is off when the demo endpoints answer 404, with the reference ID', async () => {
    renderApp('/dashboard', () => notFound('ref-off'))

    expect(
      await screen.findByRole('heading', { name: 'The demo endpoints were not found' }),
    ).toBeVisible()
    expect(screen.getByText('ref-off')).toBeVisible()
  })

  it('shows an empty state when there are no leads', async () => {
    const empty = { ...COUNTS, total: 0, new: 0, contacted: 0, qualified: 0 }
    renderApp(
      '/dashboard',
      demoBackend({
        '/demo/api/v1/dashboard': () =>
          jsonResponse(200, {
            data: { ...empty, unqualified: 0, lost: 0, converted: 0 },
            warnings: [],
          }),
      }),
    )

    expect(await screen.findByRole('heading', { name: 'No leads yet' })).toBeVisible()
  })
})

describe('LeadsPage', () => {
  it('lists the leads with status, owner and a link to each lead', async () => {
    const { fetchMock } = renderApp('/leads', demoBackend())

    const table = await screen.findByRole('table', { name: 'Leads' })
    const rows = within(table).getAllByRole('row')
    expect(rows).toHaveLength(3) // header + 2
    expect(within(table).getByRole('link', { name: 'Arjun Desai' })).toHaveAttribute(
      'href',
      `/leads/${ARJUN_ID}`,
    )
    expect(within(table).getByText('Priya Nair')).toBeVisible()
    expect(within(table).getByText('Unassigned')).toBeVisible()
    expect(screen.getByText('2 leads')).toBeVisible()
    expect(fetchMock).toHaveBeenCalledWith(
      '/demo/api/v1/leads?page=1&page_size=25',
      expect.anything(),
    )
  })

  it('filters by status through repeated status parameters and keeps them in the address', async () => {
    const user = userEvent.setup()
    const { fetchMock, router } = renderApp('/leads', demoBackend())
    await screen.findByRole('table', { name: 'Leads' })

    const filters = screen.getByRole('group', { name: 'Filter by status' })
    await user.click(within(filters).getByRole('button', { name: 'Qualified' }))
    await user.click(within(filters).getByRole('button', { name: 'New' }))

    expect(within(filters).getByRole('button', { name: 'New' })).toHaveAttribute(
      'aria-pressed',
      'true',
    )
    expect(router.state.location.search).toBe('?status=qualified&status=new')
    expect(fetchMock).toHaveBeenLastCalledWith(
      '/demo/api/v1/leads?status=new&status=qualified&page=1&page_size=25',
      expect.anything(),
    )
  })

  it('reads filters and page from the address and ignores unknown statuses', async () => {
    const { fetchMock } = renderApp('/leads?status=lost&status=bogus&page=2', demoBackend())
    await screen.findByRole('table', { name: 'Leads' })

    expect(fetchMock).toHaveBeenCalledWith(
      '/demo/api/v1/leads?status=lost&page=2&page_size=25',
      expect.anything(),
    )
  })

  it('pages through the results', async () => {
    const user = userEvent.setup()
    const { router } = renderApp(
      '/leads',
      demoBackend({
        '/demo/api/v1/leads': () =>
          jsonResponse(200, page(SUMMARIES, { page: 1, total_items: 30, total_pages: 2 })),
      }),
    )

    const pagination = await screen.findByRole('navigation', { name: 'Pagination' })
    expect(within(pagination).getByText('Page 1 of 2')).toBeVisible()
    expect(within(pagination).getByRole('button', { name: 'Previous' })).toBeDisabled()
    await user.click(within(pagination).getByRole('button', { name: 'Next' }))

    expect(router.state.location.search).toBe('?page=2')
  })

  it('shows an empty state with a way to clear the filters', async () => {
    const user = userEvent.setup()
    const { router } = renderApp(
      '/leads?status=converted',
      demoBackend({
        '/demo/api/v1/leads': () =>
          jsonResponse(200, page([], { page: 1, total_items: 0, total_pages: 0 })),
      }),
    )

    expect(
      await screen.findByRole('heading', { name: 'No leads match these filters' }),
    ).toBeVisible()
    // Two buttons: one in the filter row, one in the empty state. Either clears the filters.
    const [clear] = screen.getAllByRole('button', { name: 'Clear filters' })
    if (!clear) throw new Error('no Clear filters button')
    await user.click(clear)
    expect(router.state.location.search).toBe('')
  })

  it('shows the error state and retries on request', async () => {
    const user = userEvent.setup()
    let calls = 0
    renderApp('/leads', (url) => {
      calls += 1
      return calls === 1
        ? jsonResponse(500, {
            error: {
              code: 'internal_error',
              message: 'Unexpected error.',
              details: [],
              reference_id: 'ref-500',
            },
          })
        : demoBackend()(url)
    })

    expect(await screen.findByRole('heading', { name: 'Something went wrong' })).toBeVisible()
    expect(screen.getByText('ref-500')).toBeVisible()
    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await screen.findByRole('table', { name: 'Leads' })).toBeVisible()
  })
})

describe('LeadDetailPage', () => {
  it('shows the lead details', async () => {
    const { fetchMock } = renderApp(`/leads/${ARJUN_ID}`, demoBackend())

    expect(await screen.findByRole('heading', { level: 1, name: 'Arjun Desai' })).toBeVisible()
    expect(screen.getByRole('link', { name: 'arjun.desai@example.com' })).toHaveAttribute(
      'href',
      'mailto:arjun.desai@example.com',
    )
    expect(screen.getByText('+910000000002')).toBeVisible()
    expect(screen.getByText('Referral')).toBeVisible()
    expect(screen.getByText('Priya Nair')).toBeVisible()
    expect(screen.queryByText('Lost reason')).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back to leads' })).toHaveAttribute('href', '/leads')
    expect(fetchMock).toHaveBeenCalledWith(`/demo/api/v1/leads/${ARJUN_ID}`, expect.anything())
  })

  it('shows the lost reason of a lost lead', async () => {
    renderApp(
      `/leads/${ARJUN_ID}`,
      demoBackend({
        [`/demo/api/v1/leads/${ARJUN_ID}`]: () =>
          jsonResponse(200, {
            data: { ...ARJUN, status: 'lost', lost_reason: 'Chose a competitor' },
            warnings: [],
          }),
      }),
    )

    expect(await screen.findByText('Chose a competitor')).toBeVisible()
  })

  it('shows "Lead not found" for an unknown lead', async () => {
    renderApp('/leads/not-a-lead', demoBackend())

    expect(await screen.findByRole('heading', { level: 1, name: 'Lead not found' })).toBeVisible()
    expect(screen.getByRole('heading', { name: 'There is no lead at this address' })).toBeVisible()
    expect(screen.getByText('ref-404')).toBeVisible()
  })
})
