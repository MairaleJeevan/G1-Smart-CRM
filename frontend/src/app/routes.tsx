import { Navigate, type RouteObject } from 'react-router'

import { AppShell } from '@/components/layout/AppShell'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { RouteErrorPage } from '@/pages/RouteErrorPage'
import { ScreenStatusPage } from '@/pages/ScreenStatusPage'

import { DEFAULT_SCREEN_PATH, SCREENS } from './screens'

/** The route table. Shared by the browser router and by tests (memory router). */
export const routes: RouteObject[] = [
  {
    path: '/',
    element: <AppShell />,
    errorElement: <RouteErrorPage />,
    children: [
      { index: true, element: <Navigate to={DEFAULT_SCREEN_PATH} replace /> },
      ...SCREENS.map((screen): RouteObject => ({
        path: screen.path.slice(1),
        element: <ScreenStatusPage screen={screen} />,
      })),
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]
