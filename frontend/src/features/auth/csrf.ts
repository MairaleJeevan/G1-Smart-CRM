/**
 * The CSRF token (LLD 3.10.1, D3-11): the API sets the readable cookie `__Host-g1_csrf`;
 * refresh and logout send its value as `X-CSRF-Token` (double submit, bound to the session).
 */
export const CSRF_COOKIE = '__Host-g1_csrf'
export const CSRF_HEADER = 'X-CSRF-Token'

export function readCsrfToken(cookies: string = document.cookie): string | null {
  for (const part of cookies.split(';')) {
    const [name, ...rest] = part.trim().split('=')
    if (name === CSRF_COOKIE) return rest.join('=') || null
  }
  return null
}

export function csrfHeaders(cookies?: string): Record<string, string> {
  const token = readCsrfToken(cookies)
  return token ? { [CSRF_HEADER]: token } : {}
}
