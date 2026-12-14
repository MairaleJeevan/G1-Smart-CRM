/**
 * Frontend completion tests: write flows not covered by pages.test.tsx (conversion,
 * company and contact forms, task and activity dialogs) and the error states added for
 * the demo (dashboard tasks, pickers, filter options, deal stages, CSV export).
 *
 * Every request goes to the fake demo backend (`fakeCrm`); `override` answers the
 * requests a test needs differently. No real backend or database is involved.
 */
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import {
  ACTIVITY,
  COMPANY,
  CONTACT,
  DEAL,
  LEAD,
  STAGES,
  TASK,
  fakeCrm,
  type Call,
} from '@/test/fake-crm'
import { jsonResponse, renderApp } from '@/test/render-app'

const ok = (data: unknown, status = 200) => jsonResponse(status, { data, warnings: [] })

function serverError(referenceId: string): Response {
  return jsonResponse(500, {
    error: {
      code: 'internal_error',
      message: 'An unexpected error occurred.',
      details: [],
      reference_id: referenceId,
    },
  })
}

const posted = (calls: readonly Call[], method: string, path: string) =>
  calls.find((c) => c.method === method && c.path === path)?.body

// ------------------------------------------------------------------ lead conversion

describe('Lead conversion', () => {
  it('requires a stage for the new deal, then converts the lead in one request', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm((call) =>
      call.method === 'POST' && call.path === `/leads/${LEAD.id}/convert`
        ? ok({
            lead: { ...LEAD, status: 'converted', allowed_actions: [] },
            customer: {
              type: 'customer',
              id: 'c-desai',
              label: 'Desai Logistics (demo)',
              visible: true,
              archived: false,
            },
            contact: {
              type: 'contact',
              id: 'ct-arjun',
              label: 'Arjun Desai',
              visible: true,
              archived: false,
            },
            opportunity: {
              type: 'opportunity',
              id: 'o-desai',
              label: 'Desai rollout',
              visible: true,
              archived: false,
            },
          })
        : undefined,
    )
    renderApp(`/leads/${LEAD.id}`, backend.handler)

    await user.click(await screen.findByRole('button', { name: 'Convert' }))
    const dialog = await screen.findByRole('dialog', { name: 'Convert Arjun Desai' })
    await user.click(within(dialog).getByRole('button', { name: 'Convert lead' }))

    expect(within(dialog).getByText('Choose a stage.')).toBeVisible()
    expect(backend.calls.some((c) => c.path.endsWith('/convert'))).toBe(false)

    const stage = within(dialog).getByLabelText(/^Stage/)
    await waitFor(() => {
      expect(stage).toBeEnabled()
    })
    await user.selectOptions(stage, STAGES[1]?.id ?? '')
    await user.clear(within(dialog).getByLabelText(/Deal name/))
    await user.type(within(dialog).getByLabelText(/Deal name/), 'Desai rollout')
    await user.click(within(dialog).getByRole('button', { name: 'Convert lead' }))

    await expect
      .poll(() => posted(backend.calls, 'POST', `/leads/${LEAD.id}/convert`))
      .toMatchObject({
        customer: { action: 'create', new: { name: 'Desai Logistics (demo)' } },
        contact: { action: 'create', new: { first_name: 'Arjun', last_name: 'Desai' } },
        opportunity: { create: true, name: 'Desai rollout', stage_id: STAGES[1]?.id },
        expected_updated_at: LEAD.updated_at,
      })
    expect(await screen.findByText(/Arjun Desai converted/)).toHaveTextContent('deal Desai rollout')
    await waitFor(() => {
      expect(screen.queryByRole('dialog', { name: 'Convert Arjun Desai' })).toBeNull()
    })
  })

  it('keeps the dialog open and says nothing was saved when the conversion fails', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm((call) =>
      call.method === 'POST' && call.path === `/leads/${LEAD.id}/convert`
        ? jsonResponse(422, {
            error: {
              code: 'validation_error',
              message: 'Some fields are not valid.',
              details: [
                {
                  field: 'body.opportunity.value',
                  code: 'greater_than',
                  message: 'Must be greater than 0.',
                },
              ],
              reference_id: 'ref-convert',
            },
          })
        : undefined,
    )
    renderApp(`/leads/${LEAD.id}`, backend.handler)

    await user.click(await screen.findByRole('button', { name: 'Convert' }))
    const dialog = await screen.findByRole('dialog', { name: 'Convert Arjun Desai' })
    const stage = within(dialog).getByLabelText(/^Stage/)
    await waitFor(() => {
      expect(stage).toBeEnabled()
    })
    await user.selectOptions(stage, STAGES[0]?.id ?? '')
    await user.click(within(dialog).getByRole('button', { name: 'Convert lead' }))

    expect(
      await within(dialog).findByText(
        'Nothing was saved: the lead, company, contact and deal are unchanged.',
      ),
    ).toBeVisible()
    expect(within(dialog).getByText('Must be greater than 0.')).toBeVisible()
    expect(await screen.findByText('The change was not saved')).toBeVisible()
  })
})

// ------------------------------------------------------------------ companies and contacts

describe('Companies', () => {
  it('validates and creates a company', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm((call) =>
      call.method === 'POST' && call.path === '/customers' ? ok(COMPANY, 201) : undefined,
    )
    renderApp('/companies', backend.handler)

    await user.click(await screen.findByRole('button', { name: 'New company' }))
    const dialog = await screen.findByRole('dialog', { name: 'New company' })
    await user.click(within(dialog).getByRole('button', { name: 'Create company' }))
    expect(backend.calls.some((c) => c.method === 'POST')).toBe(false)

    await user.type(within(dialog).getByLabelText(/^Name/), 'Banyan Foods (demo)')
    await user.type(within(dialog).getByLabelText('Industry'), 'Food')
    await user.click(within(dialog).getByRole('button', { name: 'Create company' }))

    await expect
      .poll(() => posted(backend.calls, 'POST', '/customers'))
      .toMatchObject({ name: 'Banyan Foods (demo)', industry: 'Food' })
    expect(await screen.findByText('Company created')).toBeVisible()
  })

  it('edits a company with the version it was loaded at', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm((call) =>
      call.method === 'PATCH' && call.path === `/customers/${COMPANY.id}`
        ? ok({ ...COMPANY, industry: 'Wholesale' })
        : undefined,
    )
    renderApp(`/companies/${COMPANY.id}`, backend.handler)

    await user.click(await screen.findByRole('button', { name: 'Edit' }))
    const dialog = await screen.findByRole('dialog', { name: `Edit ${COMPANY.name}` })
    const industry = within(dialog).getByLabelText('Industry')
    await user.clear(industry)
    await user.type(industry, 'Wholesale')
    await user.click(within(dialog).getByRole('button', { name: 'Save changes' }))

    await expect
      .poll(() => posted(backend.calls, 'PATCH', `/customers/${COMPANY.id}`))
      .toMatchObject({
        name: COMPANY.name,
        industry: 'Wholesale',
        expected_updated_at: COMPANY.updated_at,
      })
    expect(await screen.findByText('Company updated')).toBeVisible()
  })
})

describe('Contacts', () => {
  it('requires a name and an email or phone, then creates the contact', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm((call) =>
      call.method === 'POST' && call.path === '/contacts' ? ok(CONTACT, 201) : undefined,
    )
    renderApp('/contacts', backend.handler)

    await user.click(await screen.findByRole('button', { name: 'New contact' }))
    const dialog = await screen.findByRole('dialog', { name: 'New contact' })
    await user.click(within(dialog).getByRole('button', { name: 'Create contact' }))
    expect(within(dialog).getByText('Enter a first name.')).toBeVisible()
    expect(within(dialog).getByText('Enter a last name.')).toBeVisible()
    expect(backend.calls.some((c) => c.method === 'POST')).toBe(false)

    await user.type(within(dialog).getByLabelText(/First name/), 'Rohan')
    await user.type(within(dialog).getByLabelText(/Last name/), 'Mehta')
    await user.type(within(dialog).getByLabelText('Email'), 'rohan@example.com')
    await user.click(within(dialog).getByRole('button', { name: 'Create contact' }))

    await expect
      .poll(() => posted(backend.calls, 'POST', '/contacts'))
      .toMatchObject({ first_name: 'Rohan', last_name: 'Mehta', email: 'rohan@example.com' })
    expect(await screen.findByText('Contact created')).toBeVisible()
  })

  it('edits a contact', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm((call) =>
      call.method === 'PATCH' && call.path === `/contacts/${CONTACT.id}`
        ? ok({ ...CONTACT, designation: 'Head of Buying' })
        : undefined,
    )
    renderApp(`/contacts/${CONTACT.id}`, backend.handler)

    await user.click(await screen.findByRole('button', { name: 'Edit' }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit Meera Kapoor' })
    const designation = within(dialog).getByLabelText('Designation')
    await user.clear(designation)
    await user.type(designation, 'Head of Buying')
    await user.click(within(dialog).getByRole('button', { name: 'Save changes' }))

    await expect
      .poll(() => posted(backend.calls, 'PATCH', `/contacts/${CONTACT.id}`))
      .toMatchObject({ designation: 'Head of Buying', expected_updated_at: CONTACT.updated_at })
    expect(await screen.findByText('Contact updated')).toBeVisible()
  })
})

// ------------------------------------------------------------------ tasks and activities

describe('Tasks', () => {
  it('validates and creates a task', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm((call) =>
      call.method === 'POST' && call.path === '/tasks'
        ? ok({ ...TASK, id: 't-new', title: 'Send the proposal' }, 201)
        : undefined,
    )
    renderApp('/tasks', backend.handler)

    await user.click(await screen.findByRole('button', { name: 'New task' }))
    const dialog = await screen.findByRole('dialog', { name: 'New task' })
    await user.click(within(dialog).getByRole('button', { name: 'Create task' }))
    expect(within(dialog).getByText('Enter a title.')).toBeVisible()
    expect(backend.calls.some((c) => c.method === 'POST')).toBe(false)

    await user.type(within(dialog).getByLabelText(/Title/), 'Send the proposal')
    await user.click(within(dialog).getByRole('button', { name: 'Create task' }))

    await expect
      .poll(() => posted(backend.calls, 'POST', '/tasks'))
      .toMatchObject({ title: 'Send the proposal', status: 'pending', related: null })
    expect(await screen.findByText('Task created')).toBeVisible()
  })

  it('edits a task and changes its status', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm((call) =>
      call.method === 'PATCH' && call.path === `/tasks/${TASK.id}`
        ? ok({ ...TASK, status: 'in_progress' })
        : undefined,
    )
    renderApp('/tasks', backend.handler)

    await user.click(await screen.findByRole('button', { name: `Edit task: ${TASK.title}` }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit task' })
    await user.selectOptions(within(dialog).getByLabelText(/Status/), 'in_progress')
    await user.click(within(dialog).getByRole('button', { name: 'Save changes' }))

    await expect
      .poll(() => posted(backend.calls, 'PATCH', `/tasks/${TASK.id}`))
      .toMatchObject({
        title: TASK.title,
        status: 'in_progress',
        expected_updated_at: TASK.updated_at,
      })
    expect(await screen.findByText('Task updated')).toBeVisible()
  })

  it('reopens a completed task', async () => {
    const user = userEvent.setup()
    const done = {
      ...TASK,
      status: 'completed' as const,
      is_overdue: false,
      allowed_actions: ['edit', 'reopen', 'archive'],
    }
    const backend = fakeCrm((call) => {
      if (call.method === 'GET' && (call.path === '/tasks' || call.path === '/tasks/my')) {
        return jsonResponse(200, {
          data: [done],
          meta: { page: 1, page_size: 25, total_items: 1, total_pages: 1 },
          warnings: [],
        })
      }
      if (call.method === 'PATCH' && call.path === `/tasks/${TASK.id}`) {
        return ok({ ...done, status: 'pending' })
      }
      return undefined
    })
    renderApp('/tasks', backend.handler)

    await user.click(await screen.findByRole('button', { name: `Reopen task: ${TASK.title}` }))

    await expect
      .poll(() => posted(backend.calls, 'PATCH', `/tasks/${TASK.id}`))
      .toEqual({ status: 'pending', expected_updated_at: TASK.updated_at })
    expect(await screen.findByText('Task reopened')).toBeVisible()
  })
})

describe('Activities', () => {
  it('logs an activity on a lead', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm((call) =>
      call.method === 'POST' && call.path === '/activities'
        ? ok({ activity: { ...ACTIVITY, id: 'a-new' }, follow_up_task: null }, 201)
        : undefined,
    )
    renderApp(`/leads/${LEAD.id}`, backend.handler)

    await user.click(await screen.findByRole('tab', { name: 'Activities' }))
    await user.click(await screen.findByRole('button', { name: 'Log activity' }))
    const dialog = await screen.findByRole('dialog', { name: 'Log activity' })
    await user.click(within(dialog).getByRole('button', { name: 'Log activity' }))
    expect(within(dialog).getByText('Enter a subject.')).toBeVisible()

    await user.selectOptions(within(dialog).getByLabelText(/Type/), 'meeting')
    await user.type(within(dialog).getByLabelText(/Subject/), 'Site visit')
    await user.click(within(dialog).getByRole('button', { name: 'Log activity' }))

    await expect
      .poll(() => posted(backend.calls, 'POST', '/activities'))
      .toMatchObject({
        type: 'meeting',
        subject: 'Site visit',
        related: { type: 'lead', id: LEAD.id },
      })
    expect(await screen.findByText('Activity logged')).toBeVisible()
  })

  it('edits an activity from the timeline', async () => {
    const user = userEvent.setup()
    const backend = fakeCrm((call) =>
      call.method === 'PATCH' && call.path === `/activities/${ACTIVITY.id}`
        ? ok({ ...ACTIVITY, subject: 'Discovery call (rescheduled)' })
        : undefined,
    )
    renderApp(`/leads/${LEAD.id}`, backend.handler)

    await user.click(await screen.findByRole('tab', { name: 'Activities' }))
    const timeline = await screen.findByRole('region', { name: 'Activity timeline' })
    await within(timeline).findByText(ACTIVITY.subject)
    await user.click(within(timeline).getByRole('button', { name: 'Edit' }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit activity' })
    const subject = within(dialog).getByLabelText(/Subject/)
    await user.clear(subject)
    await user.type(subject, 'Discovery call (rescheduled)')
    await user.click(within(dialog).getByRole('button', { name: 'Save changes' }))

    await expect
      .poll(() => posted(backend.calls, 'PATCH', `/activities/${ACTIVITY.id}`))
      .toMatchObject({ subject: 'Discovery call (rescheduled)', type: ACTIVITY.type })
    expect(await screen.findByText('Activity updated')).toBeVisible()
  })
})

// ------------------------------------------------------------------ error states

describe('Error states', () => {
  it('shows a failed dashboard task list as an error with a retry, never as "no tasks"', async () => {
    const user = userEvent.setup()
    let failing = true
    const backend = fakeCrm((call) =>
      failing && call.path === '/tasks/my' && call.query.get('group') === 'today'
        ? serverError('ref-tasks')
        : undefined,
    )
    renderApp('/dashboard', backend.handler)

    expect(await screen.findByText('Reference ID:', { exact: false })).toHaveTextContent(
      'ref-tasks',
    )
    expect(screen.queryByText('No open tasks')).toBeNull()

    failing = false
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText(TASK.title)).toBeVisible()
  })

  it('shows a picker whose options failed, and loads them again on retry', async () => {
    const user = userEvent.setup()
    let failing = true
    const backend = fakeCrm((call) =>
      failing && call.path === '/users/assignable' ? serverError('ref-users') : undefined,
    )
    renderApp('/companies', backend.handler)

    await user.click(await screen.findByRole('button', { name: 'New company' }))
    const dialog = await screen.findByRole('dialog', { name: 'New company' })
    const alert = await within(dialog).findByRole('alert')
    expect(alert).toHaveTextContent('Could not load users.')
    const owner = within(dialog).getByLabelText(/^Owner/)
    expect(owner).toBeEnabled()
    expect(owner.getAttribute('aria-describedby')).toContain(alert.id)

    failing = false
    await user.click(within(alert).getByRole('button', { name: 'Retry' }))
    expect(
      await within(dialog).findByRole('option', { name: /Priya Nair \(demo\)/ }),
    ).toBeInTheDocument()
    expect(within(dialog).queryByRole('alert')).toBeNull()
  })

  it('says when the options of a list filter could not be loaded', async () => {
    const user = userEvent.setup()
    let failing = true
    const backend = fakeCrm((call) =>
      failing && call.path === '/users' ? serverError('ref-owners') : undefined,
    )
    renderApp('/leads', backend.handler)

    await screen.findByRole('table', { name: 'Leads' })
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Could not load owners.')
    expect(screen.getByLabelText('Owner').getAttribute('aria-describedby')).toBe(alert.id)

    failing = false
    await user.click(within(alert).getByRole('button', { name: 'Retry' }))
    expect(
      await within(screen.getByLabelText('Owner')).findByRole('option', {
        name: 'Priya Nair (demo)',
      }),
    ).toBeInTheDocument()
  })

  it('explains on the deal page that stage changes need the stages', async () => {
    const user = userEvent.setup()
    let failing = true
    const backend = fakeCrm((call) =>
      failing && call.path === '/organization/pipeline-stages'
        ? serverError('ref-stages')
        : undefined,
    )
    renderApp(`/deals/${DEAL.id}`, backend.handler)

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('Could not load the pipeline stages.')
    expect(screen.getByText('Stage changes are unavailable until the stages load.')).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Mark won' })).toBeNull()

    failing = false
    await user.click(within(alert).getByRole('button', { name: 'Retry' }))
    expect(await screen.findByRole('button', { name: 'Mark won' })).toBeVisible()
    expect(screen.getByRole('navigation', { name: 'Pipeline stage' })).toBeVisible()
  })
})

// ------------------------------------------------------------------ CSV export

describe('CSV export', () => {
  function stubDownloads() {
    const createObjectURL = vi.fn(() => 'blob:csv')
    const revokeObjectURL = vi.fn()
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL, revokeObjectURL }))
    const saved: string[] = []
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      saved.push(this.download)
    })
    return { createObjectURL, saved }
  }

  it('downloads the CSV through the API and saves it under the server file name', async () => {
    const user = userEvent.setup()
    const { createObjectURL, saved } = stubDownloads()
    const backend = fakeCrm((call) =>
      call.path === '/reports/sales-performance/export'
        ? new Response('user,won_value\nPriya,980000.00\n', {
            status: 200,
            headers: {
              'Content-Type': 'text/csv; charset=utf-8',
              'Content-Disposition': 'attachment; filename="sales-performance.csv"',
            },
          })
        : undefined,
    )
    const { fetchMock } = renderApp('/reports', backend.handler)

    await user.click(await screen.findByRole('link', { name: 'Download CSV' }))

    await waitFor(() => {
      expect(saved).toEqual(['sales-performance.csv'])
    })
    expect(createObjectURL).toHaveBeenCalledOnce()
    const exportCall = fetchMock.mock.calls.find(([url]) =>
      url.includes('/reports/sales-performance/export'),
    )
    expect(exportCall?.[0]).toBe('/demo/api/v1/reports/sales-performance/export?range=this_month')
    expect(new Headers(exportCall?.[1]?.headers).get('Accept')).toBe('text/csv')
    expect(screen.queryByText('The file could not be downloaded')).toBeNull()
  })

  it('shows a failed export with its reference ID and saves nothing', async () => {
    const user = userEvent.setup()
    const { saved } = stubDownloads()
    const backend = fakeCrm((call) =>
      call.path === '/reports/sales-performance/export' ? serverError('ref-csv') : undefined,
    )
    renderApp('/reports', backend.handler)

    await user.click(await screen.findByRole('link', { name: 'Download CSV' }))

    expect(await screen.findByText('The file could not be downloaded')).toBeVisible()
    expect(screen.getByText(/Reference ID: ref-csv/)).toBeVisible()
    expect(saved).toEqual([])
  })

  it('is busy while the file downloads and ignores a second click', async () => {
    const user = userEvent.setup()
    stubDownloads()
    let release: (response: Response) => void = () => undefined
    const pending = new Promise<Response>((resolve) => {
      release = resolve
    })
    const backend = fakeCrm()
    let exports = 0
    renderApp('/reports', (url, init) => {
      if (url.includes('/reports/sales-performance/export')) {
        exports += 1
        return pending
      }
      return backend.handler(url, init)
    })

    const link = await screen.findByRole('link', { name: 'Download CSV' })
    await user.click(link)
    await waitFor(() => {
      expect(link).toHaveAttribute('aria-busy', 'true')
    })
    expect(screen.getByText('Preparing sales-performance.csv…')).toBeInTheDocument()
    await user.click(link)
    expect(exports).toBe(1)

    release(
      new Response('user\n', {
        status: 200,
        headers: { 'Content-Type': 'text/csv; charset=utf-8' },
      }),
    )
    await waitFor(() => {
      expect(link).not.toHaveAttribute('aria-busy')
    })
    expect(exports).toBe(1)
  })
})
