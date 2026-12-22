const SUIT_GLYPH: Record<string, string> = {
  s: '♠',
  h: '♥',
  d: '♦',
  c: '♣',
}

const SUIT_COLOR: Record<string, string> = {
  s: 'text-ink',
  h: 'text-chip-red',
  d: 'text-chip-blue',
  c: 'text-chip-green',
}

function parseCard(code: string): { rank: string; suit: string } {
  if (code.length < 2) return { rank: '?', suit: 's' }
  return { rank: code.slice(0, -1).toUpperCase(), suit: code.slice(-1).toLowerCase() }
}

export function PlayingCard({
  code,
  faceDown = false,
  delayMs = 0,
  small = false,
  board = false,
}: {
  code?: string
  faceDown?: boolean
  delayMs?: number
  small?: boolean
  /** Stronger flip-in for community cards. */
  board?: boolean
}) {
  const size = board
    ? 'h-[2.55rem] w-[1.8rem] text-[9px] sm:h-[3.15rem] sm:w-[2.25rem] sm:text-[10px]'
    : small
      ? 'h-[2.85rem] w-[2rem] text-[9px] sm:h-[3.4rem] sm:w-[2.4rem] sm:text-[10px]'
      : 'h-[4.75rem] w-[3.35rem] sm:h-[5.35rem] sm:w-[3.75rem] text-xs sm:text-sm'
  const motion = board ? 'animate-board-flip' : 'animate-deal'
  const shell = 'card-shell'

  if (faceDown || !code) {
    return (
      <div
        className={`${size} ${motion} ${shell} card-back relative overflow-hidden rounded-[7px] border border-brass/35 bg-gradient-to-br from-[#1a2438] via-ink to-[#0a101c]`}
        style={{ animationDelay: `${delayMs}ms` }}
        aria-label="Facedown card"
      >
        <div className="absolute inset-[3px] rounded-[5px] border border-brass/25 bg-[repeating-linear-gradient(135deg,#1b5e4b_0_3px,#134536_3px_6px)]" />
        <div className="absolute inset-0 bg-gradient-to-tr from-transparent via-white/[0.04] to-transparent" />
      </div>
    )
  }

  const { rank, suit } = parseCard(code)
  const color = SUIT_COLOR[suit] ?? 'text-ink'
  const glyph = SUIT_GLYPH[suit] ?? '?'

  return (
    <div
      className={`${size} ${motion} ${shell} card-face relative overflow-hidden rounded-[7px] border border-black/10 bg-gradient-to-b from-[#fffaf2] to-[#ebe4d6] text-ink`}
      style={{ animationDelay: `${delayMs}ms`, transformStyle: 'preserve-3d' }}
      aria-label={`${rank}${glyph}`}
    >
      <div className={`absolute left-1 top-0.5 font-semibold leading-tight ${color}`}>
        <div>{rank}</div>
        <div className="-mt-0.5 text-[0.95em]">{glyph}</div>
      </div>
      <div className={`absolute inset-0 flex items-center justify-center text-2xl ${color}`}>
        {glyph}
      </div>
      <div
        className={`absolute bottom-0.5 right-1 rotate-180 font-semibold leading-tight ${color}`}
      >
        <div>{rank}</div>
        <div className="-mt-0.5 text-[0.95em]">{glyph}</div>
      </div>
      <div className="pointer-events-none absolute inset-0 bg-gradient-to-br from-white/35 via-transparent to-black/[0.04]" />
    </div>
  )
}
