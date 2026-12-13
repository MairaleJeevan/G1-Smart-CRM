import type { LeadStatus } from '../../api/schemas'

/** Allowed status changes (LEAD-07). Converted is reached only through conversion. */
export const LEAD_TRANSITIONS: Readonly<Record<LeadStatus, readonly LeadStatus[]>> = {
  new: ['contacted', 'unqualified', 'lost'],
  contacted: ['qualified', 'unqualified', 'lost'],
  qualified: ['contacted', 'unqualified', 'lost'],
  unqualified: ['contacted'],
  lost: ['contacted'],
  converted: [],
}
