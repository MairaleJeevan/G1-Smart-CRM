/**
 * Query hooks of organization administration. The keys sit under the CRM cache, so one
 * write refreshes members, teams, stages and the records that show them. Writes use
 * `useCrmMutation`.
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { env } from '@/config/env'
import { useCan } from '@/features/auth/auth-context'
import { crmKeys, useUsers } from '@/features/crm/api/hooks'
import { ApiError } from '@/lib/api/errors'

import { orgApi, type AuditLogParams, type MemberListParams } from './api'

/** Whether organization changes are offered: an Org Admin with a real session. */
export function useCanAdminister(): boolean {
  return useCan('org.administer') && env.authMode === 'session'
}

/** Members matching the filters. The demo returns every user at once: filtered here. */
export function useMemberList(params: MemberListParams) {
  const session = env.authMode === 'session'
  const users = useUsers()
  const paged = useQuery({
    queryKey: crmKeys.of('users', 'list', params),
    queryFn: ({ signal }) => orgApi.users(params, signal),
    placeholderData: keepPreviousData,
    enabled: session,
  })
  if (session) {
    return {
      rows: paged.data?.data,
      meta: paged.data?.meta,
      isPending: paged.isPending,
      refreshing: paged.isPlaceholderData,
      error: paged.error,
      refetch: () => void paged.refetch(),
    }
  }
  const q = params.q.toLocaleLowerCase()
  return {
    rows: users.data?.filter(
      (u) =>
        (!params.role || u.role === params.role) &&
        (!params.status || u.status === params.status) &&
        (!q || `${u.full_name}\n${u.email ?? ''}`.toLocaleLowerCase().includes(q)),
    ),
    meta: undefined,
    isPending: users.isPending,
    refreshing: false,
    error: users.error,
    refetch: () => void users.refetch(),
  }
}

/** One member. The demo has no single-user endpoint, so the user list answers there. */
export function useMember(userId: string) {
  const session = env.authMode === 'session'
  const users = useUsers()
  const one = useQuery({
    queryKey: crmKeys.of('user', userId),
    queryFn: async ({ signal }) => (await orgApi.user(userId, signal)).data,
    enabled: session,
  })
  if (session) return one
  const found = users.data?.find((u) => u.id === userId)
  return {
    isPending: users.isPending,
    data: found,
    error:
      users.error ??
      (users.data && !found ? new ApiError(404, 'not_found', 'The member was not found.') : null),
    refetch: users.refetch,
  }
}

export function useOwnership(userId: string, enabled: boolean) {
  return useQuery({
    queryKey: crmKeys.of('user', userId, 'ownership'),
    queryFn: async ({ signal }) => (await orgApi.ownership(userId, signal)).data,
    enabled,
  })
}

export function useOrganizationSettings() {
  return useQuery({
    queryKey: crmKeys.of('organization'),
    queryFn: async ({ signal }) => (await orgApi.organization(signal)).data,
  })
}

export function useAiSettings() {
  return useQuery({
    queryKey: crmKeys.of('organization', 'ai-settings'),
    queryFn: async ({ signal }) => (await orgApi.aiSettings(signal)).data,
  })
}

export function useAiUsage() {
  return useQuery({
    queryKey: crmKeys.of('organization', 'ai-usage'),
    queryFn: async ({ signal }) => (await orgApi.aiUsage(signal)).data,
  })
}

export function useAuditLog(params: AuditLogParams) {
  return useQuery({
    queryKey: crmKeys.of('audit-log', params),
    queryFn: ({ signal }) => orgApi.auditLog(params, signal),
    placeholderData: keepPreviousData,
  })
}
