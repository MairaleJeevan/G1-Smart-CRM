import { cn } from '@/lib/utils'

interface EnvironmentNoticeProps {
  readonly className?: string
}

/** Demo mode only: states plainly that this build runs against the in-memory backend demo, without sign-in. */
export function EnvironmentNotice({ className }: EnvironmentNoticeProps) {
  return (
    <p
      className={cn(
        'rounded-md border border-sidebar-border px-3 py-2 text-xs leading-relaxed text-sidebar-foreground',
        className,
      )}
    >
      <span className="block font-medium text-sidebar-accent-foreground">Demo Mode</span>
      Fictional in-memory data from the backend demo. No sign-in: you act as the demo Org Admin. Not
      production-ready.
    </p>
  )
}
