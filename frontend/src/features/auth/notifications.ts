/** The notifications API (LLD 3.8.14) as query hooks. Session mode only. */
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { useAuth } from './auth-context'

const KEY = ['notifications'] as const
const UNREAD_REFRESH_MS = 60_000

export function useUnreadCount() {
  const { api } = useAuth()
  return useQuery({
    queryKey: [...KEY, 'unread-count'],
    queryFn: () => api.unreadCount(),
    refetchInterval: UNREAD_REFRESH_MS,
  })
}

export function useNotifications(
  params: { readonly unreadOnly: boolean; readonly page: number },
  enabled = true,
) {
  const { api } = useAuth()
  return useQuery({
    queryKey: [...KEY, 'list', params],
    queryFn: () => api.notifications(params),
    placeholderData: keepPreviousData,
    enabled,
  })
}

/** The list and the count are reloaded whether or not the call worked. */
function useNotificationWrite<Input>(mutationFn: (input: Input) => Promise<void>) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn,
    onSettled: () => queryClient.invalidateQueries({ queryKey: KEY }),
  })
}

export function useMarkRead() {
  const { api } = useAuth()
  return useNotificationWrite((id: string) => api.markRead(id))
}

export function useMarkAllRead() {
  const { api } = useAuth()
  return useNotificationWrite<undefined>(() => api.markAllRead())
}
