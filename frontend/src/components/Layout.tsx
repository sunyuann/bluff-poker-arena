import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { SoundToggle } from './SoundToggle'

const links = [
  { to: '/', label: 'Lobby', end: true },
  { to: '/cast', label: 'Cast' },
  { to: '/live', label: 'Live' },
  { to: '/sit', label: 'Sit & Play' },
  { to: '/arena', label: 'Arena' },
  { to: '/leaderboard', label: 'Board' },
  { to: '/cfr', label: 'CFR' },
  { to: '/replay', label: 'Replay' },
]

export function Layout() {
  const { pathname } = useLocation()
  const watch = pathname === '/live' || pathname === '/sit' || pathname === '/replay'

  return (
    <div
      className={
        watch
          ? 'flex min-h-dvh flex-col lg:h-dvh lg:overflow-hidden'
          : 'flex min-h-screen flex-col'
      }
    >
      <header
        className={`shrink-0 border-b border-ink-line/40 bg-ink/50 backdrop-blur-md ${
          watch ? '' : ''
        }`}
      >
        <div
          className={`mx-auto flex flex-wrap items-center justify-between gap-x-4 gap-y-1 px-3 sm:px-5 ${
            watch ? 'max-w-none py-2' : 'max-w-6xl px-4 py-3 sm:px-6'
          }`}
        >
          <NavLink
            to="/"
            className={`font-display font-extrabold tracking-tight text-cream transition hover:text-brass-bright ${
              watch ? 'text-base sm:text-lg' : 'text-lg sm:text-xl'
            }`}
          >
            Bluff
          </NavLink>
          <nav
            aria-label="Main"
            className="order-last grid w-full grid-cols-4 gap-1 sm:order-none sm:flex sm:w-auto sm:flex-wrap sm:items-center sm:justify-end"
          >
            {links.map((link) => (
              <NavLink
                key={link.to}
                to={link.to}
                end={link.end}
                className={({ isActive }) =>
                  `rounded-md px-2 text-center text-xs transition sm:px-2.5 sm:py-1.5 sm:text-sm ${
                    watch ? 'py-1.5' : 'py-2.5'
                  } ${
                    isActive
                      ? 'bg-felt/35 text-cream'
                      : 'text-muted hover:bg-ink-soft/80 hover:text-cream'
                  }`
                }
              >
                {link.label}
              </NavLink>
            ))}
          </nav>
          <SoundToggle />
        </div>
      </header>

      <main
        className={
          watch
            ? 'mx-auto flex min-h-0 w-full max-w-none flex-1 flex-col px-3 py-2 sm:px-4 sm:py-3 lg:overflow-hidden'
            : 'mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:px-6 sm:py-10'
        }
      >
        <Outlet />
      </main>

      {!watch && (
        <footer className="border-t border-ink-line/30 py-5 text-center text-xs text-muted">
          Bluff · NLHE bot arena · no LLMs
        </footer>
      )}
    </div>
  )
}
