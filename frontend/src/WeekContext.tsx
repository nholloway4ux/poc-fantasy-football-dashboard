import { createContext, useContext, useEffect, useState } from 'react'

interface WeekContextValue {
  week: number | null
  setWeek: (w: number) => void
  currentWeek: number | null  // the actual NFL week (never changes)
}

const WeekContext = createContext<WeekContextValue>({
  week: null,
  setWeek: () => {},
  currentWeek: null,
})

export function WeekProvider({ children }: { children: React.ReactNode }) {
  const [currentWeek, setCurrentWeek] = useState<number | null>(null)
  const [week, setWeek]               = useState<number | null>(null)

  const setWeekDebug = (w: number) => {
    console.log('[WeekContext] setWeek called with:', w)
    setWeek(w)
  }

  useEffect(() => {
    fetch('/api/status')
      .then((r) => r.json())
      .then((d) => {
        console.log('[WeekContext] loaded current_week:', d.current_week)
        setCurrentWeek(d.current_week)
        setWeek(d.current_week)
      })
      .catch((e) => console.error('[WeekContext] fetch error:', e))
  }, [])

  console.log('[WeekContext] rendering with week:', week)

  return (
    <WeekContext.Provider value={{ week, setWeek: setWeekDebug, currentWeek }}>
      {children}
    </WeekContext.Provider>
  )
}

export function useWeek() {
  return useContext(WeekContext)
}
