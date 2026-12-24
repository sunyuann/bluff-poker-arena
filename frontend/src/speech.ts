/** How long a line of table talk stays up: long enough to read, never so long it piles up. */
export function speechMs(text: string): number {
  const words = text.split(/\s+/).filter(Boolean).length
  return Math.min(5200, Math.max(2600, 1700 + words * 300))
}
