/**
 * The organization workspace screens of FRD §17.1 that appear in the main navigation,
 * with the approved sources they are built from.
 *
 * DEMO MODE: every screen here runs against the backend demo endpoints
 * (`/demo/api/v1`, fictional in-memory data, one fixed demo Org Admin, no sign-in).
 * Production use still waits for an authenticated session (LLD Section 4, draft) and
 * the frontend architecture (LLD Section 7): `waitingFor` records that.
 *
 * Not listed here on purpose:
 * - Account flows (sign up, log in, verify email, password reset, invitations, email
 *   change): public routes outside the shell. MFA and the platform console are not built.
 * - The own profile (`/profile`): reached from the user menu.
 * - CSV import (FRD §10): not built (no background jobs).
 * - Notifications (`/notifications`): reached from the top-bar bell (session mode).
 * - Platform console: Super Admin principal, its own shell (PLAT-06).
 *
 * UI "Companies" are LLD customers and UI "Deals" are LLD opportunities. `audience`
 * records the LLD 3.5.4 rule; it is documentation, not an access check (the API decides).
 */
import {
  Building2,
  CalendarClock,
  ChartColumn,
  Contact,
  Handshake,
  LayoutDashboard,
  ListChecks,
  Settings,
  Sparkles,
  Target,
  type LucideIcon,
} from 'lucide-react'

export type ScreenGroup = 'workspace' | 'organization'

export interface ScreenDefinition {
  readonly id: string
  readonly title: string
  /** Frontend route (not an API path). */
  readonly path: `/${string}`
  readonly group: ScreenGroup
  readonly icon: LucideIcon
  /** What the screen will show (FRD §17.1, "Main content"). */
  readonly summary: string
  /** FRD requirement groups the screen implements. */
  readonly requirements: string
  /** Approved API contract sections (LLD Section 3, approved v0.8). */
  readonly apiContract: string
  /** Who may use it (LLD 3.5.4). Documentation only: enforced by the API. */
  readonly audience: string
  /** Unapproved or unwritten designs the screen depends on. */
  readonly waitingFor: readonly string[]
}

export const SESSION_DEPENDENCY =
  'LLD Section 4: authentication and session design (draft, not approved)'
export const FRONTEND_LLD_DEPENDENCY = 'LLD Section 7: frontend architecture (not started)'

const base = [SESSION_DEPENDENCY, FRONTEND_LLD_DEPENDENCY] as const

export const SCREENS: readonly ScreenDefinition[] = [
  {
    id: 'dashboard',
    title: 'Dashboard',
    path: '/dashboard',
    group: 'workspace',
    icon: LayoutDashboard,
    summary: 'Sales metrics, pipeline, lead status, upcoming closes, tasks and recent activity.',
    requirements: 'FRD §9 (DASH)',
    apiContract: 'LLD 3.8.13',
    audience: 'All organization roles: organization, team, own or viewer scope',
    waitingFor: base,
  },
  {
    id: 'leads',
    title: 'Leads',
    path: '/leads',
    group: 'workspace',
    icon: Target,
    summary: 'Leads list, lead detail and lead conversion.',
    requirements: 'FRD §6 (LEAD)',
    apiContract: 'LLD 3.8.7',
    audience: 'All organization roles, within their visibility',
    waitingFor: base,
  },
  {
    id: 'companies',
    title: 'Companies',
    path: '/companies',
    group: 'workspace',
    icon: Building2,
    summary: 'Companies (customers) list and company detail.',
    requirements: 'FRD §7.2 (CUST)',
    apiContract: 'LLD 3.8.8',
    audience: 'All organization roles, within their visibility',
    waitingFor: base,
  },
  {
    id: 'contacts',
    title: 'Contacts',
    path: '/contacts',
    group: 'workspace',
    icon: Contact,
    summary: 'Contacts list and contact detail.',
    requirements: 'FRD §7.2 (CUST)',
    apiContract: 'LLD 3.8.9',
    audience: 'All organization roles, within their visibility',
    waitingFor: base,
  },
  {
    id: 'deals',
    title: 'Deals',
    path: '/deals',
    group: 'workspace',
    icon: Handshake,
    summary: 'Deals (opportunities): pipeline board, list and deal detail.',
    requirements: 'FRD §7.1, §7.3 (OPP)',
    apiContract: 'LLD 3.8.6, 3.8.10',
    audience: 'All organization roles, within their visibility',
    waitingFor: base,
  },
  {
    id: 'tasks',
    title: 'Tasks',
    path: '/tasks',
    group: 'workspace',
    icon: ListChecks,
    summary: 'My tasks, the team task list and a calendar by due date.',
    requirements: 'FRD §8.1 (TASK)',
    apiContract: 'LLD 3.8.11',
    audience: 'All organization roles, within their visibility',
    waitingFor: base,
  },
  {
    id: 'activities',
    title: 'Activities',
    path: '/activities',
    group: 'workspace',
    icon: CalendarClock,
    summary: 'Recent calls, meetings, emails and notes across records.',
    requirements: 'FRD §8.2 (ACT)',
    apiContract: 'LLD 3.8.12',
    audience: 'All organization roles, within their visibility',
    waitingFor: base,
  },
  {
    id: 'reports',
    title: 'Reports',
    path: '/reports',
    group: 'workspace',
    icon: ChartColumn,
    summary: 'Sales and team performance, lead sources and conversion, pipeline and won/lost.',
    requirements: 'FRD §9.2 (DASH-10)',
    apiContract: 'LLD 3.8.13',
    audience: 'Org Admin (organization), Sales Manager (team): report.performance',
    waitingFor: base,
  },
  {
    id: 'copilot',
    title: 'AI Copilot',
    path: '/copilot',
    group: 'workspace',
    icon: Sparkles,
    summary:
      'Lead Intelligence, Follow-up Assistant, Sales Intelligence and Reporting, through read-only CRM tools. Off by default.',
    requirements: 'FRD AI requirements (AISC, AIFU, AIAS)',
    apiContract: 'LLD 3.8.17, 3.8.18, 3.8.19; LLD Section 6',
    audience: 'Organization roles with the AI permissions, within their visibility',
    waitingFor: base,
  },
  {
    id: 'team',
    title: 'Team & settings',
    path: '/team',
    group: 'organization',
    icon: Settings,
    summary:
      'Users, teams, pipeline stages, roles and organization settings. Read-only in the demo.',
    requirements: 'FRD §5.2 (ORG)',
    apiContract: 'LLD 3.8.4, 3.8.5, 3.8.6',
    audience: 'All organization roles (read); management needs org.administer',
    waitingFor: base,
  },
]

export const SCREEN_GROUP_LABELS: Readonly<Record<ScreenGroup, string>> = {
  workspace: 'Workspace',
  organization: 'Organization',
}

export const DEFAULT_SCREEN_PATH = '/dashboard'
