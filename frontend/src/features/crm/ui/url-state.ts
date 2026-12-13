import { useCallback } from 'react'
import { useSearchParams } from 'react-router'

/**
 * List state (page, search, filters, sort) kept in the URL query, so it survives
 * navigation to a record and back, and a filtered list can be shared as a link.
 */
export function useUrlState() {
  const [params, setParams] = useSearchParams()

  const get = useCallback((key: string, fallback = '') => params.get(key) ?? fallback, [params])
  const getAll = useCallback((key: string) => params.getAll(key), [params])

  /** Sets (or clears, for '' and []) the given keys; any change resets the page to 1. */
  const set = useCallback(
    (changes: Readonly<Record<string, string | readonly string[] | undefined>>) => {
      setParams(
        (current) => {
          const next = new URLSearchParams(current)
          for (const [key, value] of Object.entries(changes)) {
            next.delete(key)
            if (Array.isArray(value))
              for (const item of value as readonly string[]) next.append(key, item)
            else if (typeof value === 'string' && value !== '') next.set(key, value)
          }
          if (!('page' in changes)) next.delete('page')
          return next
        },
        { replace: true },
      )
    },
    [setParams],
  )

  const page = Math.max(1, Number.parseInt(get('page', '1'), 10) || 1)

  return { get, getAll, set, page, params }
}
