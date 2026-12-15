import { useEffect, useRef, useState } from 'react'

export type ConsumeState =
  | { readonly status: 'missing' }
  | { readonly status: 'working' }
  | { readonly status: 'done' }
  | { readonly status: 'failed'; readonly error: unknown }

/**
 * Posts a one-time email-link token once (AUTH-API-02, AUTH-API-12). The ref keeps a
 * development double effect from spending the token twice.
 */
export function useConsumeToken(
  token: string | null,
  consume: (token: string) => Promise<void>,
  enabled: boolean,
): ConsumeState {
  const [state, setState] = useState<ConsumeState>(
    token ? { status: 'working' } : { status: 'missing' },
  )
  const sent = useRef(false)
  useEffect(() => {
    if (!token || !enabled || sent.current) return
    sent.current = true
    consume(token).then(
      () => {
        setState({ status: 'done' })
      },
      (error: unknown) => {
        setState({ status: 'failed', error })
      },
    )
  }, [token, consume, enabled])
  return state
}
