import { describe, expect, it } from 'vitest'

import { DEFAULT_DEMO_API_BASE_PATH, env, sameOriginPathSchema } from './env'

describe('demo API base path', () => {
  it('defaults to /demo/api/v1', () => {
    expect(DEFAULT_DEMO_API_BASE_PATH).toBe('/demo/api/v1')
    expect(env.demoApiBasePath).toBe('/demo/api/v1')
  })

  it.each(['/demo/api/v1', '/api/v1', '/x'])('accepts the same-origin path %s', (path) => {
    expect(sameOriginPathSchema.safeParse(path).success).toBe(true)
  })

  it.each([
    'http://127.0.0.1:8000/demo/api/v1',
    '//evil.example/demo',
    'demo/api/v1',
    '/demo/api/v1/',
    '/demo/../api',
    '',
  ])('rejects %s: the backend sends no CORS headers, so only same-origin paths work', (path) => {
    expect(sameOriginPathSchema.safeParse(path).success).toBe(false)
  })
})
