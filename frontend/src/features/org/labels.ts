import type { Role } from '@/features/crm/api/schemas'

export const ROLE_TONES: Readonly<Record<Role, 'violet' | 'blue' | 'slate'>> = {
  org_admin: 'violet',
  sales_manager: 'blue',
  sales_executive: 'slate',
  viewer: 'slate',
}

export const USER_STATUSES = ['active', 'invited', 'deactivated'] as const

/** A code such as `pipeline_stage` as words: "Pipeline stage". */
export function words(code: string): string {
  const text = code.replaceAll('_', ' ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** What a role may do, in a word or two; null when it may not. */
type Scope = string | null
type Row = readonly [
  id: string,
  action: string,
  orgAdmin: Scope,
  manager: Scope,
  executive: Scope,
  viewer: Scope,
]

const ROWS: readonly Row[] = [
  [
    'view',
    'View records',
    'All',
    'Team, unassigned leads',
    'Own, unassigned leads',
    'Viewer scope',
  ],
  ['create', 'Create leads, companies, contacts and deals', 'Yes', 'Yes', 'Yes', null],
  ['edit', 'Edit records', 'All', 'Visible', 'Own', null],
  ['assign', 'Assign or reassign', 'Anyone', 'Within own team', 'Claim an unassigned lead', null],
  ['convert', 'Convert leads', 'Yes', 'Visible', 'Own', null],
  ['archive', 'Archive and restore', 'Yes', 'Visible', null, null],
  ['erase', "Erase a person's data", 'Yes', null, null, null],
  ['work', 'Create tasks and activities', 'Yes', 'Visible records', 'Visible records', null],
  ['dashboard', 'Dashboard', 'Organization', 'Team', 'Own', 'Viewer scope'],
  ['report', 'Sales performance report', 'Organization', 'Team', null, null],
  ['csv', 'Import and export CSV', 'Yes', 'Team scope', null, null],
  ['score', 'AI lead scoring', 'Yes', 'Yes', 'Own leads', 'View scores only'],
  ['followup', 'AI follow-up', 'Yes', 'Yes', 'Own leads', null],
  ['assistant', 'AI assistant', 'Yes', 'Yes', 'Yes', 'Yes'],
  ['admin', 'Members, teams, settings, AI switch, audit log', 'Yes', null, null, null],
]

/** The role table of FRD §4.1 and LLD 3.5.4, for information: the API enforces it. */
export const ROLE_MATRIX = ROWS.map(([id, action, ...by]) => ({
  id,
  action,
  by: { org_admin: by[0], sales_manager: by[1], sales_executive: by[2], viewer: by[3] },
}))

/** Org Admins have no team; a Sales Manager's team is the one they manage (LLD 3.8.4). */
export const roleTakesTeam = (role: string): boolean =>
  role === 'sales_executive' || role === 'viewer'
