function chipColor(value: number): string {
  if (value >= 1000) return 'bg-chip-black border-brass/70'
  if (value >= 500) return 'bg-brass border-ink/50'
  if (value >= 100) return 'bg-chip-blue border-white/35'
  if (value >= 25) return 'bg-chip-green border-white/30'
  return 'bg-chip-red border-white/35'
}

export function ChipStack({
  amount,
  label,
  toss = false,
  compact = false,
}: {
  amount: number
  label?: string
  /** Stronger toss-in when a bet lands. */
  toss?: boolean
  compact?: boolean
}) {
  if (amount <= 0) return null
  const layers = Math.min(6, Math.max(1, Math.ceil(amount / 180)))
  const w = compact ? 'w-6' : 'w-7'
  const h = compact ? 'h-2' : 'h-2.5'

  return (
    <div
      key={amount}
      className={`${toss ? 'animate-chip-toss' : 'animate-chip'} flex flex-col items-center gap-1`}
    >
      <div className={`relative ${compact ? 'h-5 w-7' : 'h-7 w-8'}`}>
        {Array.from({ length: layers }, (_, i) => (
          <div
            key={i}
            className={`chip-disk absolute left-0 right-0 mx-auto ${h} ${w} rounded-full border ${chipColor(amount)}`}
            style={{ bottom: i * (compact ? 2.5 : 3.2) }}
          >
            <div className="absolute inset-x-[18%] top-[35%] h-px rounded-full bg-white/25" />
          </div>
        ))}
      </div>
      <div className="rounded-full border border-ink-line/40 bg-ink/75 px-2 py-0.5 font-mono text-[10px] text-cream tabular-nums backdrop-blur-sm">
        {label ?? amount.toLocaleString()}
      </div>
    </div>
  )
}

export function formatChips(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`
  if (n >= 10_000) return `${(n / 1_000).toFixed(1)}k`
  return n.toLocaleString()
}

/** Tiny disk used for flight FX (no label). */
export function ChipDisk({ amount, className = '' }: { amount: number; className?: string }) {
  return (
    <div
      className={`chip-disk h-2.5 w-7 rounded-full border ${chipColor(amount)} ${className}`}
      aria-hidden
    />
  )
}
