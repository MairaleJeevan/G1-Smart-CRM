import { lazy, type ReactNode } from 'react'
import { Navigate, type RouteObject } from 'react-router'

import { AppShell } from '@/components/layout/AppShell'
import { AuthRoot } from '@/features/auth/AuthRoot'
import { SignOutPage } from '@/features/auth/pages/SignOutPage'
import { RequireAuth } from '@/features/auth/RequireAuth'
import { SIGN_OUT_PATH } from '@/features/auth/return-path'
import { NotFoundPage } from '@/pages/NotFoundPage'
import { RouteErrorPage } from '@/pages/RouteErrorPage'

import { Lazy } from './Lazy'

import { DEFAULT_SCREEN_PATH, SCREENS } from './screens'

/*
 * Every page is its own chunk, loaded on first visit (the shell and navigation stay on
 * screen; AppShell shows a loading state meanwhile). A chunk that fails to load is a
 * render error, which RouteErrorPage handles.
 */
const page = <M,>(load: () => Promise<M>, pick: (module: M) => () => ReactNode) =>
  lazy(async () => ({ default: pick(await load()) }))

const DashboardPage = page(
  () => import('@/features/crm/pages/dashboard/DashboardPage'),
  (m) => m.DashboardPage,
)
const LeadsPage = page(
  () => import('@/features/crm/pages/leads/LeadsPage'),
  (m) => m.LeadsPage,
)
const LeadDetailPage = page(
  () => import('@/features/crm/pages/leads/LeadDetailPage'),
  (m) => m.LeadDetailPage,
)
const CompaniesPage = page(
  () => import('@/features/crm/pages/companies/CompaniesPage'),
  (m) => m.CompaniesPage,
)
const CompanyDetailPage = page(
  () => import('@/features/crm/pages/companies/CompanyDetailPage'),
  (m) => m.CompanyDetailPage,
)
const ContactsPage = page(
  () => import('@/features/crm/pages/contacts/ContactsPage'),
  (m) => m.ContactsPage,
)
const ContactDetailPage = page(
  () => import('@/features/crm/pages/contacts/ContactDetailPage'),
  (m) => m.ContactDetailPage,
)
const DealsPage = page(
  () => import('@/features/crm/pages/deals/DealsPage'),
  (m) => m.DealsPage,
)
const DealDetailPage = page(
  () => import('@/features/crm/pages/deals/DealDetailPage'),
  (m) => m.DealDetailPage,
)
const TasksPage = page(
  () => import('@/features/crm/pages/tasks/TasksPage'),
  (m) => m.TasksPage,
)
const TaskDetailPage = page(
  () => import('@/features/crm/pages/tasks/TaskDetailPage'),
  (m) => m.TaskDetailPage,
)
const ActivitiesPage = page(
  () => import('@/features/crm/pages/activities/ActivitiesPage'),
  (m) => m.ActivitiesPage,
)
const ReportsPage = page(
  () => import('@/features/crm/pages/reports/ReportsPage'),
  (m) => m.ReportsPage,
)
const CopilotPage = page(
  () => import('@/features/crm/pages/copilot/CopilotPage'),
  (m) => m.CopilotPage,
)
const TeamPage = page(
  () => import('@/features/crm/pages/team/TeamPage'),
  (m) => m.TeamPage,
)
const MemberPage = page(
  () => import('@/features/crm/pages/team/MemberPage'),
  (m) => m.MemberPage,
)
const NotificationsPage = page(
  () => import('@/features/auth/pages/NotificationsPage'),
  (m) => m.NotificationsPage,
)
const LoginPage = page(
  () => import('@/features/auth/pages/LoginPage'),
  (m) => m.LoginPage,
)
const ForgotPasswordPage = page(
  () => import('@/features/auth/pages/ForgotPasswordPage'),
  (m) => () => <m.ForgotPasswordPage />,
)
const ResetPasswordPage = page(
  () => import('@/features/auth/pages/ResetPasswordPage'),
  (m) => m.ResetPasswordPage,
)
const SignupPage = page(
  () => import('@/features/auth/pages/SignupPage'),
  (m) => () => <m.SignupPage />,
)
const VerifyEmailPage = page(
  () => import('@/features/auth/pages/VerifyEmailPage'),
  (m) => () => <m.VerifyEmailPage />,
)
const AcceptInvitationPage = page(
  () => import('@/features/auth/pages/AcceptInvitationPage'),
  (m) => m.AcceptInvitationPage,
)
const ConfirmEmailChangePage = page(
  () => import('@/features/auth/pages/ConfirmEmailChangePage'),
  (m) => m.ConfirmEmailChangePage,
)
const ProfilePage = page(
  () => import('@/features/auth/pages/ProfilePage'),
  (m) => m.ProfilePage,
)
const SessionExpiredPage = page(
  () => import('@/features/auth/pages/SessionExpiredPage'),
  (m) => m.SessionExpiredPage,
)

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
  copilot: <CopilotPage />,
  team: <TeamPage />,
}

/**
 * Public account pages (approved LLD 3.8.1; paths of LLD 7.4.3). They need no session.
 * The email links point at `/verify-email`, `/reset-password`, `/accept-invitation` and
 * `/confirm-email-change`, with the token in the fragment.
 */
export const ACCOUNT_PAGES: Readonly<Record<string, ReactNode>> = {
  '/signup': <SignupPage />,
  '/login': <LoginPage />,
  '/forgot-password': <ForgotPasswordPage />,
  '/verify-email': <VerifyEmailPage />,
  '/reset-password': <ResetPasswordPage />,
  '/accept-invitation': <AcceptInvitationPage />,
  '/confirm-email-change': <ConfirmEmailChangePage />,
  '/session-expired': <SessionExpiredPage />,
  // Not its own chunk: it must open when the server cannot be reached.
  [SIGN_OUT_PATH]: <SignOutPage />,
}
export const ACCOUNT_PATHS = Object.keys(ACCOUNT_PAGES)

/**
 * The route table. Shared by the browser router and by tests (memory router). The root
 * provides the session; the workspace is protected by RequireAuth (open in demo mode).
 */
export const routes: RouteObject[] = [
  {
    element: <AuthRoot />,
    errorElement: <RouteErrorPage />,
    children: [
      ...ACCOUNT_PATHS.map((path): RouteObject => ({
        path,
        element: <Lazy>{ACCOUNT_PAGES[path]}</Lazy>,
      })),
      {
        path: '/',
        element: (
          <RequireAuth>
            <AppShell />
          </RequireAuth>
        ),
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
          { path: 'tasks/:taskId', element: <TaskDetailPage /> },
          { path: 'team/:userId', element: <MemberPage /> },
          { path: 'notifications', element: <NotificationsPage /> },
          { path: 'profile', element: <ProfilePage /> },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
]
