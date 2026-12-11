import { cn } from '@/lib/utils'

interface EnvironmentNoticeProps {
  readonly className?: string
}

/** States plainly that this build is not connected to the API yet. */
export function EnvironmentNotice({ className }: EnvironmentNoticeProps) {
  return (
    <p
      className={cn(
        'rounded-md border border-sidebar-border px-3 py-2 text-xs leading-relaxed text-sidebar-foreground',
        className,
      )}
    >
      <span className="block font-medium text-sidebar-accent-foreground">Foundation preview</span>
      Not connected to the API. Sign-in waits for the approved authentication design.
    </p>
  )
}
