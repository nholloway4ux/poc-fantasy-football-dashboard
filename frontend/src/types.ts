export interface TeamInfo {
  team_name: string
  manager_name: string
  wins: number
  losses: number
  ties: number
  rank: number
  total_teams: number
  points_for: number
}

export type PlayerStatus = 'active' | 'questionable' | 'doubtful' | 'out' | 'ir'

export type Confidence = 'high' | 'medium' | 'low'

export interface Player {
  player_id: string
  player_name: string
  position: string
  eligible_positions: string[]
  team: string
  opponent: string
  projected_points: number
  actual_points: number | null   // Yahoo scored points for the current week
  floor: number
  ceiling: number
  confidence: Confidence
  games_used: number
  matchup_factor: number
  on_bye: boolean
  status: PlayerStatus
  headshot_url: string | null
  team_logo: string | null
  team_color: string | null
  team_color2: string | null
  team_wordmark: string | null
  game_status?: string   // e.g. "Final (W) 27-24 vs HOU" or "Sun 1:00PM @ CIN"
  stats_line?: string    // e.g. "17 Comp, 220 Pass Yds, Pass TD, Int"
  is_starter?: boolean   // true = in starting lineup, false = bench
}

export interface CloseCall {
  slot: string
  starter: Player
  next_best: Player
  margin: number
}

export interface Matchup {
  opponent_name: string
  opponent_projected: number
}

export interface LineupResponse {
  season: number
  week: number
  total_projected: number
  starters: Record<string, Player[]>
  bench: Player[]
  close_calls: CloseCall[]
  warnings: string[]
  matchup: Matchup
}

export interface RosterResponse {
  season: number
  week: number
  players: Player[]
  starter_ids: string[]
  matchup: Matchup
}

export interface MatchupPlayersResponse {
  season: number
  week: number
  my_players: Player[]
  opponent_players: Player[]
  opponent_name: string
  matchup: Matchup
}

export interface WaiverRecommendation {
  add: Player
  drop: Player | null
  gain: number
}

export interface WaiversResponse {
  season: number
  week: number
  recommendations: WaiverRecommendation[]
}

export interface AIRecommendation {
  rank: number
  add: Player
  drop: Player
  gain: number
  reason: string
}

export interface AssistantResponse {
  season: number
  week: number
  summary: string
  recommendations: AIRecommendation[]
}

export interface BacktestStarter {
  slot: string
  player_name: string
  position: string
  projected: number
  actual: number
}

export interface BacktestMiss {
  player_name: string
  position: string
  actual_pts: number
}

export interface BacktestWeek {
  week: number
  model_points: number
  optimal_points: number
  efficiency: number
  model_starters: BacktestStarter[]
  optimal_starters: BacktestStarter[]
  misses: BacktestMiss[]
}

export interface BacktestSummary {
  avg_model: number
  avg_optimal: number
  avg_efficiency: number
  weeks_computed: number
}

export interface BacktestResponse {
  season: number
  weeks: BacktestWeek[]
  summary: BacktestSummary
}
