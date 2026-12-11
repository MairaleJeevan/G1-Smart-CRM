import { cn } from '@/lib/utils'

interface BrandProps {
  readonly className?: string
}

/** Product mark and name, for the navy sidebar. */
export function Brand({ className }: BrandProps) {
  return (
    <div className={cn('flex items-center gap-3', className)}>
      <span
        aria-hidden="true"
        className="grid size-9 place-items-center rounded-lg bg-gradient-to-br from-sidebar-primary to-blue-700 text-sm font-semibold tracking-tight text-white shadow-[0_0_0_1px_rgb(255_255_255/0.08)_inset]"
      >
        G1
      </span>
      <span className="flex flex-col leading-tight">
        <span className="text-sm font-semibold tracking-tight text-sidebar-accent-foreground">
          G1 Smart CRM
        </span>
        <span className="text-xs text-sidebar-muted">Sales workspace</span>
      </span>
    </div>
  )
}
