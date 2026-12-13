import type { ReactNode } from 'react'
import { Navigate, type RouteObject } from 'react-router'

import { AppShell } from '@/components/layout/AppShell'
import { DashboardPage } from '@/features/demo/DashboardPage'
import { LeadDetailPage } from '@/features/demo/LeadDetailPage'
import { LeadsPage } from '@/features/demo/LeadsPage'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { RouteErrorPage } from '@/pages/RouteErrorPage'
import { ScreenStatusPage } from '@/pages/ScreenStatusPage'

import { DEFAULT_SCREEN_PATH, SCREENS } from './screens'

/**
 * Screens served by the backend demo endpoints (`/demo/api/v1`). DEMO ONLY: in-memory
 * data, no sign-in. Every other screen keeps its "not available yet" page.
 */
export const DEMO_SCREEN_PAGES: Readonly<Record<string, ReactNode>> = {
  dashboard: <DashboardPage />,
  leads: <LeadsPage />,
}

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
        element: DEMO_SCREEN_PAGES[screen.id] ?? <ScreenStatusPage screen={screen} />,
      })),
      { path: 'leads/:leadId', element: <LeadDetailPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]
