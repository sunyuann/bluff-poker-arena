import { useLayoutEffect, useRef, useState } from 'react'
import { profileForName } from '../characters'
import type { EquitySnapshot } from '../types'

type Pt = { x: number; y: number }

/**
 * Monotone cubic segments (Fritsch–Carlson): smooth like a spline, but never
 * overshoots, so a line can't bulge above 100% or dip below 0%.
 * Returns one "C ..." command per gap between consecutive points.
 */
function monotoneSegments(p: Pt[]): string[] {
  const n = p.length
  if (n < 2) return []
  const dx: number[] = []
  const m: number[] = []
  for (let i = 0; i < n - 1; i++) {
    dx.push(p[i + 1]!.x - p[i]!.x)
    m.push((p[i + 1]!.y - p[i]!.y) / (dx[i] || 1))
  }
  const t: number[] = [m[0]!]
  for (let i = 1; i < n - 1; i++) t.push(m[i - 1]! * m[i]! <= 0 ? 0 : (m[i - 1]! + m[i]!) / 2)
  t.push(m[n - 2]!)
  for (let i = 0; i < n - 1; i++) {
    if (m[i] === 0) {
      t[i] = 0
      t[i + 1] = 0
      continue
    }
    const a = t[i]! / m[i]!
    const b = t[i + 1]! / m[i]!
    const s = a * a + b * b
    if (s > 9) {
      const k = 3 / Math.sqrt(s)
      t[i] = k * a * m[i]!
      t[i + 1] = k * b * m[i]!
    }
  }
  const f = (v: number) => v.toFixed(1)
  return p.slice(1).map((q, i) => {
    const a = p[i]!
    const h = dx[i]! / 3
    return `C${f(a.x + h)},${f(a.y + t[i]! * h)} ${f(q.x - h)},${f(q.y - t[i + 1]! * h)} ${f(q.x)},${f(q.y)}`
  })
}

const H = 112
const PAD = { top: 10, right: 10, bottom: 16, left: 22 }

/**
 * Broadcast-style win-probability chart: one line per player across every
 * equity update this hand, with street markers. The newest segment draws in.
 */
export function EquityChart({
  curve,
  players,
  humanSeat,
  onlySeat = null,
}: {
  curve: EquitySnapshot[]
  players: string[]
  humanSeat: number | null
  /** Sit & Play: chart just this seat, so hidden hands stay hidden. */
  onlySeat?: number | null
}) {
  const box = useRef<HTMLDivElement>(null)
  const [w, setW] = useState(0)
  useLayoutEffect(() => {
    const el = box.current
    if (!el) return
    const ro = new ResizeObserver(([e]) => setW(Math.round(e!.contentRect.width)))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  const count = curve.length
  const innerW = Math.max(1, w - PAD.left - PAD.right)
  const innerH = H - PAD.top - PAD.bottom
  const xAt = (k: number) => PAD.left + (count <= 1 ? innerW : (k / (count - 1)) * innerW)
  const yAt = (v: number) => PAD.top + (1 - Math.max(0, Math.min(1, v))) * innerH

  const seats = players.map((_, s) => s).filter((s) => onlySeat == null || s === onlySeat)
  const lines = seats.flatMap((seat) => {
    const pts: Pt[] = []
    for (let k = 0; k < count; k++) {
      const at = curve[k]!.seats.indexOf(seat)
      if (at >= 0) pts.push({ x: xAt(k), y: yAt(curve[k]!.equities[at] ?? 0) })
      else if (pts.length) {
        pts.push({ x: xAt(k), y: yAt(0) }) // folded: drop to zero, then stop
        break
      }
    }
    if (!pts.length) return []
    const profile = profileForName(players[seat] ?? '', seat === humanSeat)
    const live = curve[count - 1]!.seats.includes(seat)
    return [{ seat, pts, color: profile.accent, live }]
  })
  const leaderSeat = (() => {
    const last = curve[count - 1]
    if (!last) return null
    let best = -1
    let seat: number | null = null
    last.seats.forEach((s, i) => {
      if ((last.equities[i] ?? 0) > best && (onlySeat == null || s === onlySeat)) {
        best = last.equities[i] ?? 0
        seat = s
      }
    })
    return seat
  })()

  const markers = curve.flatMap((snap, k) =>
    k > 0 && snap.street !== curve[k - 1]!.street ? [{ k, label: snap.street }] : [],
  )

  return (
    <div ref={box} className="relative w-full" style={{ height: H }}>
      {w > 0 && count > 0 ? (
        <svg width={w} height={H} className="overflow-visible" aria-label="Win probability chart">
          <defs>
            <linearGradient id="eq-fade" x1="0" x2="0" y1="0" y2="1">
              <stop offset="0%" stopColor="rgba(224,195,122,0.07)" />
              <stop offset="100%" stopColor="rgba(224,195,122,0)" />
            </linearGradient>
          </defs>
          <rect
            x={PAD.left}
            y={PAD.top}
            width={innerW}
            height={innerH}
            rx={4}
            fill="url(#eq-fade)"
          />
          {[0, 0.5, 1].map((v) => (
            <g key={v}>
              <line
                x1={PAD.left}
                x2={PAD.left + innerW}
                y1={yAt(v)}
                y2={yAt(v)}
                stroke="rgba(255,255,255,0.07)"
                strokeDasharray={v === 0.5 ? '2 4' : undefined}
              />
              <text
                x={PAD.left - 5}
                y={yAt(v) + 3}
                textAnchor="end"
                className="fill-muted font-mono text-[8px]"
              >
                {Math.round(v * 100)}
              </text>
            </g>
          ))}
          {markers.map((mk) => (
            <g key={mk.k}>
              <line
                x1={xAt(mk.k)}
                x2={xAt(mk.k)}
                y1={PAD.top}
                y2={PAD.top + innerH}
                stroke="rgba(224,195,122,0.22)"
                strokeDasharray="2 3"
              />
              <text
                x={xAt(mk.k)}
                y={H - 4}
                textAnchor="middle"
                className="fill-brass font-mono text-[8px] uppercase"
              >
                {mk.label}
              </text>
            </g>
          ))}
          {lines.map(({ seat, pts, color, live }) => {
            const segs = monotoneSegments(pts)
            const head = `M${pts[0]!.x.toFixed(1)},${pts[0]!.y.toFixed(1)}`
            const settled = head + segs.slice(0, -1).join('')
            const tail = segs.length
              ? `M${pts[pts.length - 2]!.x.toFixed(1)},${pts[pts.length - 2]!.y.toFixed(1)}${segs[segs.length - 1]}`
              : null
            const end = pts[pts.length - 1]!
            const lead = seat === leaderSeat
            return (
              <g
                key={seat}
                style={{ filter: lead ? `drop-shadow(0 0 4px ${color})` : undefined }}
                opacity={live ? 1 : 0.35}
              >
                <path d={settled} fill="none" stroke={color} strokeWidth={lead ? 2.2 : 1.6} />
                {tail ? (
                  <path
                    key={`${seat}-${pts.length}`}
                    className="animate-draw"
                    d={tail}
                    pathLength={1}
                    fill="none"
                    stroke={color}
                    strokeWidth={lead ? 2.2 : 1.6}
                    strokeLinecap="round"
                  />
                ) : null}
                {live ? (
                  <g key={`dot-${pts.length}`} className="animate-chart-dot">
                    {lead ? (
                      <circle
                        cx={end.x}
                        cy={end.y}
                        r={6}
                        fill={color}
                        className="animate-chart-pulse"
                      />
                    ) : null}
                    <circle
                      cx={end.x}
                      cy={end.y}
                      r={lead ? 3.2 : 2.6}
                      fill={color}
                      stroke="#0b1220"
                      strokeWidth={1}
                    />
                  </g>
                ) : null}
              </g>
            )
          })}
        </svg>
      ) : null}
    </div>
  )
}
