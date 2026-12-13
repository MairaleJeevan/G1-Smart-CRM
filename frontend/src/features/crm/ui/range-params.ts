import { useCallback } from 'react'

import type { RangeParams } from '../api/client'
import { RANGE_NAMES, type RangeName } from '../api/schemas'
import { toDateInput } from '../format'
import { useUrlState } from './url-state'

/** Dashboard and report period, kept in the URL (`range`, `from`, `to`). */
export function useRangeParams() {
  const url = useUrlState()
  const raw = url.get('range', 'this_month')
  const range: RangeName = (RANGE_NAMES as readonly string[]).includes(raw)
    ? (raw as RangeName)
    : 'this_month'
  const from = url.get('from')
  const to = url.get('to')
  const params: RangeParams = range === 'custom' ? { range, from, to } : { range }

  const { set } = url
  const change = useCallback(
    (changes: { range?: string; from?: string; to?: string }) => {
      if (changes.range === 'custom') {
        // Start a custom range from this month so far; the user then adjusts it.
        const today = new Date()
        const first = new Date(today.getFullYear(), today.getMonth(), 1)
        set({ range: 'custom', from: toDateInput(first), to: toDateInput(today) })
      } else if (changes.range !== undefined) {
        set({ range: changes.range, from: '', to: '' })
      } else {
        set(changes)
      }
    },
    [set],
  )

  return { range, from, to, params, change, url }
}
