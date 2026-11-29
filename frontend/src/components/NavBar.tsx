import { NavLink } from 'react-router-dom'

const TABS = [
  {
    path: '/',
    label: 'My Team',
    icon: (
      <svg viewBox="0 0 24 24" fill="none" className="w-6 h-6" stroke="currentColor" strokeWidth={1.8}>
        <path d="M3 9l9-7 9 7v11a2 2 0 01-2 2H5a2 2 0 01-2-2z" strokeLinejoin="round" />
        <polyline points="9,22 9,12 15,12 15,22" strokeLinejoin="round" />
      </svg>
    ),
  },
  {
    path: '/roster',
    label: 'Roster',
    icon: (
      <svg viewBox="0 0 24 24" fill="none" className="w-6 h-6" stroke="currentColor" strokeWidth={1.8}>
        <rect x="5" y="3" width="14" height="18" rx="2" />
        <path d="M9 8h6M9 12h6M9 16h4" strokeLinecap="round" />
      </svg>
    ),
  },
  {
    path: '/matchup',
    label: 'Matchup',
    icon: (
      <svg viewBox="0 0 24 24" fill="none" className="w-6 h-6" stroke="currentColor" strokeWidth={1.8}>
        <path d="M12 2l2.4 7.4H22l-6.2 4.5 2.4 7.4L12 17l-6.2 4.3 2.4-7.4L2 9.4h7.6z" strokeLinejoin="round" />
      </svg>
    ),
  },
  {
    path: '/assistant',
    label: 'AI Assist',
    icon: (
      <svg viewBox="0 0 24 24" fill="none" className="w-6 h-6" stroke="currentColor" strokeWidth={1.8}>
        <path d="M12 2l1.5 4.5L18 8l-4.5 1.5L12 14l-1.5-4.5L6 8l4.5-1.5z" strokeLinejoin="round" />
        <path d="M19 15l.75 2.25L22 18l-2.25.75L19 21l-.75-2.25L16 18l2.25-.75z" strokeLinejoin="round" />
      </svg>
    ),
  },
  {
    path: '/backtest',
    label: 'Analysis',
    icon: (
      <svg viewBox="0 0 24 24" fill="none" className="w-6 h-6" stroke="currentColor" strokeWidth={1.8}>
        <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    ),
  },
]

export function NavBar() {
  return (
    <nav
      className="fixed bottom-0 left-0 right-0 z-50"
      style={{
        background: '#1c1c1e',
        borderTop: '0.5px solid rgba(255,255,255,0.1)',
      }}
    >
      <div className="flex max-w-lg mx-auto px-2 py-1.5 pb-4">
        {TABS.map((tab) => (
          <NavLink
            key={tab.path}
            to={tab.path}
            end={tab.path === '/'}
            className="flex-1 flex flex-col items-center gap-0.5 pt-1"
          >
            {({ isActive }) => (
              <>
                {/* Pill background on active — Yahoo's signature nav style */}
                <div
                  className="flex flex-col items-center gap-0.5 w-full py-1.5 transition-all"
                  style={{
                    borderRadius: isActive ? 20 : undefined,
                    background: isActive ? 'rgba(96,1,210,0.15)' : 'transparent',
                  }}
                >
                  <span style={{ color: isActive ? '#6001d2' : '#8e8e93' }}>
                    {tab.icon}
                  </span>
                  <span
                    className="text-[10px] font-semibold"
                    style={{ color: isActive ? '#6001d2' : '#8e8e93' }}
                  >
                    {tab.label}
                  </span>
                </div>
              </>
            )}
          </NavLink>
        ))}
      </div>
    </nav>
  )
}
