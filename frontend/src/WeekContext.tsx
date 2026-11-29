import { createContext, useContext, useEffect, useState } from 'react'
import { api } from './api'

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
    setWeek(w)
  }

  useEffect(() => {
    api.status()
      .then((d) => {
        setCurrentWeek(d.current_week)
        setWeek(d.current_week)
      })
      .catch((e) => console.error('[WeekContext] fetch error:', e))
  }, [])

  return (
    <WeekContext.Provider value={{ week, setWeek: setWeekDebug, currentWeek }}>
      {children}
    </WeekContext.Provider>
  )
}

export function useWeek() {
  return useContext(WeekContext)
}
