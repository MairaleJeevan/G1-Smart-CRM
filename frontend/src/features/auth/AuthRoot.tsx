import { Outlet } from 'react-router'

import { AuthProvider } from './AuthProvider'

/** The root route element: every page, public or protected, sees the session. */
export function AuthRoot() {
  return (
    <AuthProvider>
      <Outlet />
    </AuthProvider>
  )
}
