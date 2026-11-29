import type { LineupResponse, RosterResponse, WaiversResponse, BacktestResponse, TeamInfo, MatchupPlayersResponse, AssistantResponse } from './types'

const BASE = import.meta.env.DEV
  ? '/api'   // local: Vite proxies /api → localhost:8000
  : 'https://poc-fantasy-football-dashboard-git-286459276171.us-central1.run.app/api'

function weekParam(week?: number | null) {
  return week != null ? `?week=${week}` : ''
}

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`)
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return res.json()
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
  if (!res.ok) throw new Error(`${res.status} ${res.statusText}`)
  return res.json()
}

export const api = {
  lineup:   (week?: number | null) => get<LineupResponse>(`/lineup${weekParam(week)}`),
  roster:   (week?: number | null) => get<RosterResponse>(`/roster${weekParam(week)}`),
  waivers:  () => get<WaiversResponse>('/waivers'),
  backtest: () => get<BacktestResponse>('/backtest'),
  team:            () => get<TeamInfo>('/team'),
  matchupPlayers:  (week?: number | null) => get<MatchupPlayersResponse>(`/matchup-players${weekParam(week)}`),
  assistant:       (week?: number | null) => get<AssistantResponse>(`/assistant${weekParam(week)}`),
  chat: (messages: { role: string; content: string }[], week?: number | null) =>
    post<{ reply: string }>('/assistant/chat', { messages, week }),
  status: () => get<{ current_week: number; current_season: number; source: string }>('/status'),
}
