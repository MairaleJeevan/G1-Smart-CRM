import { Suspense, type ReactNode } from 'react'

/** Account pages sit outside the shell, so they bring their own loading fallback. */
export function Lazy({ children }: { readonly children: ReactNode }) {
  return (
    <Suspense fallback={<p className="p-10 text-sm text-muted-foreground">Loading…</p>}>
      {children}
    </Suspense>
  )
}
