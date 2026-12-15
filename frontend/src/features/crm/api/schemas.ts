/**
 * Response schemas of the backend demo CRM (`/demo/api/v1`, only when the backend runs
 * with `G1CRM_DEMO_MODE=true`). DEMO ONLY: in-memory data, no sign-in, not production.
 *
 * They mirror the backend response models (the module `service/dtos.py` files and
 * `api/demo.py`). Unknown fields are ignored (LLD 3.2), so object schemas are not strict.
 */
import { z } from 'zod'

// ------------------------------------------------------------------ enums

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

export const COMPANY_SIZES = ['1-10', '11-50', '51-200', '201-1000', '1000+'] as const
export const companySizeSchema = z.enum(COMPANY_SIZES)
export type CompanySize = z.infer<typeof companySizeSchema>

export const LEAD_TIMELINES = [
  'within_1_month',
  '1_3_months',
  '3_6_months',
  '6_plus_months',
  'unknown',
] as const
export type LeadTimeline = (typeof LEAD_TIMELINES)[number]

export const DECISION_MAKERS = ['yes', 'no', 'unknown'] as const
export type DecisionMaker = (typeof DECISION_MAKERS)[number]

export const RECORD_TYPES = ['lead', 'contact', 'customer', 'opportunity', 'task'] as const
export const recordTypeSchema = z.enum(RECORD_TYPES)
export type RecordType = z.infer<typeof recordTypeSchema>
/** The record types a task or activity can be related to. */
export type RelatedType = Exclude<RecordType, 'task'>

export const STAGE_TYPES = ['open', 'won', 'lost'] as const
export const stageTypeSchema = z.enum(STAGE_TYPES)
export type StageType = z.infer<typeof stageTypeSchema>

export const TASK_PRIORITIES = ['low', 'medium', 'high', 'urgent'] as const
export const taskPrioritySchema = z.enum(TASK_PRIORITIES)
export type TaskPriority = z.infer<typeof taskPrioritySchema>

export const TASK_STATUSES = ['pending', 'in_progress', 'completed', 'cancelled'] as const
export const taskStatusSchema = z.enum(TASK_STATUSES)
export type TaskStatus = z.infer<typeof taskStatusSchema>

export const MY_TASK_GROUPS = ['overdue', 'today', 'upcoming', 'completed'] as const
export type MyTaskGroup = (typeof MY_TASK_GROUPS)[number]

export const ACTIVITY_TYPES = ['call', 'meeting', 'email', 'note', 'other'] as const
export const activityTypeSchema = z.enum(ACTIVITY_TYPES)
export type ActivityType = z.infer<typeof activityTypeSchema>

export const ROLES = ['org_admin', 'sales_manager', 'sales_executive', 'viewer'] as const
export const roleSchema = z.enum(ROLES)
export type Role = z.infer<typeof roleSchema>

export const RANGE_NAMES = [
  'this_month',
  'last_month',
  'this_quarter',
  'this_year',
  'custom',
] as const
export type RangeName = (typeof RANGE_NAMES)[number]

// ------------------------------------------------------------------ shared shapes

const id = z.string().min(1)
const count = z.number().int().min(0)
/** Money travels as a decimal string ("125000.00"). */
const money = z.string()
const ratio = z.number().nullable()

export const userRefSchema = z.object({ id, full_name: z.string() })
export type UserRef = z.infer<typeof userRefSchema>

export const recordLinkSchema = z.object({
  type: recordTypeSchema,
  id,
  label: z.string(),
  visible: z.boolean(),
  archived: z.boolean(),
})
export type RecordLink = z.infer<typeof recordLinkSchema>

const archiveFields = {
  allowed_actions: z.array(z.string()),
  archived: z.boolean(),
  archived_at: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
}

export const warningSchema = z.object({
  code: z.string(),
  message: z.string(),
  details: z.unknown().optional(),
})
export type Warning = z.infer<typeof warningSchema>

export const auditEntrySchema = z.object({
  id,
  record: z.object({ type: recordTypeSchema, id }),
  action: z.string(),
  changes: z.array(
    z.object({ field: z.string(), old: z.string().nullable(), new: z.string().nullable() }),
  ),
  actor_id: z.string().nullable(),
  occurred_at: z.string(),
})
export type AuditEntry = z.infer<typeof auditEntrySchema>

// ------------------------------------------------------------------ organization

export const demoInfoSchema = z.object({
  mode: z.string(),
  storage: z.string(),
  authentication: z.string(),
  data: z.string(),
  organization: z.record(z.string(), z.string()),
  acting_user: z.object({
    id,
    full_name: z.string(),
    role: z.string(),
    permissions: z.array(z.string()),
  }),
})
export type DemoInfo = z.infer<typeof demoInfoSchema>

export const userSummarySchema = z.object({
  id,
  full_name: z.string(),
  role: roleSchema,
  team_id: z.string().nullable(),
})
export type UserSummary = z.infer<typeof userSummarySchema>

/**
 * `UserView` for Org Admins and in the demo. Other roles get `UserSummary` from the same
 * endpoint (USR-API-01), so everything beyond the summary is optional.
 */
export const userViewSchema = userSummarySchema.extend({
  email: z.string().optional(),
  timezone: z.string().optional(),
  status: z.string().optional(),
  created_at: z.string().optional(),
  updated_at: z.string().optional(),
  activated_at: z.string().nullish(),
  invited_by: userRefSchema.nullish(),
})
export type UserView = z.infer<typeof userViewSchema>

export const teamViewSchema = z.object({
  id,
  name: z.string(),
  manager: userRefSchema,
  member_count: count,
  created_at: z.string(),
  /** Sent by the production API only (LLD 3.8.5); needed to rename a team. */
  updated_at: z.string().optional(),
})
export type TeamView = z.infer<typeof teamViewSchema>

export const teamDetailSchema = teamViewSchema.extend({ members: z.array(userSummarySchema) })
export type TeamDetail = z.infer<typeof teamDetailSchema>

export const stageSchema = z.object({
  id,
  name: z.string(),
  position: z.number().int(),
  type: stageTypeSchema,
  updated_at: z.string(),
})
export type Stage = z.infer<typeof stageSchema>

// ------------------------------------------------------------------ leads

export const leadSummarySchema = z.object({
  id,
  first_name: z.string(),
  last_name: z.string(),
  email: z.string().nullable(),
  phone: z.string().nullable(),
  company_name: z.string().nullable(),
  status: leadStatusSchema,
  source: leadSourceSchema,
  owner: userRefSchema.nullable(),
  ai_score: z.number().nullish(),
  ai_category: z.string().nullish(),
  created_at: z.string(),
  archived: z.boolean(),
})
export type LeadSummary = z.infer<typeof leadSummarySchema>

export const leadViewSchema = z.object({
  id,
  first_name: z.string(),
  last_name: z.string(),
  email: z.string().nullable(),
  phone: z.string().nullable(),
  phone_e164: z.string().nullable(),
  customer: recordLinkSchema.nullable(),
  company_name: z.string().nullable(),
  job_title: z.string().nullable(),
  source: leadSourceSchema,
  industry: z.string().nullable(),
  company_size: companySizeSchema.nullable(),
  estimated_budget: z.string().nullable(),
  requirements: z.string().nullable(),
  timeline: z.enum(LEAD_TIMELINES),
  decision_maker: z.enum(DECISION_MAKERS),
  notes: z.string().nullable(),
  status: leadStatusSchema,
  lost_reason: z.string().nullable(),
  owner: userRefSchema.nullable(),
  ai: z.object({
    score: z.number().nullish(),
    category: z.string().nullish(),
    status: z.string().optional(),
    stale: z.boolean().optional(),
    scored_at: z.string().nullish(),
  }),
  conversion: z.object({
    customer: recordLinkSchema.nullable(),
    contact: recordLinkSchema.nullable(),
    opportunity: recordLinkSchema.nullable(),
    converted_at: z.string().nullable(),
    converted_by: userRefSchema.nullable(),
  }),
  created_by: userRefSchema,
  ...archiveFields,
})
export type LeadView = z.infer<typeof leadViewSchema>

export const conversionResultSchema = z.object({
  lead: leadViewSchema,
  customer: recordLinkSchema.nullable(),
  contact: recordLinkSchema,
  opportunity: recordLinkSchema.nullable(),
  warnings: z.array(warningSchema).optional(),
})
export type ConversionResult = z.infer<typeof conversionResultSchema>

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

// ------------------------------------------------------------------ companies and contacts

export const customerSummarySchema = z.object({
  id,
  name: z.string(),
  industry: z.string().nullable(),
  company_size: companySizeSchema.nullable(),
  website: z.string().nullable(),
  phone: z.string().nullable(),
  owner: userRefSchema,
  contact_count: count,
  created_at: z.string(),
  archived: z.boolean(),
})
export type CustomerSummary = z.infer<typeof customerSummarySchema>

export const customerViewSchema = customerSummarySchema.extend({
  website_domain: z.string().nullable(),
  business_email: z.string().nullable(),
  phone_e164: z.string().nullable(),
  address: z.string().nullable(),
  notes: z.string().nullable(),
  ...archiveFields,
})
export type CustomerView = z.infer<typeof customerViewSchema>

export const contactSummarySchema = z.object({
  id,
  first_name: z.string(),
  last_name: z.string(),
  email: z.string().nullable(),
  phone: z.string().nullable(),
  designation: z.string().nullable(),
  customer: recordLinkSchema.nullable(),
  owner: userRefSchema,
  created_at: z.string(),
  archived: z.boolean(),
})
export type ContactSummary = z.infer<typeof contactSummarySchema>

export const contactViewSchema = contactSummarySchema.extend({
  phone_e164: z.string().nullable(),
  notes: z.string().nullable(),
  ...archiveFields,
})
export type ContactView = z.infer<typeof contactViewSchema>

// ------------------------------------------------------------------ deals (opportunities)

export const opportunitySummarySchema = z.object({
  id,
  name: z.string(),
  customer: recordLinkSchema.nullable(),
  primary_contact: recordLinkSchema.nullable(),
  value: money,
  stage: stageSchema,
  expected_close_date: z.string(),
  is_close_date_overdue: z.boolean(),
  owner: userRefSchema,
  closed_at: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
  archived: z.boolean(),
})
export type OpportunitySummary = z.infer<typeof opportunitySummarySchema>

export const opportunityViewSchema = opportunitySummarySchema.extend({
  associated_lead: recordLinkSchema.nullable(),
  lost_reason: z.string().nullable(),
  owner_at_close: userRefSchema.nullable(),
  allowed_actions: z.array(z.string()),
  archived_at: z.string().nullable(),
})
export type OpportunityView = z.infer<typeof opportunityViewSchema>

export const pipelineSchema = z.object({
  columns: z.array(z.object({ stage: stageSchema, count, total_value: money })),
})
export type Pipeline = z.infer<typeof pipelineSchema>

// ------------------------------------------------------------------ tasks and activities

export const taskSchema = z.object({
  id,
  title: z.string(),
  description: z.string().nullable(),
  due_at: z.string(),
  priority: taskPrioritySchema,
  status: taskStatusSchema,
  assignee: userRefSchema,
  related: recordLinkSchema.nullable(),
  is_overdue: z.boolean(),
  completed_at: z.string().nullable(),
  created_by: userRefSchema,
  ...archiveFields,
})
export type Task = z.infer<typeof taskSchema>

export const myTasksSummarySchema = z.object({
  overdue: count,
  today: count,
  upcoming: count,
  completed: count,
})
export type MyTasksSummary = z.infer<typeof myTasksSummarySchema>

export const activitySchema = z.object({
  id,
  type: activityTypeSchema,
  subject: z.string(),
  body: z.string().nullable(),
  occurred_at: z.string(),
  duration_minutes: z.number().int().nullable(),
  related: recordLinkSchema,
  source: z.string(),
  ai_generated: z.boolean(),
  created_by: userRefSchema,
  ...archiveFields,
})
export type Activity = z.infer<typeof activitySchema>

export const activityLoggedSchema = z.object({
  activity: activitySchema,
  follow_up_task: taskSchema.nullable(),
})

// ------------------------------------------------------------------ dashboard and reports

export const rangeSchema = z.object({
  name: z.enum(RANGE_NAMES),
  from: z.string(),
  to: z.string(),
  timezone: z.string(),
})
export type RangeView = z.infer<typeof rangeSchema>

const countValueSchema = z.object({ count, value: money })
export type CountValue = z.infer<typeof countValueSchema>

const stageTotalSchema = z.object({ stage: stageSchema, count, value: money })
export type StageTotal = z.infer<typeof stageTotalSchema>

const sourceCountSchema = z.object({
  source: leadSourceSchema,
  created: count,
  converted: count,
  conversion_rate: ratio,
})
export type SourceCount = z.infer<typeof sourceCountSchema>

export const dashboardSchema = z.object({
  range: rangeSchema,
  scope: z.object({ kind: z.string(), user: userRefSchema.nullable() }),
  generated_at: z.string(),
  metrics: z.object({
    total_leads: count,
    qualified_leads: count,
    lead_conversion_rate: ratio,
    active_opportunities: countValueSchema,
    pipeline_by_stage: z.array(stageTotalSchema),
    won: countValueSchema,
    lost: countValueSchema,
    win_rate: ratio,
    upcoming_closes: z.object({ count, value: money, next: z.array(opportunitySummarySchema) }),
    pending_tasks: count,
    overdue_follow_ups: count,
    lead_status: leadStatusCountsSchema,
    leads_by_source: z.array(sourceCountSchema),
  }),
})
export type Dashboard = z.infer<typeof dashboardSchema>

export const performanceReportSchema = z.object({
  range: rangeSchema,
  rows: z.array(
    z.object({
      user: userRefSchema,
      leads_owned: count,
      leads_converted: count,
      won_count: count,
      won_value: money,
      lost_count: count,
      win_rate: ratio,
      tasks_completed: count,
      tasks_on_time_ratio: ratio,
    }),
  ),
  teams: z.array(
    z.object({
      team_id: id,
      team_name: z.string(),
      members: count,
      leads_owned: count,
      leads_converted: count,
      won_count: count,
      won_value: money,
      lost_count: count,
      win_rate: ratio,
      tasks_completed: count,
    }),
  ),
})
export type PerformanceReport = z.infer<typeof performanceReportSchema>

export const leadReportSchema = z.object({
  range: rangeSchema,
  total: count,
  qualified: count,
  converted: count,
  conversion_rate: ratio,
  status: leadStatusCountsSchema,
  sources: z.array(sourceCountSchema),
})
export type LeadReport = z.infer<typeof leadReportSchema>

export const pipelineReportSchema = z.object({
  range: rangeSchema,
  active: countValueSchema,
  stages: z.array(stageTotalSchema),
  won: countValueSchema,
  lost: countValueSchema,
  win_rate: ratio,
  average_won_value: money.nullable(),
  by_owner: z.array(
    z.object({
      user: userRefSchema,
      won_count: count,
      won_value: money,
      lost_count: count,
      lost_value: money,
      win_rate: ratio,
    }),
  ),
})
export type PipelineReport = z.infer<typeof pipelineReportSchema>
