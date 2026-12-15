import { NavLink } from 'react-router'

import { SCREEN_GROUP_LABELS, SCREENS, type ScreenGroup } from '@/app/screens'
import { useGrants } from '@/features/auth/auth-context'
import { screenAllowed } from '@/features/auth/permissions'
import { cn } from '@/lib/utils'

const GROUP_ORDER: readonly ScreenGroup[] = ['workspace', 'organization']

interface SidebarNavProps {
  /** Called after a link is chosen, so the mobile menu can close. */
  readonly onNavigate?: () => void
}

/**
 * Primary navigation. Entries are filtered by `MeView.permissions` and the organization's
 * AI switch (UI-01, LLD 7.9.2). In demo mode every screen is listed. The API still refuses
 * anything the user may not do: hiding an entry is a convenience.
 */
export function SidebarNav({ onNavigate }: SidebarNavProps) {
  const grants = useGrants()
  const screens = SCREENS.filter((screen) => screenAllowed(screen.id, grants))
  return (
    <nav aria-label="Main" className="flex flex-col gap-6">
      {GROUP_ORDER.map((group) => {
        const headingId = `nav-group-${group}`
        return (
          <section key={group} aria-labelledby={headingId}>
            <h2
              id={headingId}
              className="mb-2 px-3 text-[0.6875rem] font-medium tracking-[0.08em] text-sidebar-muted uppercase"
            >
              {SCREEN_GROUP_LABELS[group]}
            </h2>
            <ul className="flex flex-col gap-0.5">
              {screens
                .filter((screen) => screen.group === group)
                .map((screen) => {
                  const Icon = screen.icon
                  return (
                    <li key={screen.id}>
                      <NavLink
                        to={screen.path}
                        onClick={onNavigate}
                        className={({ isActive }) =>
                          cn(
                            'group relative flex items-center gap-3 rounded-md px-3 py-2 text-sm font-medium transition-colors outline-none focus-visible:ring-2 focus-visible:ring-sidebar-primary',
                            isActive
                              ? 'bg-sidebar-accent text-sidebar-accent-foreground'
                              : 'text-sidebar-foreground hover:bg-sidebar-accent/60 hover:text-sidebar-accent-foreground',
                          )
                        }
                      >
                        {({ isActive }) => (
                          <>
                            <span
                              aria-hidden="true"
                              className={cn(
                                'absolute inset-y-1.5 left-0 w-0.5 rounded-full bg-sidebar-primary transition-opacity',
                                isActive ? 'opacity-100' : 'opacity-0',
                              )}
                            />
                            <Icon
                              aria-hidden="true"
                              className={cn(
                                'size-4 shrink-0',
                                isActive ? 'text-sidebar-primary' : 'text-sidebar-muted',
                              )}
                            />
                            {screen.title}
                          </>
                        )}
                      </NavLink>
                    </li>
                  )
                })}
            </ul>
          </section>
        )
      })}
    </nav>
  )
}
