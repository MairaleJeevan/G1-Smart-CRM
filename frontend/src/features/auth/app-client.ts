/**
 * The API client of the CRM screens, chosen by `VITE_AUTH_MODE`:
 * - `demo`: the backend demo endpoints, no credentials;
 * - `session`: the production `/api/v1` with the signed-in session's access token.
 * The CRM and AI API modules build on this one client, so no screen calls `fetch` itself.
 */
import { env } from '@/config/env'
import { createApiClient, type ApiClient } from '@/lib/api/client'

import { sessionClient } from './api'

export const appApiClient: ApiClient =
  env.authMode === 'session' ? sessionClient : createApiClient(undefined, env.demoApiBasePath)
