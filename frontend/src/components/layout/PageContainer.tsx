import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

interface PageContainerProps {
  readonly children: ReactNode
  readonly className?: string
}

/** Horizontal padding and maximum width shared by every page. */
export function PageContainer({ children, className }: PageContainerProps) {
  return (
    <div className={cn('mx-auto w-full max-w-7xl px-4 py-6 sm:px-6 lg:px-10 lg:py-10', className)}>
      {children}
    </div>
  )
}
