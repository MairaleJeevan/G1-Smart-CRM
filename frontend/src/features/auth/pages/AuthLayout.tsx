import type { ReactNode } from 'react'
import { Link } from 'react-router'

import { Card, CardBody } from '@/components/ui/card'

import { useAuth } from '../auth-context'

interface AuthLayoutProps {
  readonly title: string
  readonly description?: string
  readonly children: ReactNode
}

/** The centred card of the account pages (login, password reset, session expired). */
export function AuthLayout({ title, description, children }: AuthLayoutProps) {
  const { mode } = useAuth()
  return (
    <main className="flex min-h-dvh items-center justify-center bg-background px-4 py-10">
      <title>{`${title} · G1 Smart CRM`}</title>
      <div className="w-full max-w-md">
        <p className="mb-6 text-center text-lg font-semibold tracking-tight text-foreground">
          G1 Smart CRM
        </p>
        <Card>
          <CardBody className="space-y-5 p-6 sm:p-8">
            <div>
              <h1 className="text-xl font-semibold tracking-tight text-foreground">{title}</h1>
              {description ? (
                <p className="mt-1.5 text-sm text-muted-foreground">{description}</p>
              ) : null}
            </div>
            {mode === 'demo' ? (
              <p
                role="note"
                className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900"
              >
                Demo mode: the CRM runs without sign-in.{' '}
                <Link className="font-medium underline" to="/dashboard">
                  Open the demo workspace
                </Link>
              </p>
            ) : null}
            {children}
          </CardBody>
        </Card>
      </div>
    </main>
  )
}
