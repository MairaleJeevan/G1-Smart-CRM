/**
 * A fake production API for session-mode tests (VITE_AUTH_MODE=session): the approved
 * LLD 3.8.1, 3.8.2, 3.8.14 and ORG-API-01 shapes. CRM paths fall through to the fake CRM.
 */
import { screen } from '@testing-library/react'
import type userEvent from '@testing-library/user-event'

import { fakeCrm, type Call } from './fake-crm'
import { jsonResponse } from './render-app'

export const ME = {
  id: 'u-asha',
  full_name: 'Asha Rao',
  email: 'asha@example.com',
  role: 'org_admin',
  team_id: null,
  timezone: 'Asia/Kolkata',
  permissions: ['record.create'],
}
export const ORG = {
  id: 'org-1',
  name: 'Acme Traders',
  currency: 'INR',
  default_country: 'IN',
  default_timezone: 'Asia/Kolkata',
  status: 'active',
  ai_enabled: false,
}
export const TOKEN = 'a'.repeat(43)
export const ok = (data: unknown) => jsonResponse(200, { data, warnings: [] })
export const fail = (status: number, code: string) =>
  jsonResponse(status, { error: { code, message: code, details: [], reference_id: 'ref-1' } })
export const noContent = () => new Response(null, { status: 204 })

/** The production API: auth answers here, CRM paths fall through to the fake CRM. */
export function backend(
  extra?: (call: Call) => Response | undefined,
  account: { readonly user?: unknown; readonly organization?: unknown } = {},
) {
  const { user = ME, organization = ORG } = account
  return fakeCrm((call) => {
    const custom = extra?.(call)
    if (custom) return custom
    switch (`${call.method} ${call.path}`) {
      case 'POST /auth/refresh':
        return fail(401, 'invalid_refresh') // no session at start-up
      case 'POST /auth/login':
        return ok({ access_token: 'access-1', expires_in: 900, user, organization })
      case 'POST /auth/logout':
        return noContent()
      case 'GET /notifications/unread-count':
        return ok({ unread: 0 })
      case 'GET /organization':
        return ok(organization)
      default:
        return undefined
    }
  })
}

export async function signIn(user: ReturnType<typeof userEvent.setup>) {
  await user.type(await screen.findByLabelText(/Email address/), 'asha@example.com')
  await user.type(screen.getByLabelText(/^Password/), 'correct horse 1')
  await user.click(screen.getByRole('button', { name: 'Sign in' }))
}
