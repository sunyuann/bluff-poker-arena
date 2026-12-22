/** Floating action label so spectators catch the move without reading the rail. */
export function ActionCallout({
  label,
  bluff = false,
  side = 'right',
}: {
  label: string
  bluff?: boolean
  side?: 'left' | 'right'
}) {
  const kind = label.split(' ')[0]?.toLowerCase() ?? ''
  const tone = bluff
    ? 'border-danger bg-danger text-cream shadow-[0_0_18px_rgba(196,92,92,0.45)]'
    : kind === 'fold'
      ? 'border-danger/60 bg-danger/90 text-cream'
      : kind === 'raise' || kind === 'bet'
        ? 'border-brass bg-brass text-ink'
        : kind === 'call'
          ? 'border-chip-blue/70 bg-chip-blue text-cream'
          : kind === 'check'
            ? 'border-ink-line bg-ink-soft text-cream'
            : 'border-brass/50 bg-ink/90 text-cream'

  const short = bluff
    ? 'BLUFF'
    : kind === 'raise' || kind === 'bet'
      ? label.toUpperCase()
      : kind === 'fold'
        ? 'FOLD'
        : kind === 'call'
          ? 'CALL'
          : kind === 'check'
            ? 'CHECK'
            : label.toUpperCase()

  return (
    <div
      className={`pointer-events-none absolute top-1/2 z-40 -translate-y-1/2 ${
        side === 'right' ? 'left-full ml-2' : 'right-full mr-2'
      }`}
    >
      <div
        className={`animate-action-callout whitespace-nowrap rounded-full border px-2.5 py-1 text-[10px] font-extrabold tracking-[0.08em] shadow-[0_8px_20px_rgba(0,0,0,0.45)] sm:text-[11px] ${tone}`}
      >
        {short}
      </div>
    </div>
  )
}
