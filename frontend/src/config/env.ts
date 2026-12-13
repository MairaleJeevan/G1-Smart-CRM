/**
 * Public build-time configuration, validated once at start-up.
 *
 * Everything in `import.meta.env` is compiled into the browser bundle and is public.
 * No secret may ever be configured here.
 *
 * The production API is always the same-origin path `/api/v1` (LLD 3.2, D3-40). The only
 * project variable is `VITE_DEMO_API_BASE_PATH`, the path of the backend demo endpoints.
 * It must be a same-origin path, never a full URL: the backend sends no CORS headers, so
 * the browser reaches it through the dev or preview server's proxy (see `vite.config.ts`).
 * Where the backend runs is set by `G1CRM_DEV_API_PROXY_TARGET`, which stays server-side.
 */
import { z } from 'zod'

export const DEFAULT_DEMO_API_BASE_PATH = '/demo/api/v1'

/** A same-origin path such as `/demo/api/v1`: no scheme, host, `//`, `..` or trailing `/`. */
export const sameOriginPathSchema = z
  .string()
  .regex(/^(\/[A-Za-z0-9_-]+)+$/, 'Must be a same-origin path such as /demo/api/v1')

const envSchema = z.object({
  MODE: z.string().min(1),
  DEV: z.boolean(),
  PROD: z.boolean(),
  BASE_URL: z.string().min(1),
  VITE_DEMO_API_BASE_PATH: z
    .string()
    .optional()
    .transform((value) => (value?.trim() ? value.trim() : DEFAULT_DEMO_API_BASE_PATH))
    .pipe(sameOriginPathSchema),
})

const parsed = envSchema.parse(import.meta.env)

export const env = {
  mode: parsed.MODE,
  isDevelopment: parsed.DEV,
  isProduction: parsed.PROD,
  baseUrl: parsed.BASE_URL,
  demoApiBasePath: parsed.VITE_DEMO_API_BASE_PATH,
} as const
