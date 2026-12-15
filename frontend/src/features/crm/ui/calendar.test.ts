import { describe, expect, it } from 'vitest'

import { addDays, dayIn, lastMonths, monthGrid, shiftMonth, startOfWeek } from './calendar'

describe('calendar dates', () => {
  it('takes today in the given time zone', () => {
    const moment = new Date('2026-12-31T20:00:00Z')
    expect(dayIn('Asia/Kolkata', moment)).toBe('2027-01-01')
    expect(dayIn('America/New_York', moment)).toBe('2026-12-31')
  })

  it('adds days across month, leap-day and year ends', () => {
    expect(addDays('2026-12-31', 1)).toBe('2027-01-01')
    expect(addDays('2028-02-28', 1)).toBe('2028-02-29')
    expect(addDays('2026-03-01', -1)).toBe('2026-02-28')
  })

  it('starts weeks on Monday', () => {
    expect(startOfWeek('2026-12-14')).toBe('2026-12-14')
    expect(startOfWeek('2026-12-20')).toBe('2026-12-14')
  })

  it('moves by whole months from any day', () => {
    expect(shiftMonth('2026-01-31', 1)).toBe('2026-02-01')
    expect(shiftMonth('2026-01-31', -1)).toBe('2025-12-01')
  })

  it('lists the last months, the current one ending today', () => {
    expect(lastMonths('2026-02-10', 3).map(({ from, to }) => [from, to])).toEqual([
      ['2025-12-01', '2025-12-31'],
      ['2026-01-01', '2026-01-31'],
      ['2026-02-01', '2026-02-10'],
    ])
  })

  it('covers a month with whole weeks', () => {
    const days = monthGrid('2026-12-15')
    expect(days[0]).toBe('2026-11-30')
    expect(days.at(-1)).toBe('2027-01-03')
    expect(days.length % 7).toBe(0)
  })
})
