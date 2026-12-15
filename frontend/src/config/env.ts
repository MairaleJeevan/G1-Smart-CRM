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
 *
 * `VITE_AUTH_MODE` chooses how the SPA reaches the CRM:
 * - `demo` (default): the backend demo endpoints, no sign-in, one fixed demo Org Admin;
 * - `session`: the production API `/api/v1` with a signed-in session (LLD 3.8.1, 3.10.1):
 *   access token in memory, refresh and CSRF cookies set by the API.
 */
import { z } from 'zod'

export const DEFAULT_DEMO_API_BASE_PATH = '/demo/api/v1'

export const AUTH_MODES = ['demo', 'session'] as const
export type AuthMode = (typeof AUTH_MODES)[number]
export const authModeSchema = z
  .string()
  .optional()
  .transform((value) => (value?.trim() ? value.trim() : 'demo'))
  .pipe(z.enum(AUTH_MODES))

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
  VITE_AUTH_MODE: authModeSchema,
})

const parsed = envSchema.parse(import.meta.env)

export const env = {
  mode: parsed.MODE,
  isDevelopment: parsed.DEV,
  isProduction: parsed.PROD,
  baseUrl: parsed.BASE_URL,
  demoApiBasePath: parsed.VITE_DEMO_API_BASE_PATH,
  authMode: parsed.VITE_AUTH_MODE,
} as const
