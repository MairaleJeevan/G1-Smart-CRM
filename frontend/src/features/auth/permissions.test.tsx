/**
 * Permission-aware rendering in session mode (FRD UI-01: hidden, not disabled; LLD 7.9.2).
 * The API still refuses what the user may not do; these tests check only what is shown.
 */
import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type * as EnvModule from '@/config/env'
import { LEAD } from '@/test/fake-crm'
import { renderApp } from '@/test/render-app'
import { ME, ORG, backend, signIn } from '@/test/session-fixtures'

import { screenAllowed } from './permissions'
import { sessionStore } from './session-store'

vi.mock('@/config/env', async (importOriginal) => {
  const actual = await importOriginal<typeof EnvModule>()
  return { ...actual, env: { ...actual.env, authMode: 'session' } }
})

beforeEach(() => {
  sessionStore.reset()
  vi.spyOn(document, 'cookie', 'get').mockReturnValue('__Host-g1_csrf=csrf-value')
})

const VIEWER = { ...ME, role: 'viewer', permissions: ['ai.assistant'] }
const ADMIN = {
  ...ME,
  permissions: [
    'record.create',
    'record.edit',
    'record.assign',
    'record.archive',
    'lead.convert',
    'report.performance',
    'ai.score',
    'ai.followup',
    'ai.assistant',
    'org.administer',
  ],
}

function nav() {
  return mainNav()
}

describe('navigation', () => {
  it('hides Reports and the AI Copilot from a Viewer of an organization with AI off', async () => {
    const user = userEvent.setup()
    renderApp('/dashboard', backend(undefined, { user: VIEWER }).handler)
    await signIn(user)

    await screen.findByRole('heading', { name: 'Dashboard' })
    expect(within(nav()).getByRole('link', { name: 'Leads' })).toBeVisible()
    expect(within(nav()).queryByRole('link', { name: 'Reports' })).toBeNull()
    expect(within(nav()).queryByRole('link', { name: 'AI Copilot' })).toBeNull()
  })

  it('shows them to an Org Admin when the organization has AI on', async () => {
    const user = userEvent.setup()
    const api = backend(undefined, { user: ADMIN, organization: { ...ORG, ai_enabled: true } })
    renderApp('/dashboard', api.handler)
    await signIn(user)

    await screen.findByRole('heading', { name: 'Dashboard' })
    expect(within(nav()).getByRole('link', { name: 'Reports' })).toBeVisible()
    expect(within(nav()).getByRole('link', { name: 'AI Copilot' })).toBeVisible()
  })

  it('keeps the AI switch rule: no AI entry while ai_enabled is false or unknown', () => {
    const permissions = new Set(['ai.assistant'])
    expect(screenAllowed('copilot', { permissions, aiEnabled: false })).toBe(false)
    expect(screenAllowed('copilot', { permissions, aiEnabled: null })).toBe(false)
    expect(screenAllowed('copilot', { permissions, aiEnabled: true })).toBe(true)
    expect(screenAllowed('copilot', 'all')).toBe(true)
    expect(screenAllowed('leads', { permissions: new Set(), aiEnabled: null })).toBe(true)
  })
})

describe('list actions', () => {
  it('hide "New lead" and the archived filter from a Viewer', async () => {
    const user = userEvent.setup()
    renderApp('/leads', backend(undefined, { user: VIEWER }).handler)
    await signIn(user)

    expect(await screen.findByRole('table', { name: 'Leads' })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'New lead' })).toBeNull()
    expect(screen.queryByLabelText('Records')).toBeNull()
  })

  it('show them to a user with record.create and record.archive', async () => {
    const user = userEvent.setup()
    renderApp('/leads', backend(undefined, { user: ADMIN }).handler)
    await signIn(user)

    expect(await screen.findByRole('button', { name: 'New lead' })).toBeVisible()
    expect(screen.getByLabelText('Records')).toBeVisible()
  })

  it('never sends archived=only from a shared link without record.archive', async () => {
    const user = userEvent.setup()
    const api = backend(undefined, { user: VIEWER })
    renderApp('/leads?archived=only', api.handler)
    await signIn(user)

    await screen.findByRole('table', { name: 'Leads' })
    const leadCalls = api.calls.filter((c) => c.path === '/leads')
    expect(leadCalls.length).toBeGreaterThan(0)
    expect(leadCalls.every((c) => c.query.get('archived') !== 'only')).toBe(true)
  })
})

describe('record panels', () => {
  it('hide "Log activity" and "New task" without record.create', async () => {
    const user = userEvent.setup()
    renderApp(`/leads/${LEAD.id}`, backend(undefined, { user: VIEWER }).handler)
    await signIn(user)

    expect(await screen.findByRole('heading', { level: 1 })).toBeVisible()
    await user.click(await screen.findByRole('tab', { name: 'Activities' }))
    expect(screen.queryByRole('button', { name: 'Log activity' })).toBeNull()
    await user.click(screen.getByRole('tab', { name: 'Tasks' }))
    expect(screen.queryByRole('button', { name: 'New task' })).toBeNull()
  })
})

describe('record paths (LLD 7.4.3)', () => {
  it('shows not-found for an ID that is not a UUID, without calling the API', async () => {
    const user = userEvent.setup()
    const api = backend(undefined, { user: ADMIN })
    renderApp('/leads/not-a-uuid', api.handler)
    await signIn(user)

    expect(await screen.findByText('Lead not found')).toBeVisible()
    expect(api.calls.some((c) => c.path === '/leads/not-a-uuid')).toBe(false)
  })
})

/** The sidebar's navigation (the menu sheet holds a second copy when open). */
function mainNav(): HTMLElement {
  const [nav] = screen.getAllByRole('navigation', { name: 'Main' })
  if (!nav) throw new Error('No main navigation')
  return nav
}
