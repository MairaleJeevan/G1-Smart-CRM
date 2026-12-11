/**
 * Transport-level shapes of the G1 Smart CRM API (LLD Section 3, approved).
 *
 * Only the cross-cutting contract lives here: the success envelope (LLD 3.3.2),
 * shared shapes (3.3.4) and the ERR-01 error body (3.4). Endpoint request and
 * response schemas are added per feature, copied from the LLD 3.8 catalogue, never
 * invented. Clients must ignore unknown response fields (LLD 3.2), so the object
 * schemas below are deliberately not strict.
 */
import { z } from 'zod'

/** Base path of every API call. Same origin as the SPA (LLD 3.2, 3.10.2, D3-40). */
export const API_BASE_PATH = '/api/v1'

/** `meta` of a paged list (LLD 3.3.4, 3.6). */
export const pageMetaSchema = z.object({
  page: z.number().int().min(1),
  page_size: z.number().int().min(1).max(100),
  total_items: z.number().int().min(0),
  total_pages: z.number().int().min(0),
})
export type PageMeta = z.infer<typeof pageMetaSchema>

/** A non-blocking warning, for example `possible_duplicate` (LLD 3.3.4). */
export const apiWarningSchema = z.object({
  code: z.string().min(1),
  message: z.string(),
  details: z.unknown().optional(),
})
export type ApiWarning = z.infer<typeof apiWarningSchema>

/**
 * The success envelope: `data` always, `meta` on paged lists, `warnings` always.
 * `data` is checked separately against the endpoint's own schema.
 */
export const successEnvelopeSchema = z
  .object({
    data: z.unknown(),
    meta: pageMetaSchema.optional(),
    warnings: z.array(apiWarningSchema),
  })
  .refine((envelope) => envelope.data !== undefined, { error: '`data` is required' })

/** One problem with one input field (ERR-01 `details[]`). */
export const errorDetailSchema = z.object({
  field: z.string(),
  code: z.string().min(1),
  message: z.string(),
})
export type ErrorDetail = z.infer<typeof errorDetailSchema>

/** The ERR-01 error body (LLD 3.4). */
export const errorBodySchema = z.object({
  error: z.object({
    code: z.string().min(1),
    message: z.string(),
    details: z.array(errorDetailSchema).default([]),
    reference_id: z.string().min(1),
  }),
})
