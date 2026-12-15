/**
 * TanStack Query hooks for the demo CRM. Every write invalidates the whole `crm` cache:
 * the demo data set is small, and dashboards, lists, timelines and reports all derive
 * from the same records, so a narrower invalidation would risk stale screens.
 */
import {
  keepPreviousData,
  useMutation,
  useQuery,
  useQueryClient,
  type QueryKey,
} from '@tanstack/react-query'

import { env } from '@/config/env'
import { useGrants, useOptionalSession } from '@/features/auth/auth-context'
import { ApiError } from '@/lib/api/errors'

import { useToast } from '../ui/toast-context'
import {
  crmApi,
  type ContactListParams,
  type CustomerListParams,
  type LeadListParams,
  type OpportunityListParams,
  type RangeParams,
  type TaskListParams,
  type TimelineParams,
} from './client'
import type { MyTaskGroup, RecordType } from './schemas'

export const crmKeys = {
  all: ['crm'] as const,
  of: (...parts: readonly unknown[]): QueryKey => ['crm', ...parts],
}

// ------------------------------------------------------------------ reference data

const REFERENCE_STALE_MS = 5 * 60_000

/** `GET /info` exists only on the demo endpoints; it is never called in session mode. */
export function useDemoInfo() {
  return useQuery({
    queryKey: crmKeys.of('info'),
    queryFn: async ({ signal }) => (await crmApi.info(signal)).data,
    staleTime: REFERENCE_STALE_MS,
    enabled: env.authMode === 'demo',
  })
}

export interface ActingUser {
  readonly id: string
  readonly full_name: string
  readonly role: string
}

/**
 * The user the API acts as: the signed-in user (`MeView`) in session mode, the fixed demo
 * Org Admin (`GET /info`) in demo mode. `undefined` while unknown.
 */
export function useActingUser(): ActingUser | undefined {
  const info = useDemoInfo()
  const session = useOptionalSession()
  const grants = useGrants()
  if (grants !== 'all') return session?.user ?? undefined
  return info.data?.acting_user
}

export function useUsers() {
  return useQuery({
    queryKey: crmKeys.of('users'),
    queryFn: async ({ signal }) => (await crmApi.users(signal)).data,
    staleTime: REFERENCE_STALE_MS,
  })
}

export function useAssignableUsers(purpose: 'record' | 'task' = 'record') {
  return useQuery({
    queryKey: crmKeys.of('users', 'assignable', purpose),
    queryFn: async ({ signal }) => (await crmApi.assignableUsers(purpose, signal)).data,
    staleTime: REFERENCE_STALE_MS,
  })
}

export function useTeams() {
  return useQuery({
    queryKey: crmKeys.of('teams'),
    queryFn: async ({ signal }) => (await crmApi.teams(signal)).data,
    staleTime: REFERENCE_STALE_MS,
  })
}

export function useTeam(teamId: string | null) {
  return useQuery({
    queryKey: crmKeys.of('team', teamId),
    queryFn: async ({ signal }) => (await crmApi.team(teamId ?? '', signal)).data,
    enabled: teamId !== null,
  })
}

export function useStages() {
  return useQuery({
    queryKey: crmKeys.of('stages'),
    queryFn: async ({ signal }) => (await crmApi.stages(signal)).data,
    staleTime: REFERENCE_STALE_MS,
  })
}

// ------------------------------------------------------------------ records

export function useLeads(params: LeadListParams) {
  return useQuery({
    queryKey: crmKeys.of('leads', params),
    queryFn: ({ signal }) => crmApi.leads.list(params, signal),
    placeholderData: keepPreviousData,
  })
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

/**
 * LLD 7.4.3: a record path whose ID is not a UUID is not found, without calling the API
 * (which answers 404 for the same input, D3-5). Production IDs only: the demo uses
 * readable IDs.
 */
function requireRecordId(recordId: string): void {
  if (env.authMode === 'session' && !UUID.test(recordId)) {
    throw new ApiError(404, 'not_found', 'The record was not found.')
  }
}

export function useLead(leadId: string) {
  return useQuery({
    queryKey: crmKeys.of('lead', leadId),
    queryFn: async ({ signal }) => {
      requireRecordId(leadId)
      return (await crmApi.leads.get(leadId, signal)).data
    },
  })
}

export function useCustomers(params: CustomerListParams) {
  return useQuery({
    queryKey: crmKeys.of('customers', params),
    queryFn: ({ signal }) => crmApi.customers.list(params, signal),
    placeholderData: keepPreviousData,
  })
}

export function useCustomer(customerId: string) {
  return useQuery({
    queryKey: crmKeys.of('customer', customerId),
    queryFn: async ({ signal }) => {
      requireRecordId(customerId)
      return (await crmApi.customers.get(customerId, signal)).data
    },
  })
}

export function useContacts(params: ContactListParams) {
  return useQuery({
    queryKey: crmKeys.of('contacts', params),
    queryFn: ({ signal }) => crmApi.contacts.list(params, signal),
    placeholderData: keepPreviousData,
  })
}

export function useContact(contactId: string) {
  return useQuery({
    queryKey: crmKeys.of('contact', contactId),
    queryFn: async ({ signal }) => {
      requireRecordId(contactId)
      return (await crmApi.contacts.get(contactId, signal)).data
    },
  })
}

export function useOpportunities(params: OpportunityListParams) {
  return useQuery({
    queryKey: crmKeys.of('opportunities', params),
    queryFn: ({ signal }) => crmApi.opportunities.list(params, signal),
    placeholderData: keepPreviousData,
  })
}

export function useOpportunity(opportunityId: string) {
  return useQuery({
    queryKey: crmKeys.of('opportunity', opportunityId),
    queryFn: async ({ signal }) => {
      requireRecordId(opportunityId)
      return (await crmApi.opportunities.get(opportunityId, signal)).data
    },
  })
}

export function usePipeline(params: { owner_id?: string }) {
  return useQuery({
    queryKey: crmKeys.of('pipeline', params),
    queryFn: async ({ signal }) => (await crmApi.opportunities.pipeline(params, signal)).data,
  })
}

export function useTasks(params: TaskListParams) {
  return useQuery({
    queryKey: crmKeys.of('tasks', params),
    queryFn: ({ signal }) => crmApi.tasks.list(params, signal),
    placeholderData: keepPreviousData,
  })
}

export function useMyTasks(group: MyTaskGroup) {
  return useQuery({
    queryKey: crmKeys.of('tasks', 'my', group),
    queryFn: async ({ signal }) => (await crmApi.tasks.my(group, signal)).data,
  })
}

export function useMyTasksSummary() {
  return useQuery({
    queryKey: crmKeys.of('tasks', 'my', 'summary'),
    queryFn: async ({ signal }) => (await crmApi.tasks.mySummary(signal)).data,
  })
}

export function useTimeline(params: TimelineParams) {
  return useQuery({
    queryKey: crmKeys.of('activities', params),
    queryFn: ({ signal }) => crmApi.activities.timeline(params, signal),
  })
}

export function useRecentActivities(limit: number) {
  return useQuery({
    queryKey: crmKeys.of('activities', 'recent', limit),
    queryFn: async ({ signal }) => (await crmApi.activities.recent(limit, signal)).data,
  })
}

export function useHistory(type: Exclude<RecordType, 'task'>, recordId: string) {
  return useQuery({
    queryKey: crmKeys.of('history', type, recordId),
    queryFn: async ({ signal }) => {
      const api = {
        lead: crmApi.leads,
        customer: crmApi.customers,
        contact: crmApi.contacts,
        opportunity: crmApi.opportunities,
      }[type]
      return (await api.history(recordId, signal)).data
    },
  })
}

// ------------------------------------------------------------------ dashboard and reports

export function useDashboard(params: RangeParams & { user_id?: string }) {
  return useQuery({
    queryKey: crmKeys.of('dashboard', params),
    queryFn: async ({ signal }) => (await crmApi.dashboard(params, signal)).data,
    placeholderData: keepPreviousData,
  })
}

export function usePerformanceReport(params: RangeParams & { sort?: string }) {
  return useQuery({
    queryKey: crmKeys.of('reports', 'performance', params),
    queryFn: async ({ signal }) => (await crmApi.reports.performance(params, signal)).data,
    placeholderData: keepPreviousData,
  })
}

export function useLeadReport(params: RangeParams) {
  return useQuery({
    queryKey: crmKeys.of('reports', 'leads', params),
    queryFn: async ({ signal }) => (await crmApi.reports.leads(params, signal)).data,
    placeholderData: keepPreviousData,
  })
}

export function usePipelineReport(params: RangeParams) {
  return useQuery({
    queryKey: crmKeys.of('reports', 'pipeline', params),
    queryFn: async ({ signal }) => (await crmApi.reports.pipeline(params, signal)).data,
    placeholderData: keepPreviousData,
  })
}

// ------------------------------------------------------------------ writes

/** A plain-language message for a failed write (UI-03), with the server's wording. */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.code === 'stale_record') {
      return 'This record changed since it was loaded. The latest version is now shown: check it and try again.'
    }
    const detail = error.details[0]
    return detail ? `${error.message} ${detail.message}` : error.message
  }
  return 'Something went wrong. Try again.'
}

/** Field errors of an ERR-01 validation answer, keyed by field path without `body.`. */
export function fieldErrors(error: unknown): Readonly<Record<string, string>> {
  if (!(error instanceof ApiError)) return {}
  const out: Record<string, string> = {}
  for (const detail of error.details) {
    const key = detail.field.replace(/^body\./, '')
    out[key] ??= detail.message
  }
  return out
}

interface CrmMutationOptions<Input, Output> {
  readonly mutationFn: (input: Input) => Promise<Output>
  /** Toast shown on success; omit for none. */
  readonly success?: string | ((output: Output) => string)
  readonly onSuccess?: (output: Output) => void
}

/** A write that refreshes every CRM query and reports its outcome in a toast. */
export function useCrmMutation<Input, Output>({
  mutationFn,
  success,
  onSuccess,
}: CrmMutationOptions<Input, Output>) {
  const queryClient = useQueryClient()
  const { notify } = useToast()
  return useMutation({
    mutationFn,
    onSuccess: async (output) => {
      await queryClient.invalidateQueries({ queryKey: crmKeys.all })
      if (success) notify('success', typeof success === 'string' ? success : success(output))
      onSuccess?.(output)
    },
    onError: async (error) => {
      notify('error', 'The change was not saved', errorMessage(error))
      if (error instanceof ApiError && error.code === 'stale_record') {
        await queryClient.invalidateQueries({ queryKey: crmKeys.all })
      }
    },
  })
}
