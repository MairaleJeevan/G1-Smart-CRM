import { Link, useLocation } from 'react-router'

import { Button } from '@/components/ui/button'

import { AuthLayout } from './AuthLayout'

/** Shown when the API ends the session (401): the user signs in again and returns. */
export function SessionExpiredPage() {
  const location = useLocation()
  const state: unknown = location.state
  return (
    <AuthLayout
      title="Your session has ended"
      description="For your security, sign in again to continue. Unsaved changes were not kept."
    >
      <Button asChild className="w-full">
        <Link to="/login" state={state}>
          Sign in again
        </Link>
      </Button>
    </AuthLayout>
  )
}
