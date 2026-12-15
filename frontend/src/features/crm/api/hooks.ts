/**
 * TanStack Query hooks for the demo CRM. Every write invalidates the whole `crm` cache:
 * the demo data set is small, and dashboards, lists, timelines and reports all derive
 * from the same records, so a narrower invalidation would risk stale screens.
 */
import {
  keepPreviousData,
  useMutation,
  useQueries,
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
  type ScopedRangeParams,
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

/** Org Admins and Sales Managers work across people: filter by user, bulk changes (LLD 3.5.4). */
export function useIsTeamLead(): boolean {
  const role = useActingUser()?.role
  return role === 'org_admin' || role === 'sales_manager'
}

/**
 * The time zone the API computes periods in (FRD D1): the signed-in user's, or the demo
 * organization's. The browser's while that is unknown.
 */
export function useTimeZone(): string {
  const info = useDemoInfo()
  const session = useOptionalSession()
  return (
    session?.user?.timezone ??
    info.data?.organization['timezone'] ??
    Intl.DateTimeFormat().resolvedOptions().timeZone
  )
}

/** Choices for "salesperson" filters: everyone who can own records. */
export function useOwnerOptions() {
  const users = useUsers()
  return (users.data ?? [])
    .filter((u) => u.role !== 'viewer')
    .map((u) => ({ value: u.id, label: u.full_name }))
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

export function useTask(taskId: string) {
  return useQuery({
    queryKey: crmKeys.of('task', taskId),
    queryFn: async ({ signal }) => {
      requireRecordId(taskId)
      return (await crmApi.tasks.get(taskId, signal)).data
    },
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

export function useDashboard(params: ScopedRangeParams) {
  return useQuery({
    queryKey: crmKeys.of('dashboard', params),
    queryFn: async ({ signal }) => (await crmApi.dashboard(params, signal)).data,
    placeholderData: keepPreviousData,
  })
}

/**
 * Closed deals for each period, one dashboard request per period: the API has no trend
 * endpoint, and its own won and lost definitions (DASH-01) are used unchanged.
 */
export function useClosedDealsByPeriod(
  periods: readonly { readonly from: string; readonly to: string }[],
  userId: string,
) {
  return useQueries({
    queries: periods.map(({ from, to }) => {
      const params: ScopedRangeParams = {
        range: 'custom',
        from,
        to,
        ...(userId ? { user_id: userId } : {}),
      }
      return {
        queryKey: crmKeys.of('dashboard', params),
        queryFn: async ({ signal }: { signal: AbortSignal }) =>
          (await crmApi.dashboard(params, signal)).data,
      }
    }),
    combine: (results) => ({
      isPending: results.some((r) => r.isPending),
      error: results.find((r) => r.isError)?.error ?? null,
      data: results.map((r) => r.data?.metrics),
      refetch: () => {
        for (const r of results) void r.refetch()
      },
    }),
  })
}

export function usePerformanceReport(params: RangeParams & { sort?: string }) {
  return useQuery({
    queryKey: crmKeys.of('reports', 'performance', params),
    queryFn: async ({ signal }) => (await crmApi.reports.performance(params, signal)).data,
    placeholderData: keepPreviousData,
  })
}

export function useLeadReport(params: ScopedRangeParams) {
  return useQuery({
    queryKey: crmKeys.of('reports', 'leads', params),
    queryFn: async ({ signal }) => (await crmApi.reports.leads(params, signal)).data,
    placeholderData: keepPreviousData,
  })
}

export function usePipelineReport(params: ScopedRangeParams) {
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
