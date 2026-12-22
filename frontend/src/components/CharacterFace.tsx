import { useId, type CSSProperties, type ReactNode } from 'react'
import type { AnimalKind } from '../characters'
import type { SeatMood } from '../types'

const INK = '#0b1220'
const CREAM = '#f3efe6'
const MIRROR = 'matrix(-1 0 0 1 64 0)'

/** Lighten (amt > 0) or darken (amt < 0) a #rrggbb colour. */
function mix(hex: string, amt: number): string {
  const n = parseInt(hex.slice(1), 16)
  const target = amt > 0 ? 255 : 0
  const p = Math.abs(amt)
  const ch = (shift: number) => {
    const c = (n >> shift) & 255
    return Math.round(c + (target - c) * p)
      .toString(16)
      .padStart(2, '0')
  }
  return `#${ch(16)}${ch(8)}${ch(0)}`
}

/** Illustrated animal avatar. Mood changes the eyes, brows and mouth so the table stays readable. */
export function CharacterFace({
  mood,
  accent,
  animal,
  initial,
  size = 44,
  badge = true,
}: {
  mood: SeatMood
  accent: string
  animal: AnimalKind
  initial: string
  size?: number
  badge?: boolean
}) {
  const rawId = useId()
  const uid = rawId.replace(/[^a-zA-Z0-9]/g, '')
  // Stagger blinks and breathing per face so a table never blinks in unison.
  const blinkDelay = -(Array.from(rawId).reduce((h, ch) => h * 31 + ch.charCodeAt(0), 7) % 50) / 10
  const anim =
    mood === 'mad'
      ? 'animate-face-shake'
      : mood === 'happy'
        ? 'animate-face-bounce'
        : mood === 'thinking'
          ? 'animate-face-think'
          : ''

  return (
    <div className={`relative ${anim}`} style={{ width: size, height: size }}>
      <svg
        viewBox="0 0 64 64"
        width={size}
        height={size}
        aria-hidden
        className="face-svg drop-shadow-md"
        style={{ '--blink-delay': `${blinkDelay}s`, '--breathe-delay': `${blinkDelay / 2}s` } as CSSProperties}
      >
        <defs>
          <radialGradient id={`${uid}bg`} cx="0.5" cy="0.35" r="0.8">
            <stop offset="0" stopColor={mix(accent, -0.5)} />
            <stop offset="1" stopColor={mix(accent, -0.82)} />
          </radialGradient>
          <clipPath id={`${uid}clip`}>
            <circle cx="32" cy="32" r="31" />
          </clipPath>
        </defs>
        <circle cx="32" cy="32" r="31" fill={`url(#${uid}bg)`} />
        <g clipPath={`url(#${uid}clip)`}>
          <AnimalBody animal={animal} accent={accent} mood={mood} uid={uid} />
        </g>
        <circle
          cx="32"
          cy="32"
          r="30.4"
          fill="none"
          stroke={accent}
          strokeOpacity="0.7"
          strokeWidth="1.6"
        />
        <path
          d="M12 18 A24 24 0 0 1 36 8"
          fill="none"
          stroke="#fff"
          strokeOpacity="0.16"
          strokeWidth="2"
          strokeLinecap="round"
        />
      </svg>
      {badge ? (
        <span className="pointer-events-none absolute -bottom-0.5 -right-0.5 flex h-4 w-4 items-center justify-center rounded-full bg-ink text-[8px] font-bold text-cream ring-1 ring-cream/20">
          {initial.slice(0, 1).toUpperCase()}
        </span>
      ) : null}
    </div>
  )
}

function Grad({ id, color }: { id: string; color: string }) {
  return (
    <radialGradient id={id} cx="0.4" cy="0.3" r="0.85">
      <stop offset="0" stopColor={mix(color, 0.3)} />
      <stop offset="0.55" stopColor={color} />
      <stop offset="1" stopColor={mix(color, -0.32)} />
    </radialGradient>
  )
}

function Mirrored({ children }: { children: ReactNode }) {
  return (
    <>
      {children}
      <g transform={MIRROR}>{children}</g>
    </>
  )
}

function AnimalBody({
  animal,
  accent,
  mood,
  uid,
}: {
  animal: AnimalKind
  accent: string
  mood: SeatMood
  uid: string
}) {
  const head = `url(#${uid}h)`
  const lo = mix(accent, -0.3)
  const dk = mix(accent, -0.55)
  const hi = mix(accent, 0.3)

  switch (animal) {
    case 'bull':
      return (
        <>
          <defs>
            <Grad id={`${uid}h`} color={accent} />
          </defs>
          <Mirrored>
            <path
              d="M20 27 C7 27 5 17 10 11 C13 18 19 20 26 21 Z"
              fill="#f0e7cf"
              stroke="#b6a574"
              strokeWidth="0.8"
            />
            <ellipse cx="13" cy="31" rx="6" ry="3.2" transform="rotate(-22 13 31)" fill={lo} />
            <ellipse cx="13.6" cy="31" rx="3.3" ry="1.7" transform="rotate(-22 13.6 31)" fill="#e9a3a3" />
          </Mirrored>
          <ellipse cx="32" cy="37" rx="18" ry="18" fill={head} stroke={dk} strokeWidth="1" />
          <path d="M27 22 Q32 17 37 22 Q32 25.5 27 22 Z" fill={dk} opacity="0.55" />
          <ellipse cx="32" cy="47" rx="12" ry="9" fill="#f0c6b8" stroke="#c98f80" strokeWidth="0.8" />
          <ellipse cx="27.8" cy="45" rx="1.7" ry="2.3" fill="#8a4f4a" />
          <ellipse cx="36.2" cy="45" rx="1.7" ry="2.3" fill="#8a4f4a" />
          <Eye cx={23.5} cy={33} r={2.7} mood={mood} />
          <Eye cx={40.5} cy={33} r={2.7} mood={mood} />
          <Brows lx={23.5} rx={40.5} y={33} r={2.7} mood={mood} stern={1.8} width={2.4} />
          <Mouth x={32} y={50.5} mood={mood} scale={0.85} />
          <circle cx="32" cy="53.4" r="2.5" fill="none" stroke="#e0c37a" strokeWidth="1.5" />
          <Blush mood={mood} y={42} x1={17} x2={47} />
        </>
      )
    case 'owl':
      return (
        <>
          <defs>
            <Grad id={`${uid}h`} color={accent} />
          </defs>
          <Mirrored>
            <path d="M16 24 L11 9 L26 17 Z" fill={lo} stroke={dk} strokeWidth="0.8" strokeLinejoin="round" />
          </Mirrored>
          <ellipse cx="32" cy="36" rx="22" ry="21" fill={head} stroke={dk} strokeWidth="1" />
          <path d="M27 54 Q32 58 37 54 M26 49 Q32 54 38 49" stroke={hi} strokeWidth="1.1" fill="none" opacity="0.5" strokeLinecap="round" />
          <circle cx="23.5" cy="33" r="10.5" fill={CREAM} stroke={dk} strokeWidth="0.9" />
          <circle cx="40.5" cy="33" r="10.5" fill={CREAM} stroke={dk} strokeWidth="0.9" />
          {mood === 'happy' ? (
            <>
              <Eye cx={23.5} cy={34} r={4.2} mood={mood} />
              <Eye cx={40.5} cy={34} r={4.2} mood={mood} />
            </>
          ) : (
            <>
              <OwlEye cx={23.5} cy={33} mood={mood} />
              <OwlEye cx={40.5} cy={33} mood={mood} />
            </>
          )}
          <Brows lx={23.5} rx={40.5} y={32} r={7} mood={mood} width={2.6} color={dk} />
          <path
            d="M29.3 37 Q32 34.6 34.7 37 L32 46 Z"
            fill="#e6bf55"
            stroke="#a8862f"
            strokeWidth="0.7"
            strokeLinejoin="round"
          />
          <Blush mood={mood} y={42} x1={15} x2={49} />
        </>
      )
    case 'cat':
      return (
        <>
          <defs>
            <Grad id={`${uid}h`} color={accent} />
          </defs>
          <Mirrored>
            <path d="M13 30 L11 8 L29 20 Z" fill={`url(#${uid}h)`} stroke={dk} strokeWidth="0.9" strokeLinejoin="round" />
            <path d="M16 26 L15 14 L25 20 Z" fill="#f0a9b4" />
          </Mirrored>
          <ellipse cx="32" cy="38" rx="21" ry="17" fill={head} stroke={dk} strokeWidth="1" />
          <path d="M32 22 L32 28 M26.5 23 L27.7 27.5 M37.5 23 L36.3 27.5" stroke={dk} strokeWidth="1.7" strokeLinecap="round" opacity="0.5" />
          <ellipse cx="26.5" cy="46" rx="7.5" ry="5.5" fill="#f6efe2" opacity="0.92" />
          <ellipse cx="37.5" cy="46" rx="7.5" ry="5.5" fill="#f6efe2" opacity="0.92" />
          <Mirrored>
            <path d="M8 41 L19 42.5 M8.5 46 L19 45 M10 50 L19.5 47.5" stroke={CREAM} strokeWidth="0.8" opacity="0.65" strokeLinecap="round" />
          </Mirrored>
          <CatEye cx={23} cy={36} mood={mood} />
          <CatEye cx={41} cy={36} mood={mood} />
          <Brows lx={23} rx={41} y={36} r={4} mood={mood} />
          <path d="M29.6 41.4 L34.4 41.4 L32 44.2 Z" fill="#e58b9c" stroke="#b9627a" strokeWidth="0.5" strokeLinejoin="round" />
          <Mouth x={32} y={45} mood={mood} cat />
          <Blush mood={mood} y={43} x1={16} x2={48} />
        </>
      )
    case 'fox':
      return (
        <>
          <defs>
            <Grad id={`${uid}h`} color={accent} />
          </defs>
          <Mirrored>
            <path d="M13 32 L11 9 L29 22 Z" fill={`url(#${uid}h)`} stroke={dk} strokeWidth="0.9" strokeLinejoin="round" />
            <path d="M15.5 27 L14.5 15.5 L24 22 Z" fill="#2a1a14" />
          </Mirrored>
          <path
            d="M32 57 C26 57 14 47 10 37 C8 30 12 25 20 25 C26 25 28 26.5 32 26.5 C36 26.5 38 25 44 25 C52 25 56 30 54 37 C50 47 38 57 32 57 Z"
            fill={head}
            stroke={dk}
            strokeWidth="1"
          />
          <path
            d="M10.5 38 C16 44 24 41 32 49 C40 41 48 44 53.5 38 C50 48 40 57 32 57 C24 57 14 48 10.5 38 Z"
            fill="#f8f0e0"
          />
          <Eye cx={23} cy={35} r={2.6} mood={mood} tilt={-10} />
          <Eye cx={41} cy={35} r={2.6} mood={mood} tilt={10} />
          <Brows lx={23} rx={41} y={35} r={2.6} mood={mood} width={1.8} />
          <ellipse cx="32" cy="50" rx="3.2" ry="2.3" fill="#1b1210" />
          <ellipse cx="31" cy="49.2" rx="1" ry="0.6" fill="#fff" opacity="0.5" />
          <Mouth x={32} y={52.4} mood={mood} scale={0.8} />
          <Blush mood={mood} y={44} x1={17} x2={47} />
        </>
      )
    case 'beaver':
      return (
        <>
          <defs>
            <Grad id={`${uid}h`} color={accent} />
          </defs>
          <Mirrored>
            <circle cx="16" cy="19" r="6" fill={lo} stroke={dk} strokeWidth="0.8" />
            <circle cx="16" cy="19" r="3" fill="#3a2418" />
          </Mirrored>
          <ellipse cx="32" cy="37" rx="20" ry="19" fill={head} stroke={dk} strokeWidth="1" />
          <ellipse cx="32" cy="46" rx="12.5" ry="9.5" fill="#ecd2a8" stroke="#bf9f70" strokeWidth="0.7" />
          <ellipse cx="32" cy="40.5" rx="4.4" ry="3" fill="#3b2418" />
          <ellipse cx="30.8" cy="39.6" rx="1.2" ry="0.7" fill="#fff" opacity="0.45" />
          <rect x="27.9" y="45.3" width="3.9" height="8" rx="1.4" fill="#fbf7ea" stroke="#cdbf9a" strokeWidth="0.7" />
          <rect x="32.2" y="45.3" width="3.9" height="8" rx="1.4" fill="#fbf7ea" stroke="#cdbf9a" strokeWidth="0.7" />
          <path d="M32 42.5 L32 46" stroke="#3b2418" strokeWidth="1" />
          <g fill="#7a5a3a" opacity="0.7">
            <circle cx="24.5" cy="44" r="0.7" />
            <circle cx="23.6" cy="46.2" r="0.7" />
            <circle cx="25.2" cy="48" r="0.7" />
            <circle cx="39.5" cy="44" r="0.7" />
            <circle cx="40.4" cy="46.2" r="0.7" />
            <circle cx="38.8" cy="48" r="0.7" />
          </g>
          <Eye cx={23} cy={32} r={2.8} mood={mood} />
          <Eye cx={41} cy={32} r={2.8} mood={mood} />
          <Brows lx={23} rx={41} y={32} r={2.8} mood={mood} />
          <Blush mood={mood} y={40} x1={15} x2={49} />
        </>
      )
    case 'eagle':
      return (
        <>
          <defs>
            <Grad id={`${uid}h`} color="#f4efe2" />
            <Grad id={`${uid}c`} color={accent} />
          </defs>
          <path
            d="M10 42 C16 58 48 58 54 42 L56 60 L8 60 Z"
            fill={`url(#${uid}c)`}
            stroke={dk}
            strokeWidth="0.9"
          />
          <path d="M16 52 Q22 56 28 53 M36 53 Q42 56 48 52" stroke={dk} strokeWidth="1" fill="none" opacity="0.45" strokeLinecap="round" />
          <ellipse cx="32" cy="32" rx="19" ry="20" fill={head} stroke="#bdb39b" strokeWidth="1" />
          <path d="M20 21 Q23 17 26 21 M38 21 Q41 17 44 21" stroke="#d6ccb2" strokeWidth="1.1" fill="none" strokeLinecap="round" />
          <path
            d="M24 33 Q32 29 40 33 Q42 44 33.4 55 Q33.4 47.5 30 44.5 Q25 41 24 33 Z"
            fill="#eec45d"
            stroke="#a8862f"
            strokeWidth="0.8"
            strokeLinejoin="round"
          />
          <circle cx="28.4" cy="36" r="0.9" fill="#8a6a1c" />
          <circle cx="35.6" cy="36" r="0.9" fill="#8a6a1c" />
          <path d="M30 45.5 Q33 47.5 36 45" stroke="#8a6a1c" strokeWidth="0.9" fill="none" strokeLinecap="round" />
          <EagleEye cx={21.5} cy={29.5} mood={mood} />
          <EagleEye cx={42.5} cy={29.5} mood={mood} />
          <Brows lx={21.5} rx={42.5} y={29.5} r={3.4} mood={mood} stern={2.6} width={2.6} color="#5b6578" />
          <Blush mood={mood} y={38} x1={14} x2={50} />
        </>
      )
    case 'raccoon':
      return (
        <>
          <defs>
            <Grad id={`${uid}h`} color={accent} />
          </defs>
          <Mirrored>
            <circle cx="15" cy="20" r="6.5" fill={lo} stroke={dk} strokeWidth="0.8" />
            <circle cx="15" cy="20" r="3.3" fill="#2a2f3a" />
          </Mirrored>
          <ellipse cx="32" cy="37" rx="22" ry="18" fill={head} stroke={dk} strokeWidth="1" />
          <path d="M32 19 Q36.5 27 34.5 34 L29.5 34 Q27.5 27 32 19 Z" fill="#2a2f3a" opacity="0.85" />
          <path
            d="M8.5 35 Q16 25 27 30.5 Q32 33 37 30.5 Q48 25 55.5 35 Q52 45 41 42 Q34 39.5 32 39.5 Q30 39.5 23 42 Q12 45 8.5 35 Z"
            fill="#262b36"
          />
          <Mirrored>
            <ellipse cx="22" cy="25.5" rx="4" ry="1.9" transform="rotate(-14 22 25.5)" fill={CREAM} opacity="0.9" />
          </Mirrored>
          <ellipse cx="32" cy="47" rx="10.5" ry="7.8" fill="#efe9dc" stroke="#bdb39b" strokeWidth="0.7" />
          <ellipse cx="32" cy="43.2" rx="3.8" ry="2.5" fill="#1b1b22" />
          <ellipse cx="30.9" cy="42.5" rx="1.1" ry="0.6" fill="#fff" opacity="0.45" />
          <Eye cx={23.5} cy={34.5} r={3} mood={mood} light />
          <Eye cx={40.5} cy={34.5} r={3} mood={mood} light />
          <Brows lx={23.5} rx={40.5} y={34.5} r={3} mood={mood} color={CREAM} width={1.8} />
          <Mouth x={32} y={48.6} mood={mood} scale={0.8} />
          <Blush mood={mood} y={44} x1={16} x2={48} />
        </>
      )
    case 'dog':
      return (
        <>
          <defs>
            <Grad id={`${uid}h`} color={accent} />
          </defs>
          <Mirrored>
            <ellipse cx="13" cy="33" rx="7" ry="12" transform="rotate(14 13 33)" fill={lo} stroke={dk} strokeWidth="0.9" />
          </Mirrored>
          <ellipse cx="32" cy="36" rx="19" ry="18" fill={head} stroke={dk} strokeWidth="1" />
          <path d="M32 20 Q35 25 32 30 Q29 25 32 20 Z" fill="#f5e3bd" opacity="0.8" />
          <ellipse cx="32" cy="46" rx="11" ry="8.5" fill="#f5e3bd" stroke="#cfb88a" strokeWidth="0.7" />
          <ellipse cx="32" cy="41.2" rx="4.4" ry="3.1" fill="#1c1410" />
          <ellipse cx="30.8" cy="40.4" rx="1.3" ry="0.7" fill="#fff" opacity="0.45" />
          <path d="M32 44 L32 47" stroke="#1c1410" strokeWidth="1" />
          <Mouth x={32} y={47} mood={mood} cat />
          {mood === 'happy' ? (
            <path d="M29.6 49.6 Q32 56 34.4 49.6 Z" fill="#ef8f9a" stroke="#c9606e" strokeWidth="0.6" />
          ) : null}
          <circle cx="23.5" cy="27.6" r="1.5" fill={dk} opacity="0.4" />
          <circle cx="40.5" cy="27.6" r="1.5" fill={dk} opacity="0.4" />
          <Eye cx={23.5} cy={33} r={2.8} mood={mood} />
          <Eye cx={40.5} cy={33} r={2.8} mood={mood} />
          <Brows lx={23.5} rx={40.5} y={33} r={2.8} mood={mood} />
          <Blush mood={mood} y={42} x1={16} x2={48} />
        </>
      )
    default:
      return (
        <>
          <circle cx="32" cy="32" r="22" fill={mix(accent, -0.15)} stroke={dk} strokeWidth="1" />
          <text
            x="32"
            y="41"
            textAnchor="middle"
            fontSize="26"
            fontWeight="700"
            fill={CREAM}
            fontFamily="system-ui, sans-serif"
          >
            ?
          </text>
        </>
      )
  }
}

/** Glossy eye. Happy turns into a joyful arc, smug into a heavy-lidded squint. */
function Eye({
  cx,
  cy,
  r,
  mood,
  light = false,
  tilt = 0,
}: {
  cx: number
  cy: number
  r: number
  mood: SeatMood
  light?: boolean
  tilt?: number
}) {
  if (mood === 'happy') {
    return (
      <path
        d={`M${cx - r * 1.05} ${cy + r * 0.45} Q${cx} ${cy - r * 1.5} ${cx + r * 1.05} ${cy + r * 0.45}`}
        stroke={light ? CREAM : INK}
        strokeWidth="1.9"
        fill="none"
        strokeLinecap="round"
      />
    )
  }
  const ry = mood === 'smug' ? r * 0.62 : mood === 'mad' ? r * 0.92 : r * 1.12
  const y = mood === 'smug' ? cy + r * 0.3 : cy
  return (
    <g transform={tilt ? `rotate(${tilt} ${cx} ${cy})` : undefined}>
      <g className="face-eye">
      {light ? <ellipse cx={cx} cy={y} rx={r + 0.5} ry={ry + 0.5} fill={CREAM} /> : null}
      <ellipse cx={cx} cy={y} rx={light ? r * 0.66 : r} ry={light ? ry * 0.8 : ry} fill={INK} />
      <circle cx={cx + r * 0.32} cy={y - r * 0.38} r={r * 0.34} fill="#fff" opacity="0.95" />
      <circle cx={cx - r * 0.32} cy={y + r * 0.38} r={r * 0.14} fill="#fff" opacity="0.6" />
      {mood === 'smug' ? (
        <path
          d={`M${cx - r - 0.6} ${y - ry * 0.55} L${cx + r + 0.6} ${y - ry * 0.55}`}
          stroke={INK}
          strokeWidth="1.3"
          strokeLinecap="round"
        />
      ) : null}
      </g>
    </g>
  )
}

function OwlEye({ cx, cy, mood }: { cx: number; cy: number; mood: SeatMood }) {
  const pupil = mood === 'mad' ? 2.5 : mood === 'sad' ? 3.8 : 3.2
  return (
    <g className="face-eye">
      <circle cx={cx} cy={cy} r="6.3" fill="#e4b947" stroke="#a8862f" strokeWidth="0.7" />
      <circle cx={cx} cy={cy} r={pupil} fill={INK} />
      <circle cx={cx + 1.7} cy={cy - 1.8} r="1.4" fill="#fff" opacity="0.95" />
      <circle cx={cx - 1.5} cy={cy + 1.7} r="0.6" fill="#fff" opacity="0.6" />
    </g>
  )
}

function CatEye({ cx, cy, mood }: { cx: number; cy: number; mood: SeatMood }) {
  if (mood === 'happy') return <Eye cx={cx} cy={cy} r={3.6} mood={mood} />
  const ry = mood === 'smug' ? 2.3 : 3.7
  return (
    <g className="face-eye">
      <ellipse cx={cx} cy={cy + (mood === 'smug' ? 0.8 : 0)} rx="4.6" ry={ry} fill="#e5c24f" stroke="#9c7f26" strokeWidth="0.7" />
      <ellipse cx={cx} cy={cy + (mood === 'smug' ? 0.8 : 0)} rx={mood === 'mad' ? 0.9 : 1.4} ry={ry - 0.3} fill={INK} />
      <circle cx={cx + 1.5} cy={cy - 1.4} r="1" fill="#fff" opacity="0.9" />
    </g>
  )
}

function EagleEye({ cx, cy, mood }: { cx: number; cy: number; mood: SeatMood }) {
  if (mood === 'happy') return <Eye cx={cx} cy={cy} r={3} mood={mood} />
  return (
    <g className="face-eye">
      <circle cx={cx} cy={cy} r="3.6" fill="#efc23f" stroke="#a8862f" strokeWidth="0.6" />
      <circle cx={cx} cy={cy} r="1.9" fill={INK} />
      <circle cx={cx + 0.9} cy={cy - 0.9} r="0.7" fill="#fff" opacity="0.9" />
    </g>
  )
}

/** Brows only show when the mood needs them (or for animals with a permanent stern ridge). */
function Brows({
  lx,
  rx,
  y,
  r,
  mood,
  stern = 0,
  color = INK,
  width = 1.7,
}: {
  lx: number
  rx: number
  y: number
  r: number
  mood: SeatMood
  stern?: number
  color?: string
  width?: number
}) {
  const tilt = mood === 'mad' ? 3.4 : mood === 'sad' ? -3 : mood === 'happy' ? stern * 0.2 : stern
  const raiseR = mood === 'thinking' ? -2.6 : mood === 'smug' ? -1.8 : 0
  const lowerL = mood === 'smug' ? 0.9 : 0
  if (tilt === 0 && raiseR === 0 && lowerL === 0) return null
  const by = y - r * 1.1 - 2.4

  const brow = (cx: number, side: -1 | 1, raise: number) => {
    const reach = r + 1.9
    const ox = cx + side * reach
    const ix = cx - side * reach
    const oy = by - tilt / 2 + raise
    const iy = by + tilt / 2 + raise
    return `M${ox} ${oy} Q${(ox + ix) / 2} ${(oy + iy) / 2 - 1} ${ix} ${iy}`
  }
  return (
    <>
      <path d={brow(lx, -1, lowerL)} stroke={color} strokeWidth={width} fill="none" strokeLinecap="round" />
      <path d={brow(rx, 1, raiseR)} stroke={color} strokeWidth={width} fill="none" strokeLinecap="round" />
    </>
  )
}

function Mouth({
  x,
  y,
  mood,
  scale = 1,
  cat = false,
}: {
  x: number
  y: number
  mood: SeatMood
  scale?: number
  cat?: boolean
}) {
  let d: string
  let fill = 'none'
  if (mood === 'happy') {
    d = 'M-5 -1 Q0 7.5 5 -1 Z'
    fill = INK
  } else if (mood === 'mad' || mood === 'sad') {
    d = 'M-4 2.2 Q0 -2 4 2.2'
  } else if (mood === 'smug') {
    d = 'M-4 0.5 Q1 3.5 5 -1.6'
  } else if (mood === 'thinking') {
    d = 'M-3 1 L3 1'
  } else {
    d = cat ? 'M-4.5 0 Q-2.2 3 0 0 Q2.2 3 4.5 0' : 'M-3.6 0 Q0 2.6 3.6 0'
  }
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`}>
      <path d={d} stroke={INK} strokeWidth="1.5" fill={fill} strokeLinecap="round" strokeLinejoin="round" />
      {mood === 'happy' ? <ellipse cx="0" cy="3.4" rx="2.4" ry="1.3" fill="#ef7f8e" /> : null}
    </g>
  )
}

function Blush({ mood, y, x1, x2 }: { mood: SeatMood; y: number; x1: number; x2: number }) {
  if (mood !== 'happy') return null
  return (
    <>
      <ellipse cx={x1} cy={y} rx="3.6" ry="2.1" fill="#ff8fa3" opacity="0.38" />
      <ellipse cx={x2} cy={y} rx="3.6" ry="2.1" fill="#ff8fa3" opacity="0.38" />
    </>
  )
}

export const MOOD_LABEL: Record<SeatMood, string> = {
  calm: 'calm',
  happy: 'thrilled',
  mad: 'on tilt',
  smug: 'feeling it',
  sad: 'salty',
  thinking: 'deciding',
}
