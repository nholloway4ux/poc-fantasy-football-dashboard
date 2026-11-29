import { useEffect, useState } from 'react'
import { api } from '../api'
import { useWeek } from '../WeekContext'
import type { LineupResponse, TeamInfo } from '../types'
import { PlayerCard, HEADER, CONDENSED } from '../components/PlayerCard'
import { SkeletonCard } from '../components/SkeletonCard'

const SLOT_ORDER = ['QB', 'RB', 'WR', 'TE', 'K', 'DEF', 'D'] as const
const SLOT_LABEL: Record<string, string> = {
  QB: 'QB', RB: 'RB', WR: 'WR', TE: 'TE', K: 'K', DEF: 'DEF', D: 'D',
}

// Yahoo-style large section heading + right label
function SectionHeader({ title, rightLabel }: { title: string; rightLabel?: string }) {
  return (
    <div className="flex items-baseline justify-between px-4 pt-5 pb-2">
      <h2 className="text-[20px] text-white" style={{ ...HEADER }}>
        {title}
      </h2>
      {rightLabel && (
        <span className="text-[12px] font-medium" style={{ color: '#aeaeb2' }}>
          {rightLabel}
        </span>
      )}
    </div>
  )
}

// Rows sit directly on the dark page background, separated by thin lines
function PlayerSection({ children }: { children: React.ReactNode }) {
  return (
    <div
      className="yf-rows mx-4 rounded-xl overflow-hidden"
      style={{ background: '#1a1a1c' }}
    >
      {children}
    </div>
  )
}

/** Yahoo-style team info card: team name, record, rank, manager, season pts */
function TeamCard({ team, lineup }: { team: TeamInfo; lineup: LineupResponse }) {
  const ordinal = (n: number) => {
    if (n <= 0) return '—'
    const s = ['th', 'st', 'nd', 'rd']
    const v = n % 100
    return n + (s[(v - 20) % 10] || s[v] || s[0])
  }

  return (
    <div className="mx-4 rounded-xl px-4 py-4 mb-3" style={{ background: '#1a1a1c' }}>
      <div className="flex items-start justify-between">
        <div className="flex items-center gap-3 flex-1 min-w-0">
          {/* Team logo placeholder — rounded square like Yahoo */}
          <div
            className="w-12 h-12 shrink-0 flex items-center justify-center rounded-xl"
            style={{ background: 'rgba(96,1,210,0.2)', border: '1.5px solid #6001d2' }}
          >
            <span className="text-[20px]">🏈</span>
          </div>
          <div className="min-w-0">
            <div
              className="text-[17px] text-white leading-tight"
              style={{ ...HEADER }}
            >
              {team.team_name.toUpperCase()}
            </div>
            <div className="text-[12px] mt-0.5" style={{ color: '#aeaeb2' }}>
              {team.wins}-{team.losses}{team.ties > 0 ? `-${team.ties}` : ''} · {ordinal(team.rank)} of {team.total_teams}
              {team.manager_name ? ` · ${team.manager_name}` : ''}
            </div>
          </div>
        </div>

        {/* Points column */}
        <div className="text-right shrink-0 ml-3">
          <div className="text-[28px] font-bold text-white leading-none tabular-nums">
            {lineup.total_projected.toFixed(2)}
          </div>
          <div className="text-[11px] font-semibold mt-0.5" style={{ color: '#6001d2' }}>
            PROJ
          </div>
        </div>
      </div>
    </div>
  )
}

function MatchupWidget({ data }: { data: LineupResponse }) {
  const myPts = data.total_projected
  const oppPts = data.matchup?.opponent_projected ?? 0
  const total = myPts + oppPts
  const myPct = total > 0 ? (myPts / total) * 100 : 50
  const diff = myPts - oppPts
  const winning = diff >= 0

  return (
    <div className="mx-4 rounded-xl px-4 py-4 mb-1" style={{ background: '#1a1a1c' }}>
      {/* Team name row */}
      <div className="flex items-start justify-between mb-3">
        <div>
          <div className="text-[13px] font-semibold" style={{ color: '#6001d2' }}>
            Euless Dragons
          </div>
          <div className="text-[11px]" style={{ color: '#aeaeb2' }}>
            Week {data.week} · {data.season}
          </div>
        </div>
        {/* Projected total */}
        <div className="text-right">
          <div className="text-[34px] font-bold text-white leading-none tabular-nums">
            {myPts.toFixed(1)}
          </div>
          <div className="text-[12px] font-semibold mt-0.5" style={{ color: '#6001d2' }}>
            PROJ
          </div>
        </div>
      </div>

      {/* Divider */}
      <div className="h-px my-3" style={{ background: 'rgba(255,255,255,0.08)' }} />

      {/* Opponent row */}
      <div className="flex items-center justify-between">
        <div>
          <div className="text-[13px] font-medium" style={{ color: '#aeaeb2' }}>
            {data.matchup?.opponent_name ?? 'Opponent'}
          </div>
          <div className="text-[11px]" style={{ color: '#aeaeb2' }}>
            {winning ? 'Projected to win' : 'Projected to lose'}
          </div>
        </div>
        <div className="text-right">
          <div className="text-[28px] font-bold leading-none tabular-nums" style={{ color: '#aeaeb2' }}>
            {oppPts.toFixed(1)}
          </div>
          <div
            className="text-[12px] font-bold mt-0.5 tabular-nums"
            style={{ color: winning ? '#34c759' : '#ff3b30' }}
          >
            {winning ? '+' : ''}{diff.toFixed(1)}
          </div>
        </div>
      </div>

      {/* Win probability bar */}
      <div className="mt-4">
        <div
          className="h-1 rounded-full overflow-hidden"
          style={{ background: 'rgba(255,255,255,0.1)' }}
        >
          <div
            className="h-full rounded-full transition-all duration-700"
            style={{
              width: `${myPct}%`,
              background: 'linear-gradient(90deg, #6001d2, #9b59b6)',
            }}
          />
        </div>
        <div className="flex justify-between mt-1.5">
          <span className="text-[10px] font-semibold" style={{ color: '#6001d2' }}>
            {myPct.toFixed(0)}%
          </span>
          <span className="text-[10px] font-semibold" style={{ color: '#aeaeb2' }}>
            {(100 - myPct).toFixed(0)}%
          </span>
        </div>
      </div>
    </div>
  )
}

function Warnings({ warnings }: { warnings: string[] }) {
  if (warnings.length === 0) return null
  return (
    <div className="mx-4 mb-2 space-y-2">
      {warnings.map((w, i) => (
        <div
          key={i}
          className="flex items-start gap-2.5 px-4 py-3 rounded-xl text-[13px]"
          style={{
            background: 'rgba(255,149,0,0.1)',
            borderLeft: '3px solid #ff9500',
          }}
        >
          <span style={{ color: '#ff9500' }} className="shrink-0 font-bold">!</span>
          <span style={{ color: '#aeaeb2' }}>{w}</span>
        </div>
      ))}
    </div>
  )
}

function CloseCallsSection({ data }: { data: LineupResponse }) {
  const tight = data.close_calls.filter((cc) => cc.margin <= 5)
  if (tight.length === 0) return null

  return (
    <>
      <SectionHeader title={`Close Calls (${tight.length})`} />
      <PlayerSection>
        {tight.map((cc) => (
          <div
            key={cc.slot}
            className="flex items-center px-4 py-3 gap-3"
            style={{ borderTop: '0.5px solid rgba(255,255,255,0.08)' }}
          >
            <div
              className="w-11 h-11 shrink-0 flex items-center justify-center"
              style={{ borderRadius: 10, background: 'rgba(255,255,255,0.06)', border: '1.5px solid rgba(255,255,255,0.15)' }}
            >
              <span className="text-[11px] font-bold text-white">{cc.slot}</span>
            </div>
            <div className="flex-1 min-w-0">
              <div className="text-[14px] font-bold text-white tracking-wide">
                {cc.starter.player_name.split(' ').slice(-1)[0].toUpperCase()}
              </div>
              <div className="text-[12px] mt-0.5" style={{ color: '#aeaeb2' }}>
                vs {cc.next_best.player_name.split(' ').slice(-1)[0]} · {cc.next_best.projected_points.toFixed(1)} proj
              </div>
            </div>
            <div
              className="text-[16px] font-bold shrink-0 tabular-nums"
              style={{
                color: cc.margin <= 2 ? '#ff3b30' : cc.margin <= 4 ? '#ff9500' : '#aeaeb2',
              }}
            >
              +{cc.margin.toFixed(1)}
            </div>
          </div>
        ))}
      </PlayerSection>
    </>
  )
}

export function LineupPage() {
  const [data, setData] = useState<LineupResponse | null>(null)
  const [team, setTeam] = useState<TeamInfo | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const { week } = useWeek()

  useEffect(() => {
    if (week == null) return
    setLoading(true)
    setError(null)
    Promise.all([api.lineup(week), api.team()])
      .then(([lineup, teamInfo]) => { setData(lineup); setTeam(teamInfo) })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false))
  }, [week])

  const refresh = () => {
    if (week == null) return
    setLoading(true)
    Promise.all([api.lineup(week), api.team()])
      .then(([lineup, teamInfo]) => { setData(lineup); setTeam(teamInfo) })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false))
  }

  if (loading) {
    return (
      <div className="max-w-lg mx-auto py-5">
        <div className="h-36 mx-4 rounded-xl animate-pulse mb-5" style={{ background: '#1c1c1e' }} />
        <div className="h-6 w-28 mx-4 rounded animate-pulse mb-3" style={{ background: '#1c1c1e' }} />
        <div className="mx-4 rounded-xl overflow-hidden yf-rows" style={{ background: '#1c1c1e' }}>
          {Array.from({ length: 9 }).map((_, i) => <SkeletonCard key={i} />)}
        </div>
      </div>
    )
  }

  if (error || !data) {
    return (
      <div className="max-w-lg mx-auto px-4 py-16 text-center">
        <div className="text-5xl mb-4">🏈</div>
        <div className="text-[17px] font-semibold text-white">Couldn't load lineup</div>
        <div className="text-[14px] mt-1" style={{ color: '#aeaeb2' }}>{error}</div>
        <div className="text-[13px] mt-1" style={{ color: '#aeaeb2' }}>
          Is the backend running on port 8000?
        </div>
        <button
          onClick={refresh}
          className="mt-5 text-[15px] font-semibold"
          style={{ color: '#6001d2' }}
        >
          Try Again
        </button>
      </div>
    )
  }

  const starterPairs: Array<{ label: string; player: import('../types').Player }> = []
  for (const slot of SLOT_ORDER) {
    const players = data.starters[slot] ?? []
    players.forEach((p, i) => {
      const label = players.length > 1 ? `${SLOT_LABEL[slot]}${i + 1}` : SLOT_LABEL[slot]
      starterPairs.push({ label, player: p })
    })
  }

  return (
    <div className="max-w-lg mx-auto py-4">
      {/* Week + refresh row */}
      <div className="flex items-center justify-between px-4 pb-3">
        <span className="text-[12px]" style={{ color: '#aeaeb2' }}>
          Week {data.week} · {data.season}
        </span>
        <button
          onClick={refresh}
          className="text-[13px] font-semibold"
          style={{ color: '#6001d2' }}
        >
          Refresh
        </button>
      </div>

      {/* Team info card */}
      {team && <TeamCard team={team} lineup={data} />}

      {/* Matchup widget */}
      <MatchupWidget data={data} />

      {/* Warnings */}
      {data.warnings.length > 0 && <div className="mt-2"><Warnings warnings={data.warnings} /></div>}

      {/* Starters — Yahoo-style large bold header */}
      <SectionHeader title={`Starters (${starterPairs.length})`} rightLabel="Points/Proj" />
      <PlayerSection>
        {starterPairs.map(({ label, player }) => (
          <PlayerCard key={player.player_id} player={player} slotLabel={label} />
        ))}
      </PlayerSection>

      {/* Close calls */}
      <CloseCallsSection data={data} />

      {/* Bench */}
      {data.bench.length > 0 && (
        <>
          <SectionHeader title={`Bench (${data.bench.length})`} rightLabel="Proj" />
          <PlayerSection>
            {data.bench.map((p) => (
              <PlayerCard key={p.player_id} player={p} slotLabel={p.position} />
            ))}
          </PlayerSection>
        </>
      )}

      <div
        className="text-center text-[11px] mt-8 pb-6 opacity-30"
        style={{ color: '#aeaeb2' }}
      >
        Euless Dragons · League 703668
      </div>
    </div>
  )
}
