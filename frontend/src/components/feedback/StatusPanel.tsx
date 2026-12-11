import type { LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

type Tone = 'neutral' | 'danger'

interface StatusPanelProps {
  readonly icon: LucideIcon
  readonly title: string
  readonly children?: ReactNode
  readonly tone?: Tone
  readonly className?: string
}

const toneStyles: Readonly<Record<Tone, string>> = {
  neutral: 'bg-accent text-accent-foreground',
  danger: 'bg-red-50 text-destructive',
}

/** A calm, centred message for empty, unavailable and error states. */
export function StatusPanel({
  icon: Icon,
  title,
  children,
  tone = 'neutral',
  className,
}: StatusPanelProps) {
  return (
    <section
      className={cn(
        'rounded-xl border border-border bg-card px-6 py-10 shadow-surface sm:px-10',
        className,
      )}
    >
      <div className="mx-auto flex max-w-xl flex-col items-center text-center">
        <span
          aria-hidden="true"
          className={cn('mb-5 grid size-11 place-items-center rounded-full', toneStyles[tone])}
        >
          <Icon className="size-5" />
        </span>
        <h2 className="text-lg font-semibold tracking-tight text-foreground">{title}</h2>
        {children ? (
          <div className="mt-2 text-sm leading-relaxed text-muted-foreground">{children}</div>
        ) : null}
      </div>
    </section>
  )
}
