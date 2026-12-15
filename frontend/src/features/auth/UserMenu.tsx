import { LogOut, UserRound, UserRoundCog } from 'lucide-react'
import { Popover } from 'radix-ui'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'

import { Button } from '@/components/ui/button'

import { useAuth } from './auth-context'

/** The signed-in user (MeView) and sign-out (AUTH-API-07). Session mode only. */
export function UserMenu() {
  const { session, api } = useAuth()
  const navigate = useNavigate()
  const [busy, setBusy] = useState(false)
  const [open, setOpen] = useState(false)
  const user = session.user
  if (!user) return null

  async function signOut() {
    setBusy(true)
    try {
      await api.logout()
    } catch {
      // The local session has ended in any case (api.logout clears it).
    } finally {
      setBusy(false)
      await navigate('/login', { replace: true })
    }
  }

  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <Button variant="ghost" size="sm" aria-label={`Account: ${user.full_name}`}>
          <UserRound aria-hidden="true" />
          <span className="hidden max-w-40 truncate sm:inline">{user.full_name}</span>
        </Button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          align="end"
          sideOffset={6}
          aria-label="Account"
          className="z-50 w-72 rounded-xl border border-border bg-card p-4 text-sm shadow-raised"
        >
          <p className="font-semibold text-foreground">{user.full_name}</p>
          <p className="truncate text-muted-foreground">{user.email}</p>
          <dl className="mt-3 grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 text-xs">
            <dt className="text-muted-foreground">Role</dt>
            <dd className="text-foreground">{user.role.replaceAll('_', ' ')}</dd>
            {session.organization ? (
              <>
                <dt className="text-muted-foreground">Organization</dt>
                <dd className="text-foreground">{session.organization.name}</dd>
              </>
            ) : null}
            <dt className="text-muted-foreground">Time zone</dt>
            <dd className="text-foreground">{user.timezone}</dd>
          </dl>
          <Button asChild variant="outline" className="mt-4 w-full">
            <Link
              to="/profile"
              onClick={() => {
                setOpen(false)
              }}
            >
              <UserRoundCog aria-hidden="true" />
              Your profile
            </Link>
          </Button>
          <Button
            variant="outline"
            className="mt-2 w-full"
            disabled={busy}
            onClick={() => void signOut()}
          >
            <LogOut aria-hidden="true" />
            {busy ? 'Signing out…' : 'Sign out'}
          </Button>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}
