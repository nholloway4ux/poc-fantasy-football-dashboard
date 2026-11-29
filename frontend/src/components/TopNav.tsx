import { NavLink } from 'react-router-dom'
import { useWeek } from '../WeekContext'
import { HEADER } from './PlayerCard'

const TABS = [
  { path: '/',          label: 'Team',      end: true  },
  { path: '/matchup',   label: 'Matchup',   end: false },
  { path: '/roster',    label: 'Players',   end: false },
  { path: '/waivers',   label: 'Waivers',   end: false },
  { path: '/assistant', label: 'AI Assist', end: false },
  { path: '/backtest',  label: 'Analysis',  end: false },
]

const NFL_WEEKS = Array.from({ length: 18 }, (_, i) => i + 1)

export function TopNav() {
  const { week, setWeek, currentWeek } = useWeek()

  return (
    <header
      className="fixed top-0 left-0 right-0 z-50"
      style={{ background: '#0d0d0f', borderBottom: '0.5px solid rgba(255,255,255,0.1)' }}
    >
      {/* Team name + week selector row */}
      <div className="flex items-center justify-between px-4 pt-3 pb-1.5">
        <h1
          className="text-[17px] text-white"
          style={{ ...HEADER, letterSpacing: '0.04em' }}
        >
          EULESS DRAGONS
        </h1>

        {/* Week picker — Yahoo-style pill */}
        {week != null && (
          <div
            className="flex items-center"
            style={{
              background: '#1c1c1e',
              border: '1px solid rgba(255,255,255,0.55)',
              borderRadius: 999,
              height: 32,
            }}
          >
            <button
              onClick={() => week > 1 && setWeek(week - 1)}
              disabled={week <= 1}
              className="flex items-center justify-center px-2.5 h-full"
              style={{ color: week > 1 ? '#ffffff' : '#3a3a3c' }}
            >
              <svg viewBox="0 0 24 24" fill="none" className="w-3 h-3" stroke="currentColor" strokeWidth={2.5}>
                <path d="M15 18l-6-6 6-6" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </button>

            <div style={{ width: '0.5px', height: 18, background: 'rgba(255,255,255,0.3)' }} />

            <div className="flex items-center gap-1 px-3">
              <span
                className="text-[14px]"
                style={{ color: '#ffffff', ...HEADER }}
              >
                Week {week}
              </span>
              {week === currentWeek && (
                <span className="text-[8px] font-bold" style={{ color: '#34c759' }}>●</span>
              )}
            </div>

            <div style={{ width: '0.5px', height: 18, background: 'rgba(255,255,255,0.3)' }} />

            <button
              onClick={() => week < 18 && setWeek(week + 1)}
              disabled={week >= 18}
              className="flex items-center justify-center px-2.5 h-full"
              style={{ color: week < 18 ? '#ffffff' : '#3a3a3c' }}
            >
              <svg viewBox="0 0 24 24" fill="none" className="w-3 h-3" stroke="currentColor" strokeWidth={2.5}>
                <path d="M9 18l6-6-6-6" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </button>
          </div>
        )}
      </div>

      {/* Horizontal tab bar */}
      <div className="flex overflow-x-auto scrollbar-none">
        {TABS.map((tab) => (
          <NavLink
            key={tab.path}
            to={tab.path}
            end={tab.end}
            className="flex-shrink-0 flex-1"
          >
            {({ isActive }) => (
              <div className="relative flex items-center justify-center py-2.5 px-3">
                <span
                  className="text-[14px] font-semibold whitespace-nowrap"
                  style={{ color: isActive ? '#ffffff' : '#aeaeb2' }}
                >
                  {tab.label}
                </span>
                {isActive && (
                  <div
                    className="absolute bottom-0 left-0 right-0 h-[2px]"
                    style={{ background: '#6001d2' }}
                  />
                )}
              </div>
            )}
          </NavLink>
        ))}
      </div>
    </header>
  )
}
