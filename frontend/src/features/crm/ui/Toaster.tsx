import { CircleAlert, CircleCheck, Info, X } from 'lucide-react'
import { useCallback, useMemo, useRef, useState, type ReactNode } from 'react'

import { cn } from '@/lib/utils'

import { ToastContext, type ToastMessage, type ToastTone } from './toast-context'

const ICONS = { success: CircleCheck, error: CircleAlert, info: Info } as const
const TONES: Readonly<Record<ToastTone, string>> = {
  success: 'text-emerald-700',
  error: 'text-destructive',
  info: 'text-primary',
}
const VISIBLE_MS = 5000

/** Provides `useToast` and renders the notifications (a polite live region). */
export function ToastProvider({ children }: { readonly children: ReactNode }) {
  const [toasts, setToasts] = useState<readonly ToastMessage[]>([])
  const nextId = useRef(1)

  const dismiss = useCallback((toastId: number) => {
    setToasts((current) => current.filter((t) => t.id !== toastId))
  }, [])

  const notify = useCallback(
    (tone: ToastTone, title: string, description?: string) => {
      const toastId = nextId.current++
      setToasts((current) => [
        ...current.slice(-3),
        description === undefined
          ? { id: toastId, tone, title }
          : { id: toastId, tone, title, description },
      ])
      window.setTimeout(() => {
        dismiss(toastId)
      }, VISIBLE_MS)
    },
    [dismiss],
  )

  const api = useMemo(() => ({ notify }), [notify])

  return (
    <ToastContext value={api}>
      {children}
      <div
        aria-live="polite"
        aria-label="Notifications"
        role="region"
        className="pointer-events-none fixed right-4 bottom-4 z-[60] flex w-[min(24rem,calc(100%-2rem))] flex-col gap-2"
      >
        {toasts.map((toast) => {
          const Icon = ICONS[toast.tone]
          return (
            <div
              key={toast.id}
              role={toast.tone === 'error' ? 'alert' : 'status'}
              className="pointer-events-auto flex animate-in items-start gap-3 rounded-lg border border-border bg-card p-3.5 shadow-raised fade-in-0 slide-in-from-bottom-2"
            >
              <Icon
                aria-hidden="true"
                className={cn('mt-0.5 size-4 shrink-0', TONES[toast.tone])}
              />
              <div className="min-w-0 flex-1 text-sm">
                <p className="font-medium text-foreground">{toast.title}</p>
                {toast.description ? (
                  <p className="mt-0.5 text-muted-foreground">{toast.description}</p>
                ) : null}
              </div>
              <button
                type="button"
                aria-label="Dismiss notification"
                onClick={() => {
                  dismiss(toast.id)
                }}
                className="grid size-6 shrink-0 place-items-center rounded text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
              >
                <X aria-hidden="true" className="size-3.5" />
              </button>
            </div>
          )
        })}
      </div>
    </ToastContext>
  )
}
