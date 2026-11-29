import { BrowserRouter, Routes, Route } from 'react-router-dom'
import { TopNav } from './components/TopNav'
import { WeekProvider } from './WeekContext'
import { LineupPage } from './pages/Lineup'
import { RosterPage } from './pages/Roster'
import { MatchupPage } from './pages/Matchup'
import { WaiversPage } from './pages/Waivers'
import { AssistantPage } from './pages/Assistant'
import { BacktestPage } from './pages/Backtest'

export default function App() {
  return (
    <BrowserRouter>
      <WeekProvider>
        <TopNav />
        {/* pt accounts for fixed TopNav height (~88px: 44px header + 44px tabs) */}
        <div className="pt-[88px] pb-6">
          <Routes>
            <Route path="/"          element={<LineupPage />} />
            <Route path="/roster"    element={<RosterPage />} />
            <Route path="/matchup"   element={<MatchupPage />} />
            <Route path="/waivers"   element={<WaiversPage />} />
            <Route path="/assistant" element={<AssistantPage />} />
            <Route path="/backtest"  element={<BacktestPage />} />
          </Routes>
          <p className="text-center text-[11px] mt-6" style={{ color: '#ffffff' }}>
            version {__APP_VERSION__}
          </p>
        </div>
      </WeekProvider>
    </BrowserRouter>
  )
}
