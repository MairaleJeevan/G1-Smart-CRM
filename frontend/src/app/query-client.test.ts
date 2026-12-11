import { describe, expect, it } from 'vitest'

import { ApiError } from '@/lib/api/errors'

import { shouldRetry } from './query-client'

describe('shouldRetry', () => {
  it('never retries a 4xx API error', () => {
    expect(shouldRetry(0, new ApiError(404, 'not_found', 'Not found'))).toBe(false)
  })

  it('retries server and network errors at most twice', () => {
    const error = new ApiError(503, 'unavailable', 'Unavailable')
    expect(shouldRetry(0, error)).toBe(true)
    expect(shouldRetry(1, error)).toBe(true)
    expect(shouldRetry(2, error)).toBe(false)
  })
})
