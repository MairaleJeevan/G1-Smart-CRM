/** The notification type as words; the LLD 2.3.8 codes are shown, never reworded. */
export function typeLabel(type: string): string {
  const words = type.replaceAll('_', ' ').replaceAll('.', ' ')
  return words.charAt(0).toUpperCase() + words.slice(1)
}
