/**
 * Backend demo endpoints (`/demo/api/v1`, only when the backend runs with
 * `G1CRM_DEMO_MODE=true`). DEMO ONLY: in-memory data, no sign-in, not production.
 *
 * The schemas mirror the backend response models exactly:
 * - `backend/src/g1crm/modules/leads/service/dtos.py`: `UserRef`, `LeadSummary`,
 *   `LeadView`, `LeadStatusCounts`, `LeadStatus`, `LeadSource`;
 * - `backend/src/g1crm/modules/leads/api/router.py`: the lead routes and query parameters;
 * - `backend/src/g1crm/api/demo.py`: `DemoInfo` (`/info`) and `/users`.
 * Unknown fields are ignored (LLD 3.2), so the object schemas are not strict.
 */
import { z } from 'zod'

import { env } from '@/config/env'
import { createApiClient, type ApiClient } from '@/lib/api/client'

export const LEAD_STATUSES = [
  'new',
  'contacted',
  'qualified',
  'unqualified',
  'lost',
  'converted',
] as const
export const leadStatusSchema = z.enum(LEAD_STATUSES)
export type LeadStatus = z.infer<typeof leadStatusSchema>

export const LEAD_SOURCES = [
  'website',
  'referral',
  'event',
  'cold_call',
  'social_media',
  'advertisement',
  'import',
  'other',
] as const
export const leadSourceSchema = z.enum(LEAD_SOURCES)
export type LeadSource = z.infer<typeof leadSourceSchema>

export const userRefSchema = z.object({ id: z.uuid(), full_name: z.string() })
export type UserRef = z.infer<typeof userRefSchema>

export const leadSummarySchema = z.object({
  id: z.uuid(),
  first_name: z.string(),
  last_name: z.string(),
  company_name: z.string().nullable(),
  status: leadStatusSchema,
  owner: userRefSchema.nullable(),
  created_at: z.string(),
})
export type LeadSummary = z.infer<typeof leadSummarySchema>

export const leadViewSchema = z.object({
  id: z.uuid(),
  first_name: z.string(),
  last_name: z.string(),
  email: z.string().nullable(),
  phone: z.string().nullable(),
  company_name: z.string().nullable(),
  source: leadSourceSchema,
  status: leadStatusSchema,
  lost_reason: z.string().nullable(),
  owner: userRefSchema.nullable(),
  created_at: z.string(),
  updated_at: z.string(),
})
export type LeadView = z.infer<typeof leadViewSchema>

const count = z.number().int().min(0)
export const leadStatusCountsSchema = z.object({
  total: count,
  new: count,
  contacted: count,
  qualified: count,
  unqualified: count,
  lost: count,
  converted: count,
})
export type LeadStatusCounts = z.infer<typeof leadStatusCountsSchema>

export const demoInfoSchema = z.object({
  mode: z.string(),
  storage: z.string(),
  authentication: z.string(),
  acting_user: userRefSchema,
})
export type DemoInfo = z.infer<typeof demoInfoSchema>

/** Backend limits: `page` >= 1, `page_size` 1-100 (default 25). */
export const DEFAULT_PAGE_SIZE = 25

export interface LeadListParams {
  readonly statuses: readonly LeadStatus[]
  readonly page: number
}

export function createDemoApi(client: ApiClient) {
  return {
    info: (signal?: AbortSignal) => client.request('/info', demoInfoSchema, signalOption(signal)),
    dashboard: (signal?: AbortSignal) =>
      client.request('/dashboard', leadStatusCountsSchema, signalOption(signal)),
    leads: ({ statuses, page }: LeadListParams, signal?: AbortSignal) =>
      client.request('/leads', z.array(leadSummarySchema), {
        ...signalOption(signal),
        query: { status: statuses, page, page_size: DEFAULT_PAGE_SIZE },
      }),
    lead: (leadId: string, signal?: AbortSignal) =>
      client.request(`/leads/${encodeURIComponent(leadId)}`, leadViewSchema, signalOption(signal)),
  }
}

function signalOption(signal: AbortSignal | undefined): { signal?: AbortSignal } {
  return signal ? { signal } : {}
}

export type DemoApi = ReturnType<typeof createDemoApi>

/** The application's demo API, on the configured same-origin demo base path. */
export const demoApi = createDemoApi(createApiClient(undefined, env.demoApiBasePath))
