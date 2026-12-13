import { cn } from '@/lib/utils'

interface EnvironmentNoticeProps {
  readonly className?: string
}

/** States plainly that this build runs against the in-memory backend demo, without sign-in. */
export function EnvironmentNotice({ className }: EnvironmentNoticeProps) {
  return (
    <p
      className={cn(
        'rounded-md border border-sidebar-border px-3 py-2 text-xs leading-relaxed text-sidebar-foreground',
        className,
      )}
    >
      <span className="block font-medium text-sidebar-accent-foreground">Demo Mode</span>
      Dashboard and Leads use the backend demo: fictional in-memory data, no sign-in. Not
      production-ready.
    </p>
  )
}
