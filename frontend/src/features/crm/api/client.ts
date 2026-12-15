/**
 * The backend demo CRM endpoints (`/demo/api/v1`). DEMO ONLY: every request acts as the
 * fixed demo Org Admin; there is no sign-in and the data is fictional and in memory.
 *
 * Writes send `expected_updated_at` (optimistic concurrency, LLD 3.7): a stale record
 * answers 409 `stale_record`, which the UI shows as "changed by someone else".
 */
import { z } from 'zod'

import { env } from '@/config/env'
import type { ApiClient, Query } from '@/lib/api/client'

import { appApiClient } from '@/features/auth/app-client'

import {
  activityLoggedSchema,
  activitySchema,
  auditEntrySchema,
  contactSummarySchema,
  contactViewSchema,
  conversionResultSchema,
  customerSummarySchema,
  customerViewSchema,
  dashboardSchema,
  demoInfoSchema,
  leadReportSchema,
  leadSummarySchema,
  leadViewSchema,
  myTasksSummarySchema,
  opportunitySummarySchema,
  opportunityViewSchema,
  performanceReportSchema,
  pipelineReportSchema,
  pipelineSchema,
  stageSchema,
  taskSchema,
  teamDetailSchema,
  teamViewSchema,
  userSummarySchema,
  userViewSchema,
  warningSchema,
  type ActivityType,
  type CompanySize,
  type DecisionMaker,
  type LeadSource,
  type LeadStatus,
  type LeadTimeline,
  type MyTaskGroup,
  type RangeName,
  type RelatedType,
  type TaskPriority,
  type TaskStatus,
} from './schemas'

export const DEFAULT_PAGE_SIZE = 25

/** The largest page the API serves (LLD 3.6). */
export const MAX_PAGE_SIZE = 100

/** Common list parameters (LLD 3.6). `q` shorter than 2 characters is ignored by the API. */
export interface ListParams {
  readonly page?: number
  readonly page_size?: number
  readonly sort?: string
  readonly q?: string
  readonly archived?: 'only'
}

export interface LeadListParams extends ListParams {
  readonly status?: readonly LeadStatus[]
  readonly source?: readonly LeadSource[]
  readonly owner_id?: string
  readonly unassigned?: boolean
  readonly customer_id?: string
  readonly converted_contact_id?: string
  readonly created_from?: string
  readonly created_to?: string
}

export interface CustomerListParams extends ListParams {
  readonly owner_id?: string
  readonly industry?: string
  readonly company_size?: CompanySize
}

export interface ContactListParams extends ListParams {
  readonly owner_id?: string
  readonly customer_id?: string
}

export interface OpportunityListParams extends ListParams {
  readonly stage_id?: string
  readonly stage_type?: 'open' | 'won' | 'lost'
  readonly owner_id?: string
  readonly customer_id?: string
  readonly contact_id?: string
  readonly lead_id?: string
  readonly close_from?: string
  readonly close_to?: string
}

export interface TaskListParams extends ListParams {
  readonly status?: readonly TaskStatus[]
  readonly priority?: readonly TaskPriority[]
  readonly assignee_id?: string
  readonly overdue?: boolean
  readonly due_from?: string
  readonly due_to?: string
  readonly related_type?: RelatedType
  readonly related_id?: string
}

export interface TimelineParams {
  readonly record_type: RelatedType
  readonly record_id: string
  readonly type?: ActivityType
  readonly combined?: boolean
  readonly page?: number
  readonly page_size?: number
}

export interface RangeParams {
  readonly range: RangeName
  readonly from?: string
  readonly to?: string
}

/** A period, optionally for one salesperson (Org Admin and Sales Manager only). */
export interface ScopedRangeParams extends RangeParams {
  readonly user_id?: string
}

// ------------------------------------------------------------------ write inputs

type Nullable<T> = { [K in keyof T]?: T[K] | null }
type Patch<T> = Nullable<T> & { readonly expected_updated_at: string }

export interface LeadInput {
  first_name: string
  last_name: string
  email?: string | null
  phone?: string | null
  customer_id?: string | null
  company_name?: string | null
  job_title?: string | null
  source: LeadSource
  industry?: string | null
  company_size?: CompanySize | null
  estimated_budget?: string | null
  requirements?: string | null
  timeline?: LeadTimeline
  decision_maker?: DecisionMaker
  notes?: string | null
  owner_id?: string | null
}

export interface CustomerInput {
  name: string
  industry?: string | null
  website?: string | null
  business_email?: string | null
  phone?: string | null
  address?: string | null
  company_size?: CompanySize | null
  owner_id?: string | null
  notes?: string | null
}

export interface ContactInput {
  first_name: string
  last_name: string
  email?: string | null
  phone?: string | null
  designation?: string | null
  customer_id?: string | null
  owner_id?: string | null
  notes?: string | null
}

export interface OpportunityInput {
  name: string
  customer_id?: string | null
  primary_contact_id?: string | null
  associated_lead_id?: string | null
  value: string
  stage_id: string
  expected_close_date: string
  owner_id?: string | null
  lost_reason?: string | null
}

export interface RelatedInput {
  type: RelatedType
  id: string
}

export interface TaskInput {
  title: string
  description?: string | null
  due_at: string
  priority?: TaskPriority
  status?: TaskStatus
  assignee_id?: string | null
  related?: RelatedInput | null
}

export interface ActivityInput {
  type: ActivityType
  subject: string
  body?: string | null
  occurred_at?: string | null
  duration_minutes?: number | null
  related: RelatedInput
  follow_up_task?: TaskInput | null
}

export interface ConversionInput {
  customer: {
    action: 'use_lead_customer' | 'link' | 'create' | 'none'
    customer_id?: string | null
    new?: CustomerInput | null
  }
  contact: { action: 'create' | 'link'; contact_id?: string | null; new?: ContactInput | null }
  opportunity?: {
    create: boolean
    name?: string | null
    value?: string | null
    stage_id?: string | null
    expected_close_date?: string | null
  }
  expected_updated_at: string
}

// ------------------------------------------------------------------ the API

function signalOption(signal: AbortSignal | undefined): { signal?: AbortSignal } {
  return signal ? { signal } : {}
}

/** Drops empty strings and `undefined`, so the API applies its defaults. */
function query(params: object): Query {
  const out: Record<string, Query[string]> = {}
  for (const [key, value] of Object.entries(params) as [string, unknown][]) {
    if (value === undefined || value === '' || value === null) continue
    if (Array.isArray(value)) {
      if (value.length) out[key] = value as (string | number)[]
    } else if (
      typeof value === 'string' ||
      typeof value === 'number' ||
      typeof value === 'boolean'
    ) {
      out[key] = value
    }
  }
  return out
}

const enc = encodeURIComponent

// Params types the list filters of each record kind; it appears once by design.
// eslint-disable-next-line @typescript-eslint/no-unnecessary-type-parameters
function records<Summary extends z.ZodType, View extends z.ZodType, Input, Params extends object>(
  client: ApiClient,
  base: string,
  summary: Summary,
  view: View,
) {
  return {
    list: (params: Params, signal?: AbortSignal) =>
      client.request(base, z.array(summary), {
        ...signalOption(signal),
        query: query({ page_size: DEFAULT_PAGE_SIZE, ...params }),
      }),
    get: (recordId: string, signal?: AbortSignal) =>
      client.request(`${base}/${enc(recordId)}`, view, signalOption(signal)),
    create: (input: Input) => client.request(base, view, { method: 'POST', body: input }),
    update: (recordId: string, patch: Patch<Input>) =>
      client.request(`${base}/${enc(recordId)}`, view, { method: 'PATCH', body: patch }),
    archive: (recordId: string) =>
      client.request(`${base}/${enc(recordId)}/archive`, view, { method: 'POST' }),
    restore: (recordId: string) =>
      client.request(`${base}/${enc(recordId)}/restore`, view, { method: 'POST' }),
    history: (recordId: string, signal?: AbortSignal) =>
      client.request(
        `${base}/${enc(recordId)}/history`,
        z.array(auditEntrySchema),
        signalOption(signal),
      ),
  }
}

export function createCrmApi(client: ApiClient) {
  return {
    info: (signal?: AbortSignal) => client.request('/info', demoInfoSchema, signalOption(signal)),

    users: (signal?: AbortSignal) =>
      client.request('/users', z.array(userViewSchema), {
        ...signalOption(signal),
        // The production list is paged (USR-API-01); the demo returns every user.
        ...(env.authMode === 'session' ? { query: { page_size: MAX_PAGE_SIZE } } : {}),
      }),
    assignableUsers: (purpose: 'record' | 'task', signal?: AbortSignal) =>
      client.request('/users/assignable', z.array(userSummarySchema), {
        ...signalOption(signal),
        query: { purpose },
      }),
    teams: (signal?: AbortSignal) =>
      client.request('/teams', z.array(teamViewSchema), signalOption(signal)),
    team: (teamId: string, signal?: AbortSignal) =>
      client.request(`/teams/${enc(teamId)}`, teamDetailSchema, signalOption(signal)),
    stages: (signal?: AbortSignal) =>
      client.request('/organization/pipeline-stages', z.array(stageSchema), signalOption(signal)),

    leads: {
      ...records<typeof leadSummarySchema, typeof leadViewSchema, LeadInput, LeadListParams>(
        client,
        '/leads',
        leadSummarySchema,
        leadViewSchema,
      ),
      changeStatus: (
        leadId: string,
        body: { status: LeadStatus; lost_reason?: string | null; expected_updated_at: string },
      ) => client.request(`/leads/${enc(leadId)}/status`, leadViewSchema, { method: 'POST', body }),
      assign: (leadId: string, body: { owner_id: string | null; expected_updated_at: string }) =>
        client.request(`/leads/${enc(leadId)}/assign`, leadViewSchema, { method: 'POST', body }),
      convert: (leadId: string, body: ConversionInput) =>
        client.request(`/leads/${enc(leadId)}/convert`, conversionResultSchema, {
          method: 'POST',
          body,
        }),
      duplicateCheck: (body: {
        email?: string | null
        phone?: string | null
        exclude_lead_id?: string
      }) =>
        client.request('/leads/duplicate-check', z.array(warningSchema), { method: 'POST', body }),
    },

    customers: {
      ...records<
        typeof customerSummarySchema,
        typeof customerViewSchema,
        CustomerInput,
        CustomerListParams
      >(client, '/customers', customerSummarySchema, customerViewSchema),
      assign: (
        customerId: string,
        body: { owner_id: string; reassign_linked: boolean; expected_updated_at: string },
      ) =>
        client.request(`/customers/${enc(customerId)}/assign`, customerViewSchema, {
          method: 'POST',
          body,
        }),
    },

    contacts: {
      ...records<
        typeof contactSummarySchema,
        typeof contactViewSchema,
        ContactInput,
        ContactListParams
      >(client, '/contacts', contactSummarySchema, contactViewSchema),
      assign: (contactId: string, body: { owner_id: string; expected_updated_at: string }) =>
        client.request(`/contacts/${enc(contactId)}/assign`, contactViewSchema, {
          method: 'POST',
          body,
        }),
    },

    opportunities: {
      ...records<
        typeof opportunitySummarySchema,
        typeof opportunityViewSchema,
        OpportunityInput,
        OpportunityListParams
      >(client, '/opportunities', opportunitySummarySchema, opportunityViewSchema),
      pipeline: (params: { owner_id?: string; customer_id?: string }, signal?: AbortSignal) =>
        client.request('/opportunities/pipeline', pipelineSchema, {
          ...signalOption(signal),
          query: query(params),
        }),
      moveStage: (
        opportunityId: string,
        body: { stage_id: string; lost_reason?: string | null; expected_updated_at: string },
      ) =>
        client.request(`/opportunities/${enc(opportunityId)}/stage`, opportunityViewSchema, {
          method: 'POST',
          body,
        }),
      assign: (opportunityId: string, body: { owner_id: string; expected_updated_at: string }) =>
        client.request(`/opportunities/${enc(opportunityId)}/assign`, opportunityViewSchema, {
          method: 'POST',
          body,
        }),
    },

    tasks: {
      ...records<typeof taskSchema, typeof taskSchema, TaskInput, TaskListParams>(
        client,
        '/tasks',
        taskSchema,
        taskSchema,
      ),
      my: (group: MyTaskGroup, signal?: AbortSignal) =>
        client.request('/tasks/my', z.array(taskSchema), {
          ...signalOption(signal),
          query: { group, page_size: 100 },
        }),
      mySummary: (signal?: AbortSignal) =>
        client.request('/tasks/my/summary', myTasksSummarySchema, signalOption(signal)),
    },

    activities: {
      timeline: (params: TimelineParams, signal?: AbortSignal) =>
        client.request('/activities', z.array(activitySchema), {
          ...signalOption(signal),
          query: query({ page_size: 50, ...params }),
        }),
      recent: (limit: number, signal?: AbortSignal) =>
        client.request('/activities/recent', z.array(activitySchema), {
          ...signalOption(signal),
          query: { limit },
        }),
      log: (input: ActivityInput) =>
        client.request('/activities', activityLoggedSchema, { method: 'POST', body: input }),
      update: (
        activityId: string,
        patch: Patch<Omit<ActivityInput, 'related' | 'follow_up_task'>>,
      ) =>
        client.request(`/activities/${enc(activityId)}`, activitySchema, {
          method: 'PATCH',
          body: patch,
        }),
      archive: (activityId: string) =>
        client.request(`/activities/${enc(activityId)}/archive`, activitySchema, {
          method: 'POST',
        }),
    },

    dashboard: (params: ScopedRangeParams, signal?: AbortSignal) =>
      client.request('/dashboard', dashboardSchema, {
        ...signalOption(signal),
        query: query(params),
      }),
    reports: {
      performance: (params: RangeParams & { sort?: string }, signal?: AbortSignal) =>
        client.request('/reports/sales-performance', performanceReportSchema, {
          ...signalOption(signal),
          query: query(params),
        }),
      /** DASH-API-03: the performance report as CSV. */
      performanceCsv: (params: RangeParams & { sort?: string }) =>
        client.download('/reports/sales-performance/export', { query: query(params) }),
      leads: (params: ScopedRangeParams, signal?: AbortSignal) =>
        client.request('/reports/leads', leadReportSchema, {
          ...signalOption(signal),
          query: query(params),
        }),
      pipeline: (params: ScopedRangeParams, signal?: AbortSignal) =>
        client.request('/reports/pipeline', pipelineReportSchema, {
          ...signalOption(signal),
          query: query(params),
        }),
    },
  }
}

export type CrmApi = ReturnType<typeof createCrmApi>

/** The application's CRM API: the demo endpoints or `/api/v1`, by `VITE_AUTH_MODE`. */
export const crmApi = createCrmApi(appApiClient)
