/**
 * The `Permission` values of LLD 3.5.4, exactly as the API names them. UI-01: a control the
 * user may not use is hidden (LLD 7.9.2). This is a convenience only; the API decides.
 * An unknown permission in `MeView` is ignored; a missing one hides the control.
 */
export const PERMISSIONS = [
  'record.create',
  'record.edit',
  'record.assign',
  'record.archive',
  'lead.convert',
  'person.erase',
  'report.performance',
  'data.import',
  'data.export',
  'ai.score',
  'ai.followup',
  'ai.assistant',
  'org.administer',
  'audit.view',
] as const

export type Permission = (typeof PERMISSIONS)[number]

export const AI_PERMISSIONS: readonly Permission[] = ['ai.score', 'ai.followup', 'ai.assistant']

/** What decides whether a control is shown. `null`: no session data (all hidden). */
export interface Grants {
  readonly permissions: ReadonlySet<string>
  /** `OrganizationSummary.ai_enabled`; `null` when the organization is not known. */
  readonly aiEnabled: boolean | null
}

/** The navigation rules of LLD 7.9.2 for the screens that have one. */
const SCREEN_RULES: Readonly<Record<string, (grants: Grants) => boolean>> = {
  reports: (g) => g.permissions.has('report.performance'),
  copilot: (g) => g.aiEnabled === true && AI_PERMISSIONS.some((p) => g.permissions.has(p)),
}

/** `grants` is `'all'` in demo mode (the demo acts as its Org Admin). */
export function screenAllowed(screenId: string, grants: Grants | 'all'): boolean {
  if (grants === 'all') return true
  const rule = SCREEN_RULES[screenId]
  return rule ? rule(grants) : true
}
