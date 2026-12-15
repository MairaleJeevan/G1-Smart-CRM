import { useCallback } from 'react'

import type { RangeParams } from '../api/client'
import { useTimeZone } from '../api/hooks'
import { RANGE_NAMES, type RangeName } from '../api/schemas'
import { RANGE_LABELS } from '../format'
import { addDays, dayIn, startOfMonth, startOfWeek } from './calendar'
import { useUrlState } from './url-state'

/**
 * The periods a user can pick. `today` and `this_week` are not API ranges: they are sent as
 * `custom` with dates in the user's time zone.
 */
export const PERIODS = ['today', 'this_week', ...RANGE_NAMES] as const
export type Period = (typeof PERIODS)[number]

export const PERIOD_LABELS: Readonly<Record<Period, string>> = {
  today: 'Today',
  this_week: 'This week',
  ...RANGE_LABELS,
}

function toParams(period: Period, from: string, to: string, today: string): RangeParams {
  if (period === 'today') return { range: 'custom', from: today, to: today }
  if (period === 'this_week') {
    // The whole week, Monday to Sunday, as the API's own ranges also run to their end.
    const monday = startOfWeek(today)
    return { range: 'custom', from: monday, to: addDays(monday, 6) }
  }
  const range: RangeName = period
  return range === 'custom' ? { range, from, to } : { range }
}

/** Dashboard and report period, kept in the URL (`range`, `from`, `to`). */
export function useRangeParams() {
  const url = useUrlState()
  const today = dayIn(useTimeZone())
  const raw = url.get('range', 'this_month')
  const range: Period = (PERIODS as readonly string[]).includes(raw)
    ? (raw as Period)
    : 'this_month'
  const from = url.get('from')
  const to = url.get('to')

  const { set } = url
  const change = useCallback(
    (changes: { range?: string; from?: string; to?: string }) => {
      if (changes.range === 'custom') {
        // Start a custom range from this month so far; the user then adjusts it.
        set({ range: 'custom', from: startOfMonth(today), to: today })
      } else if (changes.range !== undefined) {
        set({ range: changes.range, from: '', to: '' })
      } else {
        set(changes)
      }
    },
    [set, today],
  )

  return { range, from, to, today, params: toParams(range, from, to, today), change, url }
}
