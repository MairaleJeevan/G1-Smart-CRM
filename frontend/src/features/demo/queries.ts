import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { demoApi, type LeadListParams } from './api'

export const demoKeys = {
  all: ['demo'] as const,
  info: () => [...demoKeys.all, 'info'] as const,
  dashboard: () => [...demoKeys.all, 'dashboard'] as const,
  leads: (params: LeadListParams) => [...demoKeys.all, 'leads', params] as const,
  lead: (leadId: string) => [...demoKeys.all, 'lead', leadId] as const,
}

export function useDemoInfo() {
  return useQuery({
    queryKey: demoKeys.info(),
    queryFn: ({ signal }) => demoApi.info(signal),
  })
}

export function useDashboardCounts() {
  return useQuery({
    queryKey: demoKeys.dashboard(),
    queryFn: ({ signal }) => demoApi.dashboard(signal),
  })
}

export function useLeads(params: LeadListParams) {
  return useQuery({
    queryKey: demoKeys.leads(params),
    queryFn: ({ signal }) => demoApi.leads(params, signal),
    // Keep the current page on screen while the next page or filter loads.
    placeholderData: keepPreviousData,
  })
}

export function useLead(leadId: string) {
  return useQuery({
    queryKey: demoKeys.lead(leadId),
    queryFn: ({ signal }) => demoApi.lead(leadId, signal),
  })
}
