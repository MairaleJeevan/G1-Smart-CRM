import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import {
  ACTIVITY,
  COMPANY,
  CONTACT,
  DEAL,
  LEAD,
  PRIYA,
  TASK,
  fakeCrm,
  notFound,
} from '@/test/fake-crm'
import { jsonResponse, renderApp } from '@/test/render-app'

describe('Dashboard', () => {
  it('shows the computed metrics, charts, tasks and recent activity', async () => {
    const backend = fakeCrm()
    renderApp('/dashboard', backend.handler)

    const figures = await screen.findByRole('region', { name: 'Key figures' })
    expect(within(figures).getByText('24')).toBeVisible()
    expect(within(figures).getByText('12.5%')).toBeVisible()
    expect(within(figures).getByText('60%')).toBeVisible()
    expect(screen.getByRole('list', { name: 'Open pipeline value by stage' })).toHaveTextContent(
      'Qualification',
    )
    expect(screen.getByRole('figure', { name: 'Leads by status' })).toHaveTextContent('Converted')
    expect(await screen.findByText(TASK.title)).toBeVisible()
    expect((await screen.findAllByText(ACTIVITY.subject)).length).toBeGreaterThan(0)
  })

  it('asks the API for the chosen period', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm()
    renderApp('/dashboard', backend.handler)

    await user.selectOptions(await screen.findByLabelText('Period'), 'last_month')

    await screen.findByRole('region', { name: 'Key figures' })
    expect(
      backend.calls.some((c) => c.path === '/dashboard' && c.query.get('range') === 'last_month'),
    ).toBe(true)
  })
})

describe('Leads', () => {
  it('lists leads and sends status filters, search and sort to the API', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm()
    renderApp('/leads', backend.handler)

    const table = await screen.findByRole('table', { name: 'Leads' })
    expect(within(table).getByRole('link', { name: 'Arjun Desai' })).toHaveAttribute(
      'href',
      `/leads/${LEAD.id}`,
    )

    await user.selectOptions(screen.getByLabelText('Status'), 'qualified')
    await user.type(screen.getByRole('searchbox', { name: 'Search leads' }), 'arj')
    await user.click(within(table).getByRole('button', { name: /^Name/ }))

    await expect
      .poll(() =>
        backend.calls.some(
          (c) =>
            c.path === '/leads' &&
            c.query.get('status') === 'qualified' &&
            c.query.get('q') === 'arj' &&
            c.query.get('sort') === 'name',
        ),
      )
      .toBe(true)
  })

  it('validates the new lead form before sending it, then creates the lead', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm()
    renderApp('/leads', backend.handler)

    await user.click(await screen.findByRole('button', { name: 'New lead' }))
    const dialog = await screen.findByRole('dialog', { name: 'New lead' })
    await user.click(within(dialog).getByRole('button', { name: 'Create lead' }))

    expect(within(dialog).getByText('Enter a first name.')).toBeVisible()
    expect(within(dialog).getByText('Choose a source.')).toBeVisible()
    expect(backend.calls.some((c) => c.method === 'POST')).toBe(false)

    await user.type(within(dialog).getByLabelText(/First name/), 'Kavya')
    await user.type(within(dialog).getByLabelText(/Last name/), 'Iyer')
    await user.type(within(dialog).getByLabelText('Email'), 'kavya@example.com')
    await user.selectOptions(within(dialog).getByLabelText(/Source/), 'website')
    await user.click(within(dialog).getByRole('button', { name: 'Create lead' }))

    await expect
      .poll(() => backend.calls.find((c) => c.method === 'POST' && c.path === '/leads')?.body)
      .toMatchObject({
        first_name: 'Kavya',
        last_name: 'Iyer',
        email: 'kavya@example.com',
        source: 'website',
      })
    expect(await screen.findByText('Lead created')).toBeVisible()
  })

  it('shows the lead detail with its allowed actions, timeline and AI Copilot link', async () => {
    const user = userEvent.setup()
    renderApp(`/leads/${LEAD.id}`, fakeCrm().handler)

    expect(await screen.findByRole('heading', { level: 1, name: 'Arjun Desai' })).toBeVisible()
    for (const name of ['Convert', 'Change status', 'Edit', 'Assign', 'Archive']) {
      expect(screen.getByRole('button', { name })).toBeVisible()
    }
    // The navigation has an "AI Copilot" link too; the card's link preselects the lead.
    expect(
      screen.getAllByRole('link', { name: 'AI Copilot' }).map((a) => a.getAttribute('href')),
    ).toContain(`/copilot?lead=${LEAD.id}`)

    await user.click(screen.getByRole('tab', { name: 'Activities' }))
    expect(await screen.findByText(ACTIVITY.subject)).toBeVisible()
  })

  it('asks for a lost reason before marking a lead as lost', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm()
    renderApp(`/leads/${LEAD.id}`, backend.handler)

    await user.click(await screen.findByRole('button', { name: 'Change status' }))
    const dialog = await screen.findByRole('dialog', { name: 'Change status' })
    await user.selectOptions(within(dialog).getByLabelText(/New status/), 'lost')
    await user.click(within(dialog).getByRole('button', { name: 'Mark as lost' }))

    expect(within(dialog).getByText('Enter why the lead was lost.')).toBeVisible()
    expect(backend.calls.some((c) => c.path.endsWith('/status'))).toBe(false)
  })

  it('confirms before archiving', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm()
    renderApp(`/leads/${LEAD.id}`, backend.handler)

    await user.click(await screen.findByRole('button', { name: 'Archive' }))
    const confirm = await screen.findByRole('alertdialog', { name: 'Archive this lead?' })
    await user.click(within(confirm).getByRole('button', { name: 'Cancel' }))

    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument()
    expect(backend.calls.some((c) => c.path.endsWith('/archive'))).toBe(false)
  })

  it('says when a lead does not exist', async () => {
    renderApp(
      '/leads/missing',
      fakeCrm((c) => (c.path === '/leads/missing' ? notFound() : undefined)).handler,
    )

    expect(await screen.findByRole('heading', { name: 'Lead not found' })).toBeVisible()
    expect(screen.getByText('ref-404')).toBeVisible()
  })

  it('shows a stale-record conflict in plain language', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm((c) =>
      c.method === 'POST' && c.path.endsWith('/status')
        ? jsonResponse(409, {
            error: {
              code: 'stale_record',
              message: 'Changed.',
              details: [],
              reference_id: 'ref-409',
            },
          })
        : undefined,
    )
    renderApp(`/leads/${LEAD.id}`, backend.handler)

    await user.click(await screen.findByRole('button', { name: 'Change status' }))
    const dialog = await screen.findByRole('dialog', { name: 'Change status' })
    await user.click(within(dialog).getByRole('button', { name: 'Change status' }))

    expect(await screen.findByText(/This record changed since it was loaded/)).toBeVisible()
  })
})

describe('Companies and contacts', () => {
  it('lists companies and opens a company with its contacts and deals', async () => {
    const user = userEvent.setup()
    renderApp('/companies', fakeCrm().handler)

    const table = await screen.findByRole('table', { name: 'Companies' })
    await user.click(within(table).getByRole('link', { name: COMPANY.name }))

    expect(await screen.findByRole('heading', { level: 1, name: COMPANY.name })).toBeVisible()
    await user.click(screen.getByRole('tab', { name: /Contacts/ }))
    expect(
      await screen.findByRole('table', { name: `Contacts of ${COMPANY.name}` }),
    ).toHaveTextContent('Meera Kapoor')
    await user.click(screen.getByRole('tab', { name: /Deals/ }))
    expect(
      await screen.findByRole('table', { name: `Deals of ${COMPANY.name}` }),
    ).toHaveTextContent(DEAL.name)
  })

  it('shows a contact with its company link and communication tab', async () => {
    renderApp(`/contacts/${CONTACT.id}`, fakeCrm().handler)

    expect(await screen.findByRole('heading', { level: 1, name: 'Meera Kapoor' })).toBeVisible()
    expect(screen.getAllByRole('link', { name: COMPANY.name })[0]).toHaveAttribute(
      'href',
      `/companies/${COMPANY.id}`,
    )
    expect(screen.getByRole('tab', { name: 'Communication' })).toBeVisible()
  })
})

describe('Deals', () => {
  it('shows the pipeline board and moves a deal with the keyboard-accessible menu', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm()
    renderApp('/deals', backend.handler)

    expect(await screen.findByRole('heading', { name: 'Qualification' })).toBeVisible()
    await user.selectOptions(
      screen.getByRole('combobox', { name: `Move ${DEAL.name} to stage` }),
      's-prop',
    )

    await expect
      .poll(() => backend.calls.find((c) => c.path === `/opportunities/${DEAL.id}/stage`)?.body)
      .toMatchObject({ stage_id: 's-prop', expected_updated_at: DEAL.updated_at })
    expect(await screen.findByText(`${DEAL.name} moved to Proposal`)).toBeVisible()
  })

  it('requires a lost reason before moving a deal to a lost stage', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm()
    renderApp('/deals', backend.handler)

    await user.selectOptions(
      await screen.findByRole('combobox', { name: `Move ${DEAL.name} to stage` }),
      's-lost',
    )
    const dialog = await screen.findByRole('dialog', { name: `Mark ${DEAL.name} as lost` })
    await user.click(within(dialog).getByRole('button', { name: 'Mark as lost' }))

    expect(within(dialog).getByText('Enter why the deal was lost.')).toBeVisible()
    expect(backend.calls.some((c) => c.path.endsWith('/stage'))).toBe(false)
  })

  it('switches to the list view', async () => {
    const user = userEvent.setup()
    renderApp('/deals', fakeCrm().handler)

    await user.click(await screen.findByRole('button', { name: 'List' }))
    expect(await screen.findByRole('table', { name: 'Deals' })).toHaveTextContent(DEAL.name)
  })
})

describe('Tasks', () => {
  it('shows my overdue tasks and completes one', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm()
    renderApp('/tasks', backend.handler)

    expect(await screen.findByText(TASK.title)).toBeVisible()
    await user.click(screen.getByRole('button', { name: `Complete task: ${TASK.title}` }))

    await expect
      .poll(() => backend.calls.find((c) => c.method === 'PATCH')?.body)
      .toMatchObject({ status: 'completed', expected_updated_at: TASK.updated_at })
    expect(await screen.findByText('Task completed')).toBeVisible()
  })
})

describe('Reports and team', () => {
  it('shows the performance and team tables with a CSV download', async () => {
    const user = userEvent.setup()
    const createObjectURL = vi.fn<(file: Blob) => string>(() => 'blob:report')
    vi.stubGlobal(
      'URL',
      Object.assign(URL, { createObjectURL, revokeObjectURL: vi.fn<(url: string) => void>() }),
    )
    const backend = fakeCrm((c) =>
      c.path.endsWith('/export')
        ? new Response('User,Won\n', { status: 200, headers: { 'Content-Type': 'text/csv' } })
        : undefined,
    )
    renderApp('/reports', backend.handler)

    expect(
      await screen.findByRole('table', { name: 'Sales performance by salesperson' }),
    ).toHaveTextContent('Priya Nair')
    expect(await screen.findByRole('table', { name: 'Team performance' })).toHaveTextContent(
      'North (demo)',
    )
    await user.click(screen.getByRole('button', { name: 'Download CSV' }))
    await expect.poll(() => createObjectURL.mock.calls.length).toBe(1)
    const call = backend.calls.find((c) => c.path === '/reports/sales-performance/export')
    expect(call?.query.get('range')).toBe('this_month')
  })

  it('says when the CSV could not be downloaded', async () => {
    const user = userEvent.setup()
    renderApp(
      '/reports',
      fakeCrm((c) => (c.path.endsWith('/export') ? notFound() : undefined)).handler,
    )

    await user.click(await screen.findByRole('button', { name: 'Download CSV' }))
    expect(await screen.findByText('The report was not downloaded')).toBeVisible()
  })

  it('filters a report by salesperson, where the API supports it', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm()
    renderApp('/reports?tab=pipeline', backend.handler)

    await screen.findByRole('option', { name: PRIYA.full_name })
    await user.selectOptions(screen.getByLabelText('Salesperson'), PRIYA.id)
    await expect
      .poll(() =>
        backend.calls.some(
          (c) => c.path === '/reports/pipeline' && c.query.get('user_id') === PRIYA.id,
        ),
      )
      .toBe(true)

    await user.click(screen.getByRole('tab', { name: /team performance/ }))
    expect(screen.queryByLabelText('Salesperson')).toBeNull()
  })

  it('lists the demo users read-only', async () => {
    renderApp('/team', fakeCrm().handler)

    expect(await screen.findByRole('table', { name: 'Members' })).toHaveTextContent('Priya Nair')
    expect(screen.getByText(/Read-only in the demo/)).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Invite member' })).toBeNull()
    expect(screen.queryByRole('tab', { name: 'Audit log' })).toBeNull()
  })
})
