import { Menu } from 'lucide-react'
import { Suspense, useState } from 'react'
import { Outlet } from 'react-router'

import { Button } from '@/components/ui/button'
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from '@/components/ui/sheet'

import { useAuth } from '@/features/auth/auth-context'
import { NotificationsMenu } from '@/features/auth/NotificationsMenu'
import { UserMenu } from '@/features/auth/UserMenu'
import { GlobalSearch } from '@/features/crm/search/GlobalSearch'
import { ToastProvider } from '@/features/crm/ui/Toaster'
import { DemoBanner, LoadingRegion, Skeleton } from '@/features/demo/components'

import { Brand } from './Brand'
import { Breadcrumbs } from './Breadcrumbs'
import { PageContainer } from './PageContainer'
import { EnvironmentNotice } from './EnvironmentNotice'
import { SidebarNav } from './SidebarNav'

const MAIN_CONTENT_ID = 'main-content'

/**
 * Organization workspace layout: navy sidebar from the `lg` breakpoint, a menu sheet below
 * it, and a top bar with breadcrumbs and the global search (UI-04) on every size. In
 * session mode the top bar holds the notifications bell and the user menu; in demo mode a Demo badge and the Demo Mode banner
 * (fictional in-memory data, no sign-in). Saves and errors appear as toasts.
 */
export function AppShell() {
  const [menuOpen, setMenuOpen] = useState(false)
  const { mode } = useAuth()

  return (
    <ToastProvider>
      <div className="min-h-dvh bg-background">
        <a
          href={`#${MAIN_CONTENT_ID}`}
          className="sr-only z-50 rounded-md bg-card px-4 py-2 text-sm font-medium text-foreground shadow-raised focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus-visible:ring-2 focus-visible:ring-ring"
        >
          Skip to main content
        </a>

        <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-sidebar-border bg-sidebar lg:flex">
          <div className="px-5 pt-6 pb-8">
            <Brand />
          </div>
          <div className="flex-1 overflow-y-auto px-3">
            <SidebarNav />
          </div>
          {mode === 'demo' ? (
            <div className="p-4">
              <EnvironmentNotice />
            </div>
          ) : null}
        </aside>

        <div className="flex min-h-dvh flex-col lg:pl-64">
          <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-border bg-background/85 px-4 backdrop-blur sm:px-6">
            <Sheet open={menuOpen} onOpenChange={setMenuOpen}>
              <SheetTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  className="lg:hidden"
                  aria-label="Open navigation menu"
                >
                  <Menu aria-hidden="true" />
                </Button>
              </SheetTrigger>
              <SheetContent
                side="left"
                className="w-72 gap-0 border-sidebar-border bg-sidebar p-0 text-sidebar-foreground [&>button]:text-white"
              >
                <SheetHeader className="px-5 pt-6 pb-6">
                  <SheetTitle className="sr-only">Navigation</SheetTitle>
                  <SheetDescription className="sr-only">
                    Main navigation of G1 Smart CRM
                  </SheetDescription>
                  <Brand />
                </SheetHeader>
                <div className="flex-1 overflow-y-auto px-3">
                  <SidebarNav
                    onNavigate={() => {
                      setMenuOpen(false)
                    }}
                  />
                </div>
                {mode === 'demo' ? (
                  <div className="p-4">
                    <EnvironmentNotice />
                  </div>
                ) : null}
              </SheetContent>
            </Sheet>
            <span className="hidden text-sm font-semibold tracking-tight text-foreground md:inline lg:hidden">
              G1 Smart CRM
            </span>
            <div className="hidden min-w-0 sm:block">
              <Breadcrumbs />
            </div>
            <div className="ml-auto flex min-w-0 flex-1 items-center justify-end gap-1">
              <div className="mr-1 min-w-0 flex-1 sm:max-w-56 lg:max-w-72">
                <GlobalSearch />
              </div>
              {mode === 'session' ? (
                <>
                  <NotificationsMenu />
                  <UserMenu />
                </>
              ) : (
                <span className="rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-semibold text-amber-900">
                  Demo
                </span>
              )}
            </div>
          </header>

          {mode === 'demo' ? <DemoBanner /> : null}
          <main id={MAIN_CONTENT_ID} tabIndex={-1} className="flex-1 outline-none">
            <Suspense fallback={<PageLoading />}>
              <Outlet />
            </Suspense>
          </main>
        </div>
      </div>
    </ToastProvider>
  )
}

/** Shown while a page's code loads on first visit. */
function PageLoading() {
  return (
    <PageContainer>
      <LoadingRegion label="Loading page…">
        <Skeleton className="mb-3 h-8 w-56" />
        <Skeleton className="mb-8 h-4 w-96 max-w-full" />
        <Skeleton className="h-64" />
      </LoadingRegion>
    </PageContainer>
  )
}
