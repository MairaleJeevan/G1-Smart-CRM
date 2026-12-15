/**
 * Organization administration (approved LLD 3.8.3 to 3.8.6, 3.8.16). Session mode only: the
 * demo backend has none of these endpoints, and no screen calls them in demo mode. Every
 * endpoint needs an Org Admin; the API decides, the UI only hides what would be refused.
 */
import { z } from 'zod'

import { appApiClient } from '@/features/auth/app-client'
import {
  stageSchema,
  teamViewSchema,
  userViewSchema,
  type RecordType,
  type Role,
} from '@/features/crm/api/schemas'
import type { ApiClient } from '@/lib/api/client'

import {
  aiSettingsSchema,
  aiUsageSchema,
  auditLogEntrySchema,
  memberSchema,
  organizationViewSchema,
  ownershipSchema,
} from './schemas'

export interface OrganizationPatch {
  readonly name?: string
  readonly business_email?: string
  readonly contact_number?: string
  readonly default_country?: string
  readonly default_timezone?: string
  readonly viewer_scope?: 'organization' | 'team'
  readonly currency?: string
  readonly expected_updated_at: string
}

export interface MemberPatch {
  readonly full_name?: string
  readonly role?: Role
  readonly team_id?: string | null
  readonly timezone?: string
  readonly expected_updated_at: string
}

export interface MemberListParams {
  readonly page: number
  readonly q: string
  readonly role: string
  readonly status: string
}

export interface AuditLogParams {
  readonly page: number
  readonly actor_user_id?: string
  readonly record_type?: readonly string[]
  readonly occurred_from?: string
  readonly occurred_to?: string
}

const enc = encodeURIComponent
const withSignal = (signal: AbortSignal | undefined) => (signal ? { signal } : {})

export function createOrgApi(client: ApiClient) {
  return {
    /** ORG-API-01 and 02. */
    organization: (signal?: AbortSignal) =>
      client.request('/organization', organizationViewSchema, withSignal(signal)),
    updateOrganization: (body: OrganizationPatch) =>
      client.request('/organization', organizationViewSchema, { method: 'PATCH', body }),

    /** ORG-API-03 to 05. */
    aiSettings: (signal?: AbortSignal) =>
      client.request('/organization/ai-settings', aiSettingsSchema, withSignal(signal)),
    updateAiSettings: (body: {
      readonly ai_enabled?: boolean
      readonly ideal_customer_profile?: string | null
      readonly expected_updated_at: string
    }) => client.request('/organization/ai-settings', aiSettingsSchema, { method: 'PATCH', body }),
    aiUsage: (signal?: AbortSignal) =>
      client.request('/organization/ai-usage', z.array(aiUsageSchema), withSignal(signal)),

    /** USR-API-01. Only an Org Admin may send `q` or `status` (403 otherwise). */
    users: (params: MemberListParams, signal?: AbortSignal) =>
      client.request('/users', z.array(userViewSchema), {
        ...withSignal(signal),
        query: {
          page: params.page,
          page_size: 25,
          ...(params.q ? { q: params.q } : {}),
          ...(params.role ? { role: params.role } : {}),
          ...(params.status ? { status: params.status } : {}),
        },
      }),
    /** USR-API-02: `UserView` for an Org Admin, `UserSummary` otherwise. */
    user: (userId: string, signal?: AbortSignal) =>
      client.request(`/users/${enc(userId)}`, userViewSchema, withSignal(signal)),
    /** USR-API-04 to 06. */
    invite: (body: {
      readonly email: string
      readonly full_name: string
      readonly role: Role
      readonly team_id?: string
    }) => client.request('/users/invite', memberSchema, { method: 'POST', body }),
    resendInvitation: (userId: string) =>
      client.request(`/users/${enc(userId)}/invitation/resend`, z.unknown(), { method: 'POST' }),
    cancelInvitation: (userId: string) =>
      client.requestNoContent(`/users/${enc(userId)}/invitation`, { method: 'DELETE' }),
    /** USR-API-07 to 09. */
    updateUser: (userId: string, body: MemberPatch) =>
      client.request(`/users/${enc(userId)}`, memberSchema, { method: 'PATCH', body }),
    deactivate: (userId: string, expected_updated_at: string) =>
      client.request(`/users/${enc(userId)}/deactivate`, memberSchema, {
        method: 'POST',
        body: { expected_updated_at },
      }),
    reactivate: (userId: string, expected_updated_at: string) =>
      client.request(`/users/${enc(userId)}/reactivate`, memberSchema, {
        method: 'POST',
        body: { expected_updated_at },
      }),
    /** USR-API-10 and 11. */
    ownership: (userId: string, signal?: AbortSignal) =>
      client.request(`/users/${enc(userId)}/ownership`, ownershipSchema, withSignal(signal)),
    reassignRecords: (
      userId: string,
      body: { readonly to_user_id: string; readonly record_types: readonly RecordType[] },
    ) =>
      client.requestNoContent(`/users/${enc(userId)}/reassign-records`, { method: 'POST', body }),
    /** USR-API-12. */
    endSessions: (userId: string) =>
      client.requestNoContent(`/users/${enc(userId)}/sessions`, { method: 'DELETE' }),

    /** TEAM-API-03 to 05. */
    createTeam: (body: { readonly name: string; readonly manager_id: string }) =>
      client.request('/teams', teamViewSchema, { method: 'POST', body }),
    renameTeam: (
      teamId: string,
      body: { readonly name: string; readonly expected_updated_at: string },
    ) => client.request(`/teams/${enc(teamId)}`, teamViewSchema, { method: 'PATCH', body }),
    deleteTeam: (teamId: string) =>
      client.requestNoContent(`/teams/${enc(teamId)}`, { method: 'DELETE' }),

    /** STG-API-02 to 05. */
    addStage: (body: { readonly name: string }) =>
      client.request('/organization/pipeline-stages', stageSchema, { method: 'POST', body }),
    renameStage: (
      stageId: string,
      body: { readonly name: string; readonly expected_updated_at: string },
    ) =>
      client.request(`/organization/pipeline-stages/${enc(stageId)}`, stageSchema, {
        method: 'PATCH',
        body,
      }),
    reorderStages: (stageIds: readonly string[]) =>
      client.request('/organization/pipeline-stages/order', z.array(stageSchema), {
        method: 'PUT',
        body: { stage_ids: stageIds },
      }),
    removeStage: (stageId: string, moveToStageId: string | null) =>
      client.requestNoContent(`/organization/pipeline-stages/${enc(stageId)}`, {
        method: 'DELETE',
        ...(moveToStageId ? { query: { move_to_stage_id: moveToStageId } } : {}),
      }),

    /** AUD-API-01 (newest first). */
    auditLog: (params: AuditLogParams, signal?: AbortSignal) =>
      client.request('/audit-log', z.array(auditLogEntrySchema), {
        ...withSignal(signal),
        query: {
          page: params.page,
          page_size: 25,
          ...(params.actor_user_id ? { actor_user_id: params.actor_user_id } : {}),
          ...(params.record_type?.length ? { record_type: [...params.record_type] } : {}),
          ...(params.occurred_from ? { occurred_from: params.occurred_from } : {}),
          ...(params.occurred_to ? { occurred_to: params.occurred_to } : {}),
        },
      }),
  }
}

export const orgApi = createOrgApi(appApiClient)
