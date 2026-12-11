/**
 * The organization workspace screens of FRD §17.1 that appear in the main navigation,
 * with the approved sources they are built from and what they are still waiting for.
 *
 * None of these screens is implemented in UI Step 1: every one of them reads or writes
 * CRM data, and every CRM endpoint needs an authenticated session (LLD 3.5.2), whose
 * client design is LLD Section 4 (draft, not approved). The registry drives the
 * navigation and the "not available yet" pages, so nothing pretends to work.
 *
 * Not listed here on purpose:
 * - Account flows (sign up, log in, MFA, verify email, password reset, accept
 *   invitation): public layout, blocked by LLD Section 4.
 * - Notifications panel and AI assistant panel: panels in the top bar, not pages.
 * - Platform console: Super Admin principal, its own shell (PLAT-06), LLD Section 4 (MFA).
 *
 * UI-01 (actions the user may not perform are hidden) will filter this list by the
 * `permissions` of `MeView` (LLD 3.8.1) once a session exists. `audience` records the
 * LLD 3.5.4 rule for that work; it is documentation, not an access check.
 */
import {
  Building2,
  ChartColumn,
  Contact,
  FileUp,
  Handshake,
  LayoutDashboard,
  ListChecks,
  Settings,
  Target,
  UserRound,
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
    summary: 'Sales metrics for the scope the user may see.',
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
    id: 'customers',
    title: 'Customers',
    path: '/customers',
    group: 'workspace',
    icon: Building2,
    summary: 'Customers list and customer detail.',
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
    id: 'opportunities',
    title: 'Opportunities',
    path: '/opportunities',
    group: 'workspace',
    icon: Handshake,
    summary: 'Opportunities list, pipeline (Kanban) and opportunity detail.',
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
    summary: 'My tasks and the tasks list.',
    requirements: 'FRD §8.1 (TASK)',
    apiContract: 'LLD 3.8.11',
    audience: 'All organization roles, within their visibility',
    waitingFor: base,
  },
  {
    id: 'reports',
    title: 'Reports',
    path: '/reports',
    group: 'workspace',
    icon: ChartColumn,
    summary: 'Sales performance report.',
    requirements: 'FRD §9.2 (DASH-10)',
    apiContract: 'LLD 3.8.13',
    audience: 'Org Admin (organization), Sales Manager (team): report.performance',
    waitingFor: base,
  },
  {
    id: 'imports',
    title: 'Import',
    path: '/imports',
    group: 'workspace',
    icon: FileUp,
    summary: 'CSV import wizard.',
    requirements: 'FRD §10 (IMP)',
    apiContract: 'LLD 3.8.15',
    audience: 'Org Admin; Sales Manager (team scope): data.import',
    waitingFor: [...base, 'LLD Section 5: background jobs (not started)'],
  },
  {
    id: 'settings',
    title: 'Settings',
    path: '/settings',
    group: 'organization',
    icon: Settings,
    summary:
      'Organization, users, teams, pipeline stages, AI settings and usage, AI log, audit trail and organization closure.',
    requirements: 'FRD §5.2 (ORG), §12 (AUD), §13 (AI)',
    apiContract: 'LLD 3.8.3 to 3.8.6, 3.8.16, 3.8.20',
    audience: 'Org Admin: org.administer, audit.view',
    waitingFor: [...base, 'LLD Section 6: AI design (not started), for the AI settings'],
  },
  {
    id: 'profile',
    title: 'Profile',
    path: '/profile',
    group: 'organization',
    icon: UserRound,
    summary: 'Own name, time zone, password and email address.',
    requirements: 'FRD AUTH-11, AUTH-13',
    apiContract: 'LLD 3.8.1 (AUTH-API-11), 3.8.2',
    audience: 'All organization roles, Viewer included',
    waitingFor: base,
  },
]

export const SCREEN_GROUP_LABELS: Readonly<Record<ScreenGroup, string>> = {
  workspace: 'Workspace',
  organization: 'Organization',
}

export const DEFAULT_SCREEN_PATH = '/dashboard'
