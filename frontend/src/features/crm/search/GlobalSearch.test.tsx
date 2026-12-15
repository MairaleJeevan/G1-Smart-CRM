/** Global search (FRD UI-04; LLD 7.9.3) against the fake demo API. */
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { COMPANY, LEAD, fakeCrm } from '@/test/fake-crm'
import { jsonResponse, renderApp } from '@/test/render-app'

const SEARCH = 'Search leads, companies, contacts and deals'
const LIST_PATHS = ['/leads', '/customers', '/contacts', '/opportunities']

describe('global search', () => {
  it('waits for 2 characters, then asks the four lists for 5 matches each', async () => {
    const user = userEvent.setup()
    const api = fakeCrm()
    const { router } = renderApp('/dashboard', api.handler)
    const box = await screen.findByRole('searchbox', { name: SEARCH })

    await user.type(box, 'a')
    await new Promise((resolve) => setTimeout(resolve, 400))
    expect(api.calls.some((c) => c.query.get('q') === 'a')).toBe(false)

    await user.type(box, 'r')
    const results = await screen.findByRole('dialog', { name: 'Search results' })
    expect(await within(results).findByRole('link', { name: /Arjun Desai/ })).toHaveAttribute(
      'href',
      `/leads/${LEAD.id}`,
    )
    expect(within(results).getByRole('link', { name: COMPANY.name })).toBeVisible()
    for (const path of LIST_PATHS) {
      const call = api.calls.find((c) => c.path === path && c.query.get('q') === 'ar')
      expect(call?.query.get('page_size')).toBe('5')
    }
    // The text never reaches the address bar (it may be an email address or phone number).
    expect(router.state.location.search).toBe('')
  })

  it('shows a failed group on its own and keeps the others', async () => {
    const user = userEvent.setup()
    const api = fakeCrm((call) =>
      call.path === '/contacts' && call.query.get('q')
        ? jsonResponse(500, {
            error: { code: 'internal_error', message: 'x', details: [], reference_id: 'r' },
          })
        : undefined,
    )
    renderApp('/dashboard', api.handler)

    await user.type(await screen.findByRole('searchbox', { name: SEARCH }), 'arj')
    const results = await screen.findByRole('dialog', { name: 'Search results' })

    expect(await within(results).findByRole('alert')).toHaveTextContent(
      'Contacts could not be searched',
    )
    expect(within(results).getByRole('link', { name: /Arjun Desai/ })).toBeVisible()
  })

  it('opens a result and closes the panel', async () => {
    const user = userEvent.setup()
    const { router } = renderApp('/dashboard', fakeCrm().handler)

    await user.type(await screen.findByRole('searchbox', { name: SEARCH }), 'arjun')
    const results = await screen.findByRole('dialog', { name: 'Search results' })
    await user.click(await within(results).findByRole('link', { name: /Arjun Desai/ }))

    await waitFor(() => {
      expect(router.state.location.pathname).toBe(`/leads/${LEAD.id}`)
    })
    expect(screen.queryByRole('dialog', { name: 'Search results' })).toBeNull()
  })
})
