/**
 * Request and response shapes of the authentication and profile API, copied from the
 * approved LLD Section 3 (3.8.1 AUTH-API-01 to 09, 3.8.2 ME-API-01, 3.8.14 NOTIF-API-01
 * and 02). Unknown response fields are ignored (LLD 3.2).
 */
import { z } from 'zod'

/** `MeView` (LLD 3.8.1): `permissions` lets the UI hide actions (UI-01). */
export const meViewSchema = z.object({
  id: z.string().min(1),
  full_name: z.string(),
  email: z.string(),
  role: z.string().min(1),
  team_id: z.string().nullable(),
  timezone: z.string(),
  permissions: z.array(z.string()),
})
export type MeView = z.infer<typeof meViewSchema>

/** `OrganizationSummary` (LLD 3.8.1). */
export const organizationSummarySchema = z.object({
  id: z.string().min(1),
  name: z.string(),
  currency: z.string(),
  default_country: z.string(),
  default_timezone: z.string(),
  status: z.string(),
  ai_enabled: z.boolean(),
})
export type OrganizationSummary = z.infer<typeof organizationSummarySchema>

/** AUTH-API-04 for an organization user: a session is created. */
export const userLoginSchema = z.object({
  access_token: z.string().min(1),
  expires_in: z.number().int().positive(),
  user: meViewSchema,
  organization: organizationSummarySchema,
})

/** AUTH-API-04 for a Super Admin: a second factor is needed (AUTH-12). No session yet. */
export const mfaRequiredSchema = z.object({
  mfa_required: z.literal(true),
  mfa_token: z.string().min(1),
  expires_in: z.number().int().positive(),
})

export const loginResultSchema = z.union([userLoginSchema, mfaRequiredSchema])
export type LoginResult = z.infer<typeof loginResultSchema>

/** AUTH-API-06: a rotated access token. */
export const refreshResultSchema = z.object({
  access_token: z.string().min(1),
  expires_in: z.number().int().positive(),
})
export type RefreshResult = z.infer<typeof refreshResultSchema>

/** NOTIF-API-02. */
export const unreadCountSchema = z.object({ unread: z.number().int().min(0) })

/** `RecordLink` (LLD 3.3.4); the label is null when the record is no longer visible. */
const recordLinkSchema = z.object({
  type: z.string(),
  id: z.string(),
  label: z.string().nullable(),
  visible: z.boolean(),
  archived: z.boolean().optional(),
})

/** `NotificationView` (LLD 3.8.14). */
export const notificationSchema = z.object({
  id: z.string().min(1),
  type: z.string(),
  actor: z.object({ id: z.string(), full_name: z.string() }).nullable(),
  target: recordLinkSchema.nullable(),
  created_at: z.string(),
  read_at: z.string().nullable(),
})
export type NotificationView = z.infer<typeof notificationSchema>

/** AUTH-03 password policy: at least 10 characters, a letter and a digit; at most 256. */
export const passwordSchema = z
  .string()
  .min(10, 'Use at least 10 characters.')
  .max(256, 'Use at most 256 characters.')
  .regex(/[A-Za-z]/, 'Include at least one letter.')
  .regex(/[0-9]/, 'Include at least one digit.')

export const emailSchema = z
  .string()
  .trim()
  .min(1, 'Enter your email address.')
  .max(254, 'Use at most 254 characters.')
  .pipe(z.email('Enter a valid email address.'))

/** `full_name` 2–100 (AUTH-API-01, AUTH-API-10, ME-API-02). */
export const fullNameSchema = z
  .string()
  .trim()
  .min(2, 'Use at least 2 characters.')
  .max(100, 'Use at most 100 characters.')

/** An IANA time zone the browser knows (AUTH-API-01, ME-API-02); the API checks again. */
export const timeZoneSchema = z
  .string()
  .min(1, 'Choose a time zone.')
  .refine(isKnownTimeZone, 'Choose a valid time zone.')

export function isKnownTimeZone(zone: string): boolean {
  try {
    new Intl.DateTimeFormat('en', { timeZone: zone })
    return true
  } catch {
    return false
  }
}

/** The organization fields of `SignupRequest` (LLD 3.8.1; FRD 3.1 rules). */
export const signupOrganizationSchema = z.object({
  name: z
    .string()
    .trim()
    .min(2, 'Use at least 2 characters.')
    .max(100, 'Use at most 100 characters.'),
  business_email: emailSchema,
  contact_number: z
    .string()
    .trim()
    .min(7, 'Use at least 7 characters.')
    .max(20, 'Use at most 20 characters.'),
  default_country: z
    .string()
    .trim()
    .toUpperCase()
    .regex(/^[A-Z]{2}$/, 'Enter a two-letter country code, for example IN.'),
  currency: z
    .string()
    .trim()
    .toUpperCase()
    .regex(/^[A-Z]{3}$/, 'Enter a three-letter currency code, for example INR.'),
  default_timezone: timeZoneSchema,
})

/** The admin fields of `SignupRequest`. */
export const signupAdminSchema = z.object({
  full_name: fullNameSchema,
  email: emailSchema,
  password: passwordSchema,
})

export type SignupOrganization = z.infer<typeof signupOrganizationSchema>
export type SignupAdmin = z.infer<typeof signupAdminSchema>

/** ME-API-02: only what changed is sent. */
export interface ProfileChanges {
  readonly full_name?: string
  readonly timezone?: string
}
