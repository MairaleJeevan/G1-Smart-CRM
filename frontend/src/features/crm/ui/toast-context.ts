import { createContext, useContext } from 'react'

export type ToastTone = 'success' | 'error' | 'info'

export interface ToastMessage {
  readonly id: number
  readonly tone: ToastTone
  readonly title: string
  readonly description?: string
}

export interface ToastApi {
  readonly notify: (tone: ToastTone, title: string, description?: string) => void
}

export const ToastContext = createContext<ToastApi>({ notify: () => undefined })

/** Shows a short notification in the corner, announced to assistive technology. */
export function useToast(): ToastApi {
  return useContext(ToastContext)
}
