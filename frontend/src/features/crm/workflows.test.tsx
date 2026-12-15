/** Bulk lead changes, the dashboard's filters, task pages and the activities feed. */
import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { ACTIVITY, DEAL, LEAD, PRIYA, TASK, fakeCrm, notFound } from '@/test/fake-crm'
import { jsonResponse, renderApp } from '@/test/render-app'

const SECOND = { ...LEAD, id: 'l-2', first_name: 'Nila', last_name: 'Rao', status: 'new' as const }
const ok = (data: unknown) => jsonResponse(200, { data, warnings: [] })
const paged = (data: unknown[], total = data.length) =>
  jsonResponse(200, {
    data,
    meta: { page: 1, page_size: 25, total_items: total, total_pages: 1 },
    warnings: [],
  })

describe('bulk lead changes', () => {
  function leadsBackend() {
    return fakeCrm((c) => {
      if (c.method === 'GET' && c.path === '/leads') return paged([LEAD, SECOND])
      if (c.method === 'GET' && c.path === '/leads/l-2') return ok(SECOND)
      if (c.method === 'POST' && c.path === `/leads/${LEAD.id}/assign`) return ok(LEAD)
      if (c.method === 'POST' && c.path === '/leads/l-2/assign') return notFound()
      if (c.method === 'POST' && c.path === `/leads/${LEAD.id}/status`) return ok(LEAD)
      return undefined
    })
  }

  it('assigns every selected lead and reports the one that failed', async () => {
    const user = userEvent.setup()
    const backend = leadsBackend()
    renderApp('/leads', backend.handler)

    await user.click(await screen.findByRole('checkbox', { name: 'Select all on this page' }))
    const bar = screen.getByRole('region', { name: 'Bulk actions' })
    expect(bar).toHaveTextContent('2 selected')
    await user.click(within(bar).getByRole('button', { name: 'Assign' }))
    const dialog = await screen.findByRole('dialog', { name: 'Assign 2 leads' })
    await within(dialog).findByRole('option', { name: /Asha Rao/ })
    await user.selectOptions(within(dialog).getByLabelText('New owner'), 'u-asha')
    await user.click(within(dialog).getByRole('button', { name: 'Assign 2 leads' }))

    expect(await within(dialog).findByText('1 done, 1 not changed')).toBeVisible()
    expect(within(dialog).getByRole('list', { name: 'Leads not changed' })).toHaveTextContent(
      'Nila Rao',
    )
    expect(backend.calls.find((c) => c.path === `/leads/${LEAD.id}/assign`)?.body).toEqual({
      owner_id: 'u-asha',
      expected_updated_at: LEAD.updated_at,
    })
  })

  it('does not send a status change the lead cannot make', async () => {
    const user = userEvent.setup()
    const backend = leadsBackend()
    renderApp('/leads', backend.handler)

    await user.click(await screen.findByRole('checkbox', { name: 'Select all on this page' }))
    await user.click(screen.getByRole('button', { name: 'Change status' }))
    const dialog = await screen.findByRole('dialog', { name: 'Change the status of 2 leads' })
    // The qualified lead may go back to contacted; "new" to "qualified" is not allowed.
    await user.selectOptions(within(dialog).getByLabelText(/New status/), 'qualified')
    await user.click(within(dialog).getByRole('button', { name: 'Change 2 leads' }))

    expect(await within(dialog).findByText('It is New and cannot become Qualified.')).toBeVisible()
    expect(backend.calls.some((c) => c.path.endsWith('/status'))).toBe(false)
  })
})

describe('dashboard filters', () => {
  it('sends the chosen salesperson and turns "Today" into a one-day custom range', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm()
    renderApp('/dashboard', backend.handler)

    await screen.findByRole('option', { name: PRIYA.full_name })
    await user.selectOptions(screen.getByLabelText('Salesperson'), PRIYA.id)
    await user.selectOptions(screen.getByLabelText('Period'), 'today')

    await expect
      .poll(() =>
        backend.calls.some(
          (c) =>
            c.path === '/dashboard' &&
            c.query.get('user_id') === PRIYA.id &&
            c.query.get('range') === 'custom' &&
            c.query.get('from') === c.query.get('to'),
        ),
      )
      .toBe(true)
  })

  it('shows the won value of the last six months, as the API computes it', async () => {
    renderApp('/dashboard', fakeCrm().handler)

    const trend = await screen.findByRole('list', { name: 'Won value per month' })
    expect(within(trend).getAllByRole('listitem')).toHaveLength(6)
    expect(trend).toHaveTextContent('3 deals won')
  })
})

describe('tasks', () => {
  const taskBackend = () =>
    fakeCrm((c) => (c.method === 'GET' && c.path === `/tasks/${TASK.id}` ? ok(TASK) : undefined))

  it('opens a task from its list', async () => {
    const user = userEvent.setup()
    const { router } = renderApp('/tasks', taskBackend().handler)

    await user.click(await screen.findByRole('link', { name: TASK.title }))
    expect(await screen.findByRole('heading', { level: 1, name: TASK.title })).toBeVisible()
    expect(router.state.location.pathname).toBe(`/tasks/${TASK.id}`)
    expect(screen.getByRole('button', { name: 'Archive' })).toBeVisible()
  })

  it('says when a task does not exist', async () => {
    renderApp('/tasks/nope', fakeCrm().handler)
    expect(await screen.findByRole('heading', { name: 'Task not found' })).toBeVisible()
  })

  it('shows a month of tasks on their due day, and moves to another month', async () => {
    const user = userEvent.setup()
    const backend = taskBackend()
    renderApp('/tasks?view=calendar&month=2026-12', backend.handler)

    const link = await screen.findByRole('link', { name: /Call Meera about pricing/ })
    expect(link).toHaveAttribute('href', `/tasks/${TASK.id}`)
    const request = backend.calls.findLast((c) => c.path === '/tasks' && c.query.has('due_from'))
    expect(request?.query.get('due_from')).toBe('2026-11-30')
    expect(request?.query.get('due_to')).toBe('2027-01-03')

    await user.click(screen.getByRole('button', { name: 'Next month' }))
    await expect
      .poll(() => backend.calls.some((c) => c.query.get('due_from') === '2026-12-28'))
      .toBe(true)
  })
})

describe('activities', () => {
  it('needs a record before it logs an activity from the feed', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm((c) =>
      c.method === 'POST' && c.path === '/activities'
        ? ok({ activity: ACTIVITY, follow_up_task: null })
        : undefined,
    )
    renderApp('/activities', backend.handler)

    await user.click(await screen.findByRole('button', { name: 'Log activity' }))
    const dialog = await screen.findByRole('dialog', { name: 'Log activity' })
    await user.type(within(dialog).getByLabelText(/Subject/), 'Intro call')
    await user.click(within(dialog).getByRole('button', { name: 'Log activity' }))
    expect(within(dialog).getByText('Choose what the activity is about.')).toBeVisible()

    await user.selectOptions(within(dialog).getByLabelText(/Related to/), 'lead')
    await within(dialog).findByRole('option', { name: /Arjun Desai/ })
    await user.selectOptions(within(dialog).getByLabelText(/^Lead/), LEAD.id)
    await user.click(within(dialog).getByRole('button', { name: 'Log activity' }))

    await expect
      .poll(() => backend.calls.find((c) => c.method === 'POST')?.body)
      .toMatchObject({ subject: 'Intro call', related: { type: 'lead', id: LEAD.id } })
  })

  it('searches the loaded feed and says what it covers', async () => {
    const user = userEvent.setup()
    renderApp('/activities', fakeCrm().handler)

    expect(await screen.findByText(ACTIVITY.subject)).toBeVisible()
    await user.type(screen.getByRole('searchbox', { name: 'Search recent activities' }), 'zebra')
    expect(await screen.findByText('No recent activities match these filters')).toBeVisible()
  })
})

describe('deal board', () => {
  it('says when it does not hold every deal', async () => {
    renderApp(
      '/deals',
      fakeCrm((c) => (c.path === '/opportunities' ? paged([DEAL], 140) : undefined)).handler,
    )
    expect(await screen.findByText(/shows the 1 deals that close first, out of 140/)).toBeVisible()
  })
})
