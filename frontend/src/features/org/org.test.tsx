/**
 * Organization administration and the notification centre in session mode, against a fake
 * of the approved LLD 3.8.3 to 3.8.6, 3.8.14 and 3.8.16. The backend does not serve these
 * endpoints yet, so this checks the contract, not a running server.
 */
import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type * as EnvModule from '@/config/env'
import { sessionStore } from '@/features/auth/session-store'
import type { Call } from '@/test/fake-crm'
import { jsonResponse, renderApp } from '@/test/render-app'
import { ME, backend, signIn } from '@/test/session-fixtures'

vi.mock('@/config/env', async (importOriginal) => {
  const actual = await importOriginal<typeof EnvModule>()
  return { ...actual, env: { ...actual.env, authMode: 'session' } }
})

const T = '2026-12-10T10:00:00Z'
const ADMIN_PERMISSIONS = ['record.create', 'org.administer', 'audit.view']
const NEW_HIRE = {
  id: '0190a6f0-0000-7000-8000-00000000f001',
  full_name: 'Ravi Menon',
  email: 'ravi@example.com',
  role: 'sales_executive',
  team_id: null,
  timezone: 'Asia/Kolkata',
  status: 'invited',
  invited_by: null,
  activated_at: null,
  created_at: T,
  updated_at: T,
}
const ACTIVE = { ...NEW_HIRE, status: 'active', activated_at: T }
const SETTINGS = {
  id: 'org-1',
  name: 'Acme Traders',
  business_email: 'hello@example.com',
  contact_number: '+91 90000 00000',
  default_country: 'IN',
  default_timezone: 'Asia/Kolkata',
  currency: 'INR',
  viewer_scope: 'organization',
  status: 'active',
  ai_enabled: false,
  updated_at: T,
}

beforeEach(() => {
  sessionStore.reset()
})

/** Opens `path`, which asks for a sign-in first, and signs in with these permissions. */
async function open(
  path: string,
  extra: (call: Call) => Response | undefined,
  permissions: readonly string[] = ADMIN_PERMISSIONS,
) {
  const user = userEvent.setup()
  const fake = backend(extra, { user: { ...ME, permissions } })
  renderApp(path, fake.handler)
  await signIn(user)
  return { user, calls: fake.calls }
}

const ok = (data: unknown) => jsonResponse(200, { data, warnings: [] })
const refuse = (status: number, code: string, message: string) =>
  jsonResponse(status, { error: { code, message, details: [], reference_id: 'ref-x' } })

describe('members', () => {
  it('invites a member, and shows the neutral refusal', async () => {
    let refused = true
    const { user, calls } = await open('/team', (c) => {
      if (c.method !== 'POST' || c.path !== '/users/invite') return undefined
      if (!refused) return jsonResponse(201, { data: NEW_HIRE, warnings: [] })
      refused = false
      return refuse(409, 'cannot_invite', 'This email address cannot be invited.')
    })
    await user.click(await screen.findByRole('button', { name: 'Invite member' }))
    const dialog = await screen.findByRole('dialog', { name: 'Invite member' })
    await user.type(within(dialog).getByLabelText(/Email/), 'ravi@example.com')
    await user.type(within(dialog).getByLabelText(/Full name/), 'Ravi Menon')
    await user.click(within(dialog).getByRole('button', { name: 'Send invitation' }))
    expect(await within(dialog).findByRole('alert')).toHaveTextContent('cannot be invited')

    await user.click(within(dialog).getByRole('button', { name: 'Send invitation' }))
    expect(await screen.findByText('Invitation sent to ravi@example.com')).toBeVisible()
    expect(calls.find((c) => c.path === '/users/invite')?.body).toEqual({
      email: 'ravi@example.com',
      full_name: 'Ravi Menon',
      role: 'sales_executive',
    })
  })

  it('cancels a pending invitation only after confirmation', async () => {
    const { user, calls } = await open('/team', (c) => {
      if (c.method === 'GET' && c.path === '/users') return ok([NEW_HIRE])
      if (c.method === 'DELETE') return new Response(null, { status: 204 })
      return undefined
    })
    await user.click(
      await screen.findByRole('button', { name: 'Cancel the invitation of Ravi Menon' }),
    )
    const confirm = await screen.findByRole('alertdialog', { name: 'Cancel this invitation?' })
    expect(calls.some((c) => c.method === 'DELETE')).toBe(false)
    await user.click(within(confirm).getByRole('button', { name: 'Cancel invitation' }))
    expect(await screen.findByText('Invitation cancelled')).toBeVisible()
    expect(calls.find((c) => c.method === 'DELETE')?.path).toBe(`/users/${NEW_HIRE.id}/invitation`)
  })

  it('changes a role with the version it was loaded with, and shows why it was refused', async () => {
    const { user, calls } = await open(`/team/${ACTIVE.id}`, (c) => {
      if (c.method === 'GET' && c.path === `/users/${ACTIVE.id}`) return ok(ACTIVE)
      if (c.path.endsWith('/ownership'))
        return ok({ leads: 2, customers: 0, contacts: 0, open_opportunities: 1, open_tasks: 0 })
      if (c.method === 'PATCH')
        return refuse(409, 'last_org_admin', 'An organization needs at least one Org Admin.')
      return undefined
    })
    await user.click(await screen.findByRole('button', { name: 'Edit' }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit Ravi Menon' })
    await user.selectOptions(within(dialog).getByLabelText(/Role/), 'viewer')
    await user.click(within(dialog).getByRole('button', { name: 'Save changes' }))

    expect(await screen.findByText(/needs at least one Org Admin/)).toBeVisible()
    expect(calls.find((c) => c.method === 'PATCH')?.body).toEqual({
      role: 'viewer',
      expected_updated_at: T,
    })
  })

  it('offers no administration without org.administer', async () => {
    const { calls } = await open('/team', () => undefined, ['record.create'])
    expect(await screen.findByRole('table', { name: 'Members' })).toBeVisible()
    expect(screen.queryByRole('button', { name: 'Invite member' })).toBeNull()
    expect(screen.queryByRole('tab', { name: 'Organization' })).toBeNull()
    expect(screen.queryByRole('tab', { name: 'Audit log' })).toBeNull()
    // `q` and `status` would be refused with 403 (USR-API-01).
    expect(screen.queryByRole('searchbox', { name: 'Search members' })).toBeNull()
    expect(calls.some((c) => c.path === '/audit-log')).toBe(false)
  })
})

describe('settings and stages', () => {
  it('sends only the settings that changed', async () => {
    const { user, calls } = await open('/team?section=organization', (c) => {
      if (c.path !== '/organization') return undefined
      return ok(c.method === 'PATCH' ? { ...SETTINGS, name: 'Acme Group' } : SETTINGS)
    })
    const name = await screen.findByLabelText(/Organization name/)
    await user.clear(name)
    await user.type(name, 'Acme Group')
    await user.click(screen.getByRole('button', { name: 'Save settings' }))
    expect(await screen.findByText('Organization settings saved')).toBeVisible()
    expect(calls.find((c) => c.method === 'PATCH')?.body).toEqual({
      name: 'Acme Group',
      expected_updated_at: T,
    })
  })

  it('reorders open stages with the full list and keeps Won and Lost last', async () => {
    const { user, calls } = await open('/team?section=stages', (c) =>
      c.method === 'PUT' ? ok([]) : undefined,
    )
    expect(await screen.findByRole('button', { name: 'Move Proposal later' })).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Remove Closed Won' })).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Move Proposal earlier' }))
    await expect
      .poll(() => calls.find((c) => c.method === 'PUT')?.body)
      .toEqual({ stage_ids: ['s-prop', 's-new', 's-won', 's-lost'] })
  })
})

describe('audit log', () => {
  it('lists entries and filters by record type', async () => {
    const { user, calls } = await open('/team?section=audit', (c) =>
      c.path === '/audit-log'
        ? ok([
            {
              id: 'e-1',
              occurred_at: T,
              actor: { kind: 'system', user: null },
              action: 'settings_change',
              record: { type: 'organization', id: 'org-1' },
              changes: [{ field: 'name', old: 'Acme', new: 'Acme Traders' }],
            },
          ])
        : undefined,
    )
    const table = await screen.findByRole('table', { name: 'Audit log' })
    expect(table).toHaveTextContent('Settings change')
    expect(table).toHaveTextContent('Acme → Acme Traders')
    await user.selectOptions(screen.getByLabelText('Record type'), 'team')
    await expect
      .poll(() =>
        calls.some((c) => c.path === '/audit-log' && c.query.get('record_type') === 'team'),
      )
      .toBe(true)
  })
})

describe('notification centre', () => {
  it('filters unread notifications and marks one as read', async () => {
    const { user, calls } = await open('/notifications', (c) => {
      if (c.path === '/notifications')
        return jsonResponse(200, {
          data: [
            {
              id: 'n-1',
              type: 'task_overdue',
              actor: null,
              target: { type: 'task', id: 't-1', label: 'Call Meera', visible: true },
              created_at: T,
              read_at: null,
            },
          ],
          meta: { page: 1, page_size: 20, total_items: 1, total_pages: 1 },
          warnings: [],
        })
      if (c.path === '/notifications/n-1/read') return new Response(null, { status: 204 })
      return undefined
    })
    const list = await screen.findByRole('list', { name: 'Notifications' })
    expect(within(list).getByRole('link', { name: /Call Meera/ })).toHaveAttribute(
      'href',
      '/tasks/t-1',
    )
    await user.click(within(list).getByRole('button', { name: 'Mark as read' }))
    await expect.poll(() => calls.some((c) => c.path === '/notifications/n-1/read')).toBe(true)
    await user.selectOptions(screen.getByLabelText('Show'), 'unread')
    await expect.poll(() => calls.some((c) => c.query.get('unread_only') === 'true')).toBe(true)
  })
})
