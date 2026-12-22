/** Dual ring: inner = pot odds, outer = equity (or mix confidence). */
export function OddsRing({
  equity,
  potOdds,
  size = 72,
}: {
  equity: number | null
  potOdds: number | null
  size?: number
}) {
  const rOuter = 16
  const rInner = 10
  const cOuter = 2 * Math.PI * rOuter
  const cInner = 2 * Math.PI * rInner
  const eq = equity == null ? 0 : Math.max(0, Math.min(1, equity))
  const po = potOdds == null ? 0 : Math.max(0, Math.min(1, potOdds))
  const ahead = equity != null && potOdds != null && equity >= potOdds

  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg viewBox="0 0 40 40" className="-rotate-90" width={size} height={size} aria-hidden>
        <circle cx="20" cy="20" r={rOuter} fill="none" stroke="rgba(36,48,73,0.9)" strokeWidth="4" />
        <circle cx="20" cy="20" r={rInner} fill="none" stroke="rgba(36,48,73,0.7)" strokeWidth="3.2" />
        <circle
          cx="20"
          cy="20"
          r={rOuter}
          fill="none"
          stroke={ahead ? '#1b5e4b' : '#c45c5c'}
          strokeWidth="4"
          strokeDasharray={`${eq * cOuter} ${cOuter}`}
          strokeLinecap="round"
        />
        <circle
          cx="20"
          cy="20"
          r={rInner}
          fill="none"
          stroke="#c4a35a"
          strokeWidth="3.2"
          strokeDasharray={`${po * cInner} ${cInner}`}
          strokeLinecap="round"
        />
      </svg>
      <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-mono text-[11px] font-bold text-cream">
          {equity == null ? '—' : `${Math.round(eq * 100)}`}
        </span>
        <span className="text-[7px] uppercase tracking-wider text-muted">eq</span>
      </div>
    </div>
  )
}
