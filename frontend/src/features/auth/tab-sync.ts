/**
 * Coordination between browser tabs (LLD 7.8.3 and 7.8.7; the approved OQ3-11 answer).
 *
 * - Every refresh runs inside the exclusive Web Lock `g1crm-refresh`, so two tabs never
 *   present the same refresh cookie (AUTH-06 would treat that as reuse).
 * - The `BroadcastChannel` `g1crm-session` carries only three messages: `signed-in` and
 *   `token` (version, access token, expiry, principal key) and `signed-out` (version).
 *   Nothing else is sent: no name, email, permission, record, CSRF value or URL.
 *
 * The channel is same-origin and in memory: nothing reaches storage. When a browser lacks
 * either API, the tab works alone (refreshes are still single-flight within the tab).
 */

export const SESSION_CHANNEL = 'g1crm-session'
export const REFRESH_LOCK = 'g1crm-refresh'
export const MESSAGE_VERSION = 1

export type SessionMessage =
  | {
      readonly v: typeof MESSAGE_VERSION
      readonly type: 'signed-in' | 'token'
      readonly access_token: string
      /** Epoch milliseconds. */
      readonly expires_at: number
      /** `user:<MeView.id>` (7.8.7). Never taken from the access token. */
      readonly principal: string
    }
  | { readonly v: typeof MESSAGE_VERSION; readonly type: 'signed-out' }

/**
 * - `valid`: a message of this version;
 * - `unknown`: well-formed but of a type or version this tab does not know (for example a
 *   newer SPA during a deployment); treated as a possible session change, never adopted;
 * - `malformed`: ignored.
 */
export type ParsedMessage =
  | { readonly kind: 'valid'; readonly message: SessionMessage }
  | { readonly kind: 'unknown' }
  | { readonly kind: 'malformed' }

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

export function parseSessionMessage(raw: unknown): ParsedMessage {
  if (!isRecord(raw)) return { kind: 'malformed' }
  const { v, type, access_token, expires_at, principal } = raw
  if (typeof type !== 'string' || typeof v !== 'number') return { kind: 'malformed' }
  if (v !== MESSAGE_VERSION) return { kind: 'unknown' }
  if (type === 'signed-out') return { kind: 'valid', message: { v: 1, type: 'signed-out' } }
  if (type !== 'signed-in' && type !== 'token') return { kind: 'unknown' }
  if (
    typeof access_token !== 'string' ||
    access_token.length === 0 ||
    typeof expires_at !== 'number' ||
    !Number.isFinite(expires_at) ||
    typeof principal !== 'string' ||
    !/^user:.+$/.test(principal)
  ) {
    return { kind: 'malformed' }
  }
  return {
    kind: 'valid',
    message: { v: 1, type, access_token, expires_at, principal },
  }
}

export function principalKey(userId: string): string {
  return `user:${userId}`
}

export interface TabSync {
  post(message: SessionMessage): void
  /** Receives every raw message from other tabs. Returns an unsubscribe function. */
  subscribe(handler: (raw: unknown) => void): () => void
  /** Runs `task` while holding the cross-tab refresh lock (or directly without Web Locks). */
  withRefreshLock<T>(task: () => Promise<T>): Promise<T>
}

interface ChannelLike {
  postMessage(message: unknown): void
  addEventListener(type: 'message', listener: (event: MessageEvent) => void): void
  removeEventListener(type: 'message', listener: (event: MessageEvent) => void): void
  unref?: () => void
}

interface LocksLike {
  request<T>(name: string, options: { mode: 'exclusive' }, task: () => Promise<T>): Promise<T>
}

export interface TabSyncEnvironment {
  readonly createChannel?: ((name: string) => ChannelLike) | undefined
  readonly locks?: LocksLike | undefined
}

/** The browser's own APIs, where they exist. */
export function browserTabSyncEnvironment(): TabSyncEnvironment {
  const Channel = globalThis.BroadcastChannel as (new (name: string) => ChannelLike) | undefined
  const locks = (globalThis.navigator as { locks?: LocksLike } | undefined)?.locks
  return {
    createChannel: typeof Channel === 'function' ? (name) => new Channel(name) : undefined,
    locks,
  }
}

export function createTabSync(environment: TabSyncEnvironment = browserTabSyncEnvironment()) {
  let channel: ChannelLike | null = null
  const handlers = new Set<(raw: unknown) => void>()
  const onMessage = (event: MessageEvent) => {
    for (const handler of handlers) handler(event.data)
  }

  /** Opened on first use; a server-side test run never opens it. */
  const open = (): ChannelLike | null => {
    if (channel || !environment.createChannel) return channel
    try {
      channel = environment.createChannel(SESSION_CHANNEL)
      channel.unref?.() // Node (tests): do not keep the process alive.
      channel.addEventListener('message', onMessage)
    } catch {
      channel = null
    }
    return channel
  }

  const sync: TabSync = {
    post(message) {
      try {
        open()?.postMessage(message)
      } catch {
        // Another tab will detect the change at its next refresh (7.8.7 check 2).
      }
    },
    subscribe(handler) {
      open()
      handlers.add(handler)
      return () => {
        handlers.delete(handler)
      }
    },
    withRefreshLock(task) {
      const locks = environment.locks
      return locks ? locks.request(REFRESH_LOCK, { mode: 'exclusive' }, task) : task()
    },
  }
  return sync
}
