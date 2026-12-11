import { QueryClient } from '@tanstack/react-query'

import { ApiError } from '@/lib/api/errors'

/** At most two retries, and never for a 4xx answer: the same request cannot succeed. */
export function shouldRetry(failureCount: number, error: unknown): boolean {
  if (error instanceof ApiError && error.isClientError) return false
  return failureCount < 2
}

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: shouldRetry, staleTime: 30_000 },
      // A write is never repeated automatically; the user decides (UI-06 conflicts).
      mutations: { retry: false },
    },
  })
}
