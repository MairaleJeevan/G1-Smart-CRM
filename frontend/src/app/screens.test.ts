import { describe, expect, it } from 'vitest'

import { DEFAULT_SCREEN_PATH, SCREENS, SESSION_DEPENDENCY } from './screens'

describe('SCREENS', () => {
  it('has unique ids and paths', () => {
    expect(new Set(SCREENS.map((s) => s.id)).size).toBe(SCREENS.length)
    expect(new Set(SCREENS.map((s) => s.path)).size).toBe(SCREENS.length)
  })

  it('traces every screen to requirements and an approved API contract', () => {
    for (const screen of SCREENS) {
      expect(screen.requirements).toMatch(/FRD/)
      expect(screen.apiContract).toMatch(/LLD 3\.8\.\d+/)
    }
  })

  it('marks every screen as waiting for the session design (LLD Section 4)', () => {
    for (const screen of SCREENS) {
      expect(screen.waitingFor).toContain(SESSION_DEPENDENCY)
    }
  })

  it('includes the default screen', () => {
    expect(SCREENS.some((s) => s.path === DEFAULT_SCREEN_PATH)).toBe(true)
  })
})
