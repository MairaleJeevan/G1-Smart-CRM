import type { ReactNode } from 'react'
import { Navigate, type RouteObject } from 'react-router'

import { AppShell } from '@/components/layout/AppShell'
import { ActivitiesPage } from '@/features/crm/pages/activities/ActivitiesPage'
import { CompaniesPage } from '@/features/crm/pages/companies/CompaniesPage'
import { CompanyDetailPage } from '@/features/crm/pages/companies/CompanyDetailPage'
import { ContactDetailPage } from '@/features/crm/pages/contacts/ContactDetailPage'
import { ContactsPage } from '@/features/crm/pages/contacts/ContactsPage'
import { DashboardPage } from '@/features/crm/pages/dashboard/DashboardPage'
import { DealDetailPage } from '@/features/crm/pages/deals/DealDetailPage'
import { DealsPage } from '@/features/crm/pages/deals/DealsPage'
import { LeadDetailPage } from '@/features/crm/pages/leads/LeadDetailPage'
import { LeadsPage } from '@/features/crm/pages/leads/LeadsPage'
import { ReportsPage } from '@/features/crm/pages/reports/ReportsPage'
import { TasksPage } from '@/features/crm/pages/tasks/TasksPage'
import { TeamPage } from '@/features/crm/pages/team/TeamPage'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { RouteErrorPage } from '@/pages/RouteErrorPage'

import { DEFAULT_SCREEN_PATH, SCREENS } from './screens'

/**
 * The page of every navigation screen. DEMO ONLY: all of them read and write the backend
 * demo endpoints (`/demo/api/v1`): fictional in-memory data, no sign-in.
 */
export const SCREEN_PAGES: Readonly<Record<string, ReactNode>> = {
  dashboard: <DashboardPage />,
  leads: <LeadsPage />,
  companies: <CompaniesPage />,
  contacts: <ContactsPage />,
  deals: <DealsPage />,
  tasks: <TasksPage />,
  activities: <ActivitiesPage />,
  reports: <ReportsPage />,
  team: <TeamPage />,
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
        element: SCREEN_PAGES[screen.id] ?? <NotFoundPage />,
      })),
      { path: 'leads/:leadId', element: <LeadDetailPage /> },
      { path: 'companies/:companyId', element: <CompanyDetailPage /> },
      { path: 'contacts/:contactId', element: <ContactDetailPage /> },
      { path: 'deals/:dealId', element: <DealDetailPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]
