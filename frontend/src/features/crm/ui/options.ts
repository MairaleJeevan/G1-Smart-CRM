/** The part of a query result that a list of choices (picker or filter) depends on. */
export interface OptionsQuery {
  readonly isPending: boolean
  readonly isError: boolean
  readonly refetch: () => unknown
}

/** Describes the empty choice of a select whose options come from `query`. */
export function optionsPlaceholder(
  query: OptionsQuery,
  what: string,
  fallback: string,
  override?: string,
): string {
  if (override !== undefined) return override
  if (query.isPending) return `Loading ${what}…`
  if (query.isError) return `Could not load ${what}`
  return fallback
}

/** Joins `aria-describedby` ids, ignoring missing ones. */
export function describedBy(...ids: readonly (string | undefined)[]): string | undefined {
  return ids.filter(Boolean).join(' ') || undefined
}
