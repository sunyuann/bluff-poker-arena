import { useState, type CSSProperties } from 'react'

const SUIT_GLYPH: Record<string, string> = {
  s: '♠',
  h: '♥',
  d: '♦',
  c: '♣',
}

const SUIT_COLOR: Record<string, string> = {
  s: 'text-ink',
  h: 'text-[#992626]',
  d: 'text-[#21477a]',
  c: 'text-[#18573b]',
}

function parseCard(code: string): { rank: string; suit: string } {
  if (code.length < 2) return { rank: '?', suit: 's' }
  return { rank: code.slice(0, -1).toUpperCase(), suit: code.slice(-1).toLowerCase() }
}

/**
 * A two-sided card that turns over in 3D.
 *
 * A card that mounts face up lands face down and then flips; a card that
 * mounts face down flips whenever its code arrives (a showdown reveal), so
 * keep the same React key across that change.
 */
export function PlayingCard({
  code,
  faceDown = false,
  delayMs = 0,
  small = false,
  board = false,
  dealFrom,
  spotlight = null,
}: {
  code?: string
  faceDown?: boolean
  delayMs?: number
  small?: boolean
  /** Community card: drops in and flips over in place. */
  board?: boolean
  /** Fly in from this offset, in percent of the table (needs a size container). */
  dealFrom?: { x: number; y: number }
  /** Showdown: lift and glow a winning card, or fade one that doesn't play. */
  spotlight?: 'win' | 'dim' | null
}) {
  const size = board
    ? 'h-[2.55rem] w-[1.8rem] text-[10px] sm:h-[3.15rem] sm:w-[2.25rem] sm:text-[10px]'
    : small
      ? 'h-[2.85rem] w-[2rem] text-[10px] sm:h-[3.4rem] sm:w-[2.4rem] sm:text-[10px]'
      : 'h-[4.75rem] w-[3.35rem] sm:h-[5.35rem] sm:w-[3.75rem] text-xs sm:text-sm'
  const up = Boolean(code) && !faceDown
  const [mountedUp] = useState(up)
  const flyIn = dealFrom ? 'animate-deal-fly' : 'animate-deal'
  const turn = mountedUp ? (board ? 'animate-board-reveal' : 'animate-card-reveal') : ''
  const flipDelay = delayMs + (board ? 0 : dealFrom ? 420 : 220)

  const { rank, suit } = parseCard(code ?? '')
  const color = SUIT_COLOR[suit] ?? 'text-ink'
  const glyph = SUIT_GLYPH[suit] ?? '?'

  return (
    <div
      className={`card-spot ${size} ${spotlight === 'win' ? 'is-win' : spotlight === 'dim' ? 'is-dim' : ''}`}
      aria-label={up ? `${rank}${glyph}` : 'Facedown card'}
      role="img"
    >
      <div
        className={`card-3d h-full w-full ${board ? 'animate-deal' : flyIn}`}
        style={
          {
            animationDelay: `${delayMs}ms`,
            '--deal-x': dealFrom?.x ?? 0,
            '--deal-y': dealFrom?.y ?? 0,
          } as CSSProperties
        }
      >
        <div
          className={`card-inner ${turn} ${up ? '' : 'is-down'}`}
          style={turn ? { animationDelay: `${flipDelay}ms` } : undefined}
        >
          <div
            className={`card-side card-face overflow-hidden border border-black/10 bg-gradient-to-b from-[#fffaf2] to-[#ebe4d6] text-ink`}
          >
            {code ? (
              <>
                <div className={`absolute left-1 top-0.5 font-semibold leading-tight ${color}`}>
                  <div>{rank}</div>
                  <div className="-mt-0.5 text-[1em]">{glyph}</div>
                </div>
                <div
                  className={`absolute inset-0 flex items-center justify-center text-2xl ${color}`}
                >
                  {glyph}
                </div>
                <div
                  className={`absolute bottom-0.5 right-1 rotate-180 font-semibold leading-tight ${color}`}
                >
                  <div>{rank}</div>
                  <div className="-mt-0.5 text-[1em]">{glyph}</div>
                </div>
              </>
            ) : null}
            <div className="pointer-events-none absolute inset-0 bg-gradient-to-br from-white/35 via-transparent to-black/[0.04]" />
            <div className="card-shine pointer-events-none absolute inset-0" />
          </div>
          <div className="card-side card-back card-back-side overflow-hidden border border-brass/35 bg-gradient-to-br from-[#1a2438] via-ink to-[#0a101c]">
            <div className="absolute inset-[3px] rounded-[5px] border border-brass/25 bg-[repeating-linear-gradient(135deg,#1b5e4b_0_3px,#134536_3px_6px)]" />
            <div className="absolute inset-[30%] rounded-full border border-brass/30 bg-ink/40" />
            <div className="absolute inset-0 bg-gradient-to-tr from-transparent via-white/[0.05] to-transparent" />
          </div>
        </div>
      </div>
    </div>
  )
}
