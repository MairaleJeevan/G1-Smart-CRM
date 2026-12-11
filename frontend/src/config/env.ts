/**
 * Public build-time configuration, validated once at start-up.
 *
 * Everything in `import.meta.env` is compiled into the browser bundle and is public.
 * No secret may ever be configured here. The project defines no `VITE_` variables:
 * the API is always the same-origin path `/api/v1` (LLD 3.2, D3-40), so there is
 * nothing environment-specific for the browser to know beyond Vite's own values.
 */
import { z } from 'zod'

const envSchema = z.object({
  MODE: z.string().min(1),
  DEV: z.boolean(),
  PROD: z.boolean(),
  BASE_URL: z.string().min(1),
})

const parsed = envSchema.parse(import.meta.env)

export const env = {
  mode: parsed.MODE,
  isDevelopment: parsed.DEV,
  isProduction: parsed.PROD,
  baseUrl: parsed.BASE_URL,
} as const
