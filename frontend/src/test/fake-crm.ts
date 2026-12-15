/**
 * A small fake of the backend demo CRM (`/demo/api/v1`) for page tests. Shapes follow the
 * backend response models; data is fictional. Unknown paths answer 404 like the backend.
 */
import type {
  Activity,
  ContactView,
  CustomerView,
  Dashboard,
  LeadView,
  OpportunityView,
  Stage,
  Task,
} from '@/features/crm/api/schemas'

import { jsonResponse, type FetchHandler } from './render-app'

export const ASHA = { id: 'u-asha', full_name: 'Asha Rao (demo Org Admin)' }
export const PRIYA = { id: 'u-priya', full_name: 'Priya Nair (demo)' }
const T = '2026-12-10T10:00:00Z'

export const STAGES: Stage[] = [
  { id: 's-new', name: 'Qualification', position: 1, type: 'open', updated_at: T },
  { id: 's-prop', name: 'Proposal', position: 2, type: 'open', updated_at: T },
  { id: 's-won', name: 'Closed Won', position: 3, type: 'won', updated_at: T },
  { id: 's-lost', name: 'Closed Lost', position: 4, type: 'lost', updated_at: T },
]
const [QUALIFICATION, PROPOSAL] = STAGES as [Stage, Stage, Stage, Stage]

const link = (
  type: 'lead' | 'contact' | 'customer' | 'opportunity',
  id: string,
  label: string,
) => ({
  type,
  id,
  label,
  visible: true,
  archived: false,
})

export const LEAD: LeadView = {
  id: '0190a6f0-0000-7000-8000-00000000a001',
  first_name: 'Arjun',
  last_name: 'Desai',
  email: 'arjun.desai@example.com',
  phone: '+91 90000 00002',
  phone_e164: '+919000000002',
  customer: null,
  company_name: 'Desai Logistics (demo)',
  job_title: 'Operations Head',
  source: 'referral',
  industry: 'Logistics',
  company_size: '51-200',
  estimated_budget: '450000.00',
  requirements: 'Fleet CRM',
  timeline: '1_3_months',
  decision_maker: 'yes',
  notes: null,
  status: 'qualified',
  lost_reason: null,
  owner: PRIYA,
  ai: { status: 'not_scored' },
  conversion: {
    customer: null,
    contact: null,
    opportunity: null,
    converted_at: null,
    converted_by: null,
  },
  created_by: ASHA,
  allowed_actions: ['edit', 'change_status', 'assign', 'convert', 'archive'],
  archived: false,
  archived_at: null,
  created_at: '2026-12-01T09:00:00Z',
  updated_at: '2026-12-02T09:30:00Z',
}

export const COMPANY: CustomerView = {
  id: '0190a6f0-0000-7000-8000-00000000c001',
  name: 'Acme Traders (demo)',
  industry: 'Retail',
  company_size: '11-50',
  website: 'acme.example.com',
  phone: null,
  owner: PRIYA,
  contact_count: 1,
  created_at: T,
  archived: false,
  website_domain: 'acme.example.com',
  business_email: null,
  phone_e164: null,
  address: null,
  notes: null,
  allowed_actions: ['edit', 'assign', 'archive'],
  archived_at: null,
  updated_at: T,
}

export const CONTACT: ContactView = {
  id: '0190a6f0-0000-7000-8000-00000000d001',
  first_name: 'Meera',
  last_name: 'Kapoor',
  email: 'meera@example.com',
  phone: null,
  designation: 'Buyer',
  customer: link('customer', COMPANY.id, COMPANY.name),
  owner: PRIYA,
  created_at: T,
  archived: false,
  phone_e164: null,
  notes: null,
  allowed_actions: ['edit', 'assign', 'archive'],
  archived_at: null,
  updated_at: T,
}

export const DEAL: OpportunityView = {
  id: '0190a6f0-0000-7000-8000-00000000e001',
  name: 'Acme rollout',
  customer: link('customer', COMPANY.id, COMPANY.name),
  primary_contact: link('contact', CONTACT.id, 'Meera Kapoor'),
  value: '250000.00',
  stage: QUALIFICATION,
  expected_close_date: '2026-12-30',
  is_close_date_overdue: false,
  owner: PRIYA,
  closed_at: null,
  created_at: T,
  updated_at: T,
  archived: false,
  associated_lead: null,
  lost_reason: null,
  owner_at_close: null,
  allowed_actions: ['edit', 'assign', 'archive', 'move_stage'],
  archived_at: null,
}

export const TASK: Task = {
  id: 't-call',
  title: 'Call Meera about pricing',
  description: null,
  due_at: '2026-12-09T10:00:00Z',
  priority: 'high',
  status: 'pending',
  assignee: ASHA,
  related: link('contact', CONTACT.id, 'Meera Kapoor'),
  is_overdue: true,
  completed_at: null,
  created_by: ASHA,
  allowed_actions: ['edit', 'complete', 'archive'],
  archived: false,
  archived_at: null,
  created_at: T,
  updated_at: T,
}

export const ACTIVITY: Activity = {
  id: 'a-1',
  type: 'call',
  subject: 'Discovery call with Arjun',
  body: 'Discussed fleet size.',
  occurred_at: '2026-12-05T11:00:00Z',
  duration_minutes: 30,
  related: link('lead', LEAD.id, 'Arjun Desai'),
  source: 'manual',
  ai_generated: false,
  created_by: ASHA,
  allowed_actions: ['edit', 'archive'],
  archived: false,
  archived_at: null,
  created_at: T,
  updated_at: T,
}

const RANGE = {
  name: 'this_month' as const,
  from: '2026-12-01',
  to: '2026-12-31',
  timezone: 'Asia/Kolkata',
}

export const DASHBOARD: Dashboard = {
  range: RANGE,
  scope: { kind: 'organization', user: null },
  generated_at: T,
  metrics: {
    total_leads: 24,
    qualified_leads: 5,
    lead_conversion_rate: 0.125,
    active_opportunities: { count: 9, value: '3150000.00' },
    pipeline_by_stage: [{ stage: QUALIFICATION, count: 4, value: '1200000.00' }],
    won: { count: 3, value: '980000.00' },
    lost: { count: 2, value: '400000.00' },
    win_rate: 0.6,
    upcoming_closes: { count: 1, value: '250000.00', next: [DEAL] },
    pending_tasks: 7,
    overdue_follow_ups: 4,
    lead_status: {
      total: 24,
      new: 6,
      contacted: 5,
      qualified: 5,
      unqualified: 3,
      lost: 2,
      converted: 3,
    },
    leads_by_source: [{ source: 'website', created: 8, converted: 1, conversion_rate: 0.125 }],
  },
}

const INFO = {
  mode: 'demo',
  storage: 'in-memory (lost on restart); no database',
  authentication: 'none: every request acts as the fixed demo Org Admin',
  data: 'fictional demo data; not real people or companies',
  organization: {
    name: 'G1 Demo Organization (fictional)',
    currency: 'INR',
    country: 'IN',
    timezone: 'Asia/Kolkata',
  },
  acting_user: {
    ...ASHA,
    role: 'org_admin',
    permissions: ['record.archive', 'record.assign', 'lead.convert'],
  },
}

const USERS = [
  {
    ...ASHA,
    role: 'org_admin',
    team_id: null,
    email: 'asha@example.com',
    timezone: 'Asia/Kolkata',
    status: 'active',
    created_at: T,
  },
  {
    ...PRIYA,
    role: 'sales_executive',
    team_id: 'team-n',
    email: 'priya@example.com',
    timezone: 'Asia/Kolkata',
    status: 'active',
    created_at: T,
  },
]

export interface Call {
  readonly method: string
  readonly path: string
  readonly query: URLSearchParams
  readonly body: unknown
}

const ok = (data: unknown) => jsonResponse(200, { data, warnings: [] })
const page = (data: unknown[]) =>
  jsonResponse(200, {
    data,
    meta: { page: 1, page_size: 25, total_items: data.length, total_pages: data.length ? 1 : 0 },
    warnings: [],
  })

export function notFound(): Response {
  return jsonResponse(404, {
    error: { code: 'not_found', message: 'Not found.', details: [], reference_id: 'ref-404' },
  })
}

/**
 * A fake backend. `override` answers a request first (return undefined to fall through).
 * Every request is recorded in `calls`.
 */
export function fakeCrm(override?: (call: Call) => Response | undefined) {
  const calls: Call[] = []
  const handler: FetchHandler = (url, init) => {
    const parsed = new URL(url, 'http://localhost')
    const path = parsed.pathname.replace(/^\/(demo\/)?api\/v1/, '') // demo or session mode
    const method = init?.method ?? 'GET'
    const body: unknown = typeof init?.body === 'string' ? JSON.parse(init.body) : undefined
    const call = { method, path, query: parsed.searchParams, body }
    calls.push(call)
    const custom = override?.(call)
    if (custom) return custom
    if (method === 'GET') {
      switch (path) {
        case '/info':
          return ok(INFO)
        case '/users':
          return ok(USERS)
        case '/users/assignable':
          return ok(
            USERS.map(({ id, full_name, role, team_id }) => ({ id, full_name, role, team_id })),
          )
        case '/teams':
          return ok([
            { id: 'team-n', name: 'North (demo)', manager: ASHA, member_count: 1, created_at: T },
          ])
        case '/organization/pipeline-stages':
          return ok(STAGES)
        case '/dashboard':
          return ok(DASHBOARD)
        case '/leads':
          return page([LEAD])
        case `/leads/${LEAD.id}`:
          return ok(LEAD)
        case '/customers':
          return page([COMPANY])
        case `/customers/${COMPANY.id}`:
          return ok(COMPANY)
        case '/contacts':
          return page([CONTACT])
        case `/contacts/${CONTACT.id}`:
          return ok(CONTACT)
        case '/opportunities':
          return page([DEAL])
        case `/opportunities/${DEAL.id}`:
          return ok(DEAL)
        case '/opportunities/pipeline':
          return ok({
            columns: STAGES.map((stage) => ({
              stage,
              count: stage.id === QUALIFICATION.id ? 1 : 0,
              total_value: stage.id === QUALIFICATION.id ? DEAL.value : '0.00',
            })),
          })
        case '/tasks':
        case '/tasks/my':
          return page([TASK])
        case '/tasks/my/summary':
          return ok({ overdue: 1, today: 0, upcoming: 2, completed: 5 })
        case '/activities':
          return page([ACTIVITY])
        case '/activities/recent':
          return ok([ACTIVITY])
        default:
          if (path.endsWith('/history')) return ok([])
          if (path.startsWith('/reports/')) return ok(reportFor(path))
      }
    }
    if (method === 'POST' && path === '/leads') {
      return jsonResponse(201, {
        data: { ...LEAD, id: 'l-new', ...(body as object) },
        warnings: [],
      })
    }
    if (method === 'POST' && path === `/opportunities/${DEAL.id}/stage`) {
      return ok({ ...DEAL, stage: PROPOSAL })
    }
    if (method === 'PATCH' && path === `/tasks/${TASK.id}`) {
      return ok({ ...TASK, status: 'completed', is_overdue: false })
    }
    return notFound()
  }
  return { handler, calls }
}

function reportFor(path: string): unknown {
  if (path.endsWith('/leads')) {
    return {
      range: RANGE,
      total: 24,
      qualified: 5,
      converted: 3,
      conversion_rate: 0.125,
      status: DASHBOARD.metrics.lead_status,
      sources: DASHBOARD.metrics.leads_by_source,
    }
  }
  if (path.endsWith('/pipeline')) {
    return {
      range: RANGE,
      active: DASHBOARD.metrics.active_opportunities,
      stages: DASHBOARD.metrics.pipeline_by_stage,
      won: DASHBOARD.metrics.won,
      lost: DASHBOARD.metrics.lost,
      win_rate: 0.6,
      average_won_value: '326666.67',
      by_owner: [
        {
          user: PRIYA,
          won_count: 3,
          won_value: '980000.00',
          lost_count: 2,
          lost_value: '400000.00',
          win_rate: 0.6,
        },
      ],
    }
  }
  return {
    range: RANGE,
    rows: [
      {
        user: PRIYA,
        leads_owned: 9,
        leads_converted: 2,
        won_count: 3,
        won_value: '980000.00',
        lost_count: 2,
        win_rate: 0.6,
        tasks_completed: 4,
        tasks_on_time_ratio: 0.75,
      },
    ],
    teams: [
      {
        team_id: 'team-n',
        team_name: 'North (demo)',
        members: 1,
        leads_owned: 9,
        leads_converted: 2,
        won_count: 3,
        won_value: '980000.00',
        lost_count: 2,
        win_rate: 0.6,
        tasks_completed: 4,
      },
    ],
  }
}
