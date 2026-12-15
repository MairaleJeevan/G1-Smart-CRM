/** The browser's IANA time zones, with `current` kept even if the list lacks it. */
export function timeZones(current: string): readonly string[] {
  const supported =
    typeof Intl.supportedValuesOf === 'function' ? Intl.supportedValuesOf('timeZone') : []
  const zones = new Set(supported)
  zones.add('UTC')
  if (current) zones.add(current)
  return [...zones].sort()
}

/** The browser's own time zone, the default for a new organization. */
export function browserTimeZone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone
}
