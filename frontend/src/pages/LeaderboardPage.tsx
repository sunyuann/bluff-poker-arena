import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { Leaderboard } from '../components/Leaderboard'
import { Button, ErrorText, PageHeader, Panel } from '../components/ui'
import type { LeaderboardEntry } from '../types'

export function LeaderboardPage() {
  const [rows, setRows] = useState<LeaderboardEntry[]>([])
  const [err, setErr] = useState<string | null>(null)

  const load = () => {
    void api
      .leaderboard()
      .then((r) => {
        setRows(r)
        setErr(null)
      })
      .catch((e: Error) => setErr(e.message))
  }

  useEffect(() => {
    load()
    const id = window.setInterval(load, 5000)
    return () => window.clearInterval(id)
  }, [])

  return (
    <div className="space-y-6">
      <PageHeader
        title="Leaderboard"
        subtitle="Every hand played at a live table, rolled up per animal and ranked by big blinds won per 100 hands. Real games carry card luck — the Arena ranks the cast on duplicate deals instead."
        meta={
          <div className="flex items-center gap-2">
            <Link
              to="/arena"
              className="rounded-lg border border-brass/45 px-4 py-2 text-sm font-semibold text-cream transition hover:border-brass hover:bg-ink-soft"
            >
              Luck-free ranking
            </Link>
            <Button variant="ghost" onClick={load}>
              Refresh
            </Button>
          </div>
        }
      />
      <ErrorText>{err}</ErrorText>
      {err && rows.length === 0 ? null : (
        <Panel>
          <Leaderboard rows={rows} />
        </Panel>
      )}
    </div>
  )
}
