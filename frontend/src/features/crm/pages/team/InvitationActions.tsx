import { useState } from 'react'

import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/dialog'

import { orgApi } from '@/features/org/api'

import { useCrmMutation } from '../../api/hooks'
import type { UserView } from '../../api/schemas'

/** Resend or cancel a pending invitation (USR-API-05 and 06). */
export function InvitationActions({
  user,
  onCancelled,
}: {
  readonly user: UserView
  readonly onCancelled?: () => void
}) {
  const [cancelling, setCancelling] = useState(false)
  const address = user.email ?? user.full_name
  const resend = useCrmMutation({
    mutationFn: () => orgApi.resendInvitation(user.id),
    success: `Invitation sent again to ${address}`,
  })
  const cancel = useCrmMutation({
    mutationFn: () => orgApi.cancelInvitation(user.id),
    success: 'Invitation cancelled',
    onSuccess: () => {
      setCancelling(false)
      onCancelled?.()
    },
  })
  return (
    <span className="inline-flex gap-1.5">
      <Button
        variant="outline"
        size="xs"
        disabled={resend.isPending}
        aria-label={`Resend the invitation of ${user.full_name}`}
        onClick={() => {
          resend.mutate(undefined)
        }}
      >
        Resend
      </Button>
      <Button
        variant="ghost"
        size="xs"
        className="text-destructive hover:text-destructive"
        aria-label={`Cancel the invitation of ${user.full_name}`}
        onClick={() => {
          setCancelling(true)
        }}
      >
        Cancel
      </Button>
      <ConfirmDialog
        open={cancelling}
        onOpenChange={setCancelling}
        title="Cancel this invitation?"
        description={`The link sent to ${address} stops working and the pending member is removed. You can invite them again later.`}
        confirmLabel="Cancel invitation"
        pending={cancel.isPending}
        onConfirm={() => {
          cancel.mutate(undefined)
        }}
      />
    </span>
  )
}
