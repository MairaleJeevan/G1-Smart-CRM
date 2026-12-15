import { SCREENS } from '@/app/screens'

/** Singular names of the records that have a detail page. */
const DETAIL_NAMES: Readonly<Record<string, string>> = {
  leads: 'Lead',
  companies: 'Company',
  contacts: 'Contact',
  deals: 'Deal',
  tasks: 'Task',
  team: 'Member',
}

export interface Crumb {
  readonly label: string
  readonly to?: string
}

/** The trail for a workspace path: the screen, then the record for a detail page. */
export function crumbsFor(pathname: string): readonly Crumb[] {
  const [first, second] = pathname.split('/').filter(Boolean)
  if (first === 'profile') return [{ label: 'Your profile' }]
  if (first === 'notifications') return [{ label: 'Notifications' }]
  const screen = SCREENS.find((s) => s.path === `/${first ?? ''}`)
  if (!screen) return []
  const detail = second && first ? DETAIL_NAMES[first] : undefined
  return detail
    ? [{ label: screen.title, to: screen.path }, { label: detail }]
    : [{ label: screen.title }]
}
