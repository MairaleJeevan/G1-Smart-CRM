/**
 * Response shapes of organization administration, from the approved LLD 3.8.3 to 3.8.6 and
 * 3.8.16. The demo backend does not serve these endpoints: they are used in session mode
 * only. Unknown fields are ignored (LLD 3.2).
 */
import { z } from 'zod'

import { userRefSchema, userViewSchema } from '@/features/crm/api/schemas'

export const VIEWER_SCOPES = ['organization', 'team'] as const

/** ORG-API-01 for an Org Admin. Other roles get only `OrganizationSummary`. */
export const organizationViewSchema = z.object({
  id: z.string(),
  name: z.string(),
  business_email: z.string(),
  contact_number: z.string(),
  default_country: z.string(),
  default_timezone: z.string(),
  currency: z.string(),
  viewer_scope: z.enum(VIEWER_SCOPES),
  ai_monthly_token_limit: z.number().nullish(),
  status: z.string(),
  updated_at: z.string(),
})
export type OrganizationView = z.infer<typeof organizationViewSchema>

/** ORG-API-03. */
export const aiSettingsSchema = z.object({
  ai_enabled: z.boolean(),
  ideal_customer_profile: z.string().nullable(),
  updated_at: z.string(),
})
export type AiSettings = z.infer<typeof aiSettingsSchema>

/** ORG-API-05, one entry per month. */
export const aiUsageSchema = z.object({
  month: z.string(),
  tokens_used: z.number(),
  tokens_reserved: z.number(),
  limit: z.number().nullable(),
  percent_used: z.number().nullable(),
  requests: z.number(),
  errors: z.number(),
})
export type AiUsage = z.infer<typeof aiUsageSchema>

/** A member as an Org Admin sees them: the version is needed for every change. */
export const memberSchema = userViewSchema.extend({
  email: z.string(),
  timezone: z.string(),
  status: z.string(),
  updated_at: z.string(),
})
export type Member = z.infer<typeof memberSchema>

/** USR-API-10. */
export const ownershipSchema = z.object({
  leads: z.number(),
  customers: z.number(),
  contacts: z.number(),
  open_opportunities: z.number(),
  open_tasks: z.number(),
})
export type Ownership = z.infer<typeof ownershipSchema>

/** AUD-API-01. */
export const auditLogEntrySchema = z.object({
  id: z.string(),
  occurred_at: z.string(),
  actor: z.object({ kind: z.string(), user: userRefSchema.nullable() }),
  action: z.string(),
  record: z.object({ type: z.string(), id: z.string() }).nullable(),
  changes: z.array(
    z.object({ field: z.string(), old: z.unknown().optional(), new: z.unknown().optional() }),
  ),
})
export type AuditLogEntry = z.infer<typeof auditLogEntrySchema>
