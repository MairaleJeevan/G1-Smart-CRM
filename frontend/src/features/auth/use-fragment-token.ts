import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'

import { tokenFromFragment } from './api'

/**
 * Reads `#token=…` once and removes the fragment from the address bar (LLD 7.8.5, D7-11),
 * so the token stays only in memory until the page posts it. `null` when it is missing or
 * not a 43-character base64url value.
 */
export function useFragmentToken(): string | null {
  const { hash, pathname, search } = useLocation()
  const navigate = useNavigate()
  const [token] = useState(() => tokenFromFragment(hash))
  useEffect(() => {
    if (hash) void navigate({ pathname, search, hash: '' }, { replace: true })
  }, [hash, pathname, search, navigate])
  return token
}
