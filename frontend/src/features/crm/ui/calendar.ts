/**
 * Calendar-date arithmetic on `YYYY-MM-DD` strings. The API reads dates in the user's time
 * zone (FRD D1), so "today" is taken in that zone; everything after that is plain calendar
 * maths in UTC, which has no daylight-saving gaps.
 */
const pad = (n: number) => String(n).padStart(2, '0')

const fromUtc = (date: Date): string =>
  `${String(date.getUTCFullYear())}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())}`

const toUtc = (day: string): Date => new Date(`${day}T00:00:00Z`)

/** The calendar date of a moment in a time zone; the browser's zone if it is unknown. */
export function dayIn(timeZone: string, moment: Date = new Date()): string {
  const options = { year: 'numeric', month: '2-digit', day: '2-digit' } as const
  try {
    return new Intl.DateTimeFormat('en-CA', { ...options, timeZone }).format(moment)
  } catch {
    return new Intl.DateTimeFormat('en-CA', options).format(moment)
  }
}

export function addDays(day: string, days: number): string {
  const date = toUtc(day)
  date.setUTCDate(date.getUTCDate() + days)
  return fromUtc(date)
}

/** The Monday of the week a date falls in. */
export function startOfWeek(day: string): string {
  return addDays(day, -((toUtc(day).getUTCDay() + 6) % 7))
}

export function startOfMonth(day: string): string {
  return `${day.slice(0, 7)}-01`
}

/** The first day of the month `months` away from the one `day` falls in. */
export function shiftMonth(day: string, months: number): string {
  const date = toUtc(startOfMonth(day))
  date.setUTCMonth(date.getUTCMonth() + months)
  return fromUtc(date)
}

export interface MonthSpan {
  readonly from: string
  readonly to: string
  /** "Dec 2026". */
  readonly label: string
  /** "Dec". */
  readonly short: string
}

const monthLong = new Intl.DateTimeFormat(undefined, {
  month: 'short',
  year: 'numeric',
  timeZone: 'UTC',
})
const monthShort = new Intl.DateTimeFormat(undefined, { month: 'short', timeZone: 'UTC' })

/** The last `count` months, oldest first; the current one ends on `today`. */
export function lastMonths(today: string, count: number): readonly MonthSpan[] {
  return Array.from({ length: count }, (_, i) => {
    const from = shiftMonth(today, i - count + 1)
    const end = addDays(shiftMonth(from, 1), -1)
    const first = toUtc(from)
    return {
      from,
      to: end > today ? today : end,
      label: monthLong.format(first),
      short: monthShort.format(first),
    }
  })
}

/** Whole weeks (Monday first) that cover the month `day` falls in. */
export function monthGrid(day: string): readonly string[] {
  const first = startOfWeek(startOfMonth(day))
  const last = addDays(startOfWeek(addDays(shiftMonth(day, 1), -1)), 6)
  const days: string[] = []
  for (let d = first; d <= last; d = addDays(d, 1)) days.push(d)
  return days
}

const monthTitleFormat = new Intl.DateTimeFormat(undefined, {
  month: 'long',
  year: 'numeric',
  timeZone: 'UTC',
})
const weekdayFormat = new Intl.DateTimeFormat(undefined, { weekday: 'short', timeZone: 'UTC' })

export const monthTitle = (day: string): string => monthTitleFormat.format(toUtc(day))
export const weekdayName = (day: string): string => weekdayFormat.format(toUtc(day))
