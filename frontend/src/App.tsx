import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import { ArenaPage } from './pages/ArenaPage'
import { CastPage } from './pages/CastPage'
import { CfrPage } from './pages/CfrPage'
import { LeaderboardPage } from './pages/LeaderboardPage'
import { LiveTable } from './pages/LiveTable'
import { Lobby } from './pages/Lobby'
import { ReplayPage } from './pages/ReplayPage'
import { SitAndPlay } from './pages/SitAndPlay'

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Lobby />} />
          <Route path="cast" element={<CastPage />} />
          <Route path="live" element={<LiveTable />} />
          <Route path="sit" element={<SitAndPlay />} />
          <Route path="arena" element={<ArenaPage />} />
          <Route path="leaderboard" element={<LeaderboardPage />} />
          <Route path="cfr" element={<CfrPage />} />
          <Route path="replay" element={<ReplayPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}
