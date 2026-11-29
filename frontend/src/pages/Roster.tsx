import { useEffect, useState } from 'react'
import { api } from '../api'
import { useWeek } from '../WeekContext'
import type { Player, RosterResponse } from '../types'
import { SkeletonCard } from '../components/SkeletonCard'
import { POS_COLOR, CONDENSED, HEADER, shortName, Headshot, PointsCol } from '../components/PlayerCard'

const SLOT_ORDER = ['QB', 'RB', 'WR', 'TE', 'K', 'DEF', 'DL', 'LB', 'DB', 'D']

const STATUS_BADGE: Record<string, { label: string; bg: string; color: string }> = {
  questionable: { label: 'Q',   bg: 'rgba(255,149,0,0.2)',  color: '#ff9500' },
  doubtful:     { label: 'D',   bg: 'rgba(255,59,48,0.2)',  color: '#ff3b30' },
  out:          { label: 'OUT', bg: 'rgba(255,59,48,0.2)',  color: '#ff3b30' },
  ir:           { label: 'IR',  bg: 'rgba(255,59,48,0.2)',  color: '#ff3b30' },
}

const STATUS_ROW_BG: Record<string, string> = {
  questionable: 'rgba(255,149,0,0.05)',
  doubtful:     'rgba(255,59,48,0.08)',
  out:          'rgba(255,59,48,0.08)',
  ir:           'rgba(255,59,48,0.08)',
}

type Sort = 'position' | 'projection'

function SegmentedControl({ sort, setSort }: { sort: Sort; setSort: (s: Sort) => void }) {
  return (
    <div className="flex rounded-lg p-0.5" style={{ background: '#2c2c2e' }}>
      {(['position', 'projection'] as Sort[]).map((s) => (
        <button
          key={s}
          onClick={() => setSort(s)}
          className="flex-1 text-[13px] font-semibold py-1.5 px-3 rounded-md transition-all capitalize"
          style={{
            background: sort === s ? '#1a1a1c' : 'transparent',
            color: sort === s ? '#ffffff' : '#636366',
          }}
        >
          {s}
        </button>
      ))}
    </div>
  )
}

function PlayerRow({ player, isStarter }: { player: Player; isStarter: boolean }) {
  const statusBadge = STATUS_BADGE[player.status]
  const rowBg = player.on_bye ? 'rgba(180,0,0,0.15)' : STATUS_ROW_BG[player.status]
  const posColor = POS_COLOR[player.position] ?? '#8e8e93'

  return (
    <div
      className="flex items-center px-3 py-2.5 gap-2"
      style={rowBg ? { backgroundColor: rowBg } : undefined}
    >
      {/* Starter dot */}
      <div className="w-5 shrink-0 flex justify-center">
        {isStarter && (
          <span className="w-1.5 h-1.5 rounded-full inline-block" style={{ background: '#6001d2' }} />
        )}
      </div>

      <Headshot player={player} size={44} />

      <div className="flex-1 min-w-0 pl-1">
        <div className="flex items-center gap-1.5">
          <span
            className="text-[15px] leading-tight truncate"
            style={{ ...CONDENSED, fontWeight: 800, color: '#ffffff', letterSpacing: '0.01em' }}
          >
            {shortName(player.player_name, player.position)}
          </span>
          {statusBadge && (
            <span
              className="text-[10px] font-bold px-1.5 py-0.5 shrink-0 leading-none"
              style={{ borderRadius: 4, backgroundColor: statusBadge.bg, color: statusBadge.color }}
            >
              {statusBadge.label}
            </span>
          )}
        </div>
        <div className="text-[11px] mt-0.5 truncate">
          {player.game_status ? (
            <span style={{ color: '#8e8e93' }}>{player.game_status}</span>
          ) : (
            <>
              <span className="font-semibold" style={{ color: posColor }}>{player.position}</span>
              {player.team && <span style={{ color: '#aeaeb2' }}> • {player.team}</span>}
              {player.opponent && <span style={{ color: '#aeaeb2' }}> • vs {player.opponent}</span>}
              {!isStarter && <span style={{ color: '#3a3a3c' }}> • bench</span>}
            </>
          )}
        </div>
        {player.on_bye ? (
          <div className="text-[10px] font-bold mt-0.5 tracking-wide" style={{ color: '#ff3b30' }}>
            NO GAME
          </div>
        ) : player.stats_line ? (
          <div className="text-[10px] mt-0.5 truncate" style={{ color: '#636366' }}>
            {player.stats_line}
          </div>
        ) : null}
      </div>

      <PointsCol actual={player.actual_points} projected={player.projected_points} onBye={player.on_bye} />
    </div>
  )
}

function GroupSection({ title, players, starterIds }: {
  title: string; players: Player[]; starterIds: Set<string>
}) {
  if (players.length === 0) return null
  return (
    <section className="mb-4">
      <div className="flex items-baseline justify-between px-4 pt-4 pb-2">
        <h2 className="text-[18px] text-white" style={{ ...HEADER }}>
          {title} <span className="text-[14px]" style={{ color: '#aeaeb2' }}>({players.length})</span>
        </h2>
      </div>
      <div className="mx-4 rounded-xl overflow-hidden yf-rows" style={{ background: '#1a1a1c' }}>
        {players.map((p) => (
          <PlayerRow key={p.player_id} player={p} isStarter={starterIds.has(p.player_id)} />
        ))}
      </div>
    </section>
  )
}

export function RosterPage() {
  const [data, setData] = useState<RosterResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [sort, setSort] = useState<Sort>('position')
  const { week } = useWeek()

  useEffect(() => {
    if (week == null) return
    setLoading(true)
    setError(null)
    api.roster(week)
      .then(setData)
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false))
  }, [week])

  if (loading) {
    return (
      <div className="max-w-lg mx-auto py-5">
        <div className="h-8 w-40 mx-4 rounded animate-pulse mb-5" style={{ background: '#1a1a1c' }} />
        <div className="mx-4 rounded-xl overflow-hidden yf-rows" style={{ background: '#1a1a1c' }}>
          {Array.from({ length: 8 }).map((_, i) => <SkeletonCard key={i} />)}
        </div>
      </div>
    )
  }
  if (error || !data) {
    return (
      <div className="max-w-lg mx-auto px-4 py-16 text-center">
        <div className="text-[17px] font-semibold text-white">Failed to load roster</div>
        <div className="text-[14px] mt-1" style={{ color: '#aeaeb2' }}>{error}</div>
      </div>
    )
  }

  const starterIds = new Set(data.starter_ids)

  return (
    <div className="max-w-lg mx-auto py-4">
      <div className="flex items-center justify-between px-4 pb-3">
        <div>
          <h1 className="text-[20px] text-white" style={{ ...HEADER }}>
            PLAYERS
          </h1>
          <p className="text-[11px] mt-0.5" style={{ color: '#aeaeb2' }}>
            Week {data.week} · {data.players.length} players
          </p>
        </div>
        <SegmentedControl sort={sort} setSort={setSort} />
      </div>

      {/* Legend */}
      <div className="flex items-center gap-4 px-4 pb-3 text-[11px]" style={{ color: '#aeaeb2' }}>
        <span className="flex items-center gap-1.5">
          <span className="w-1.5 h-1.5 rounded-full inline-block" style={{ background: '#6001d2' }} />
          Starting
        </span>
        <span style={{ color: '#ff9500', fontWeight: 700 }}>Q</span><span>Questionable</span>
        <span style={{ color: '#ff3b30', fontWeight: 700 }}>OUT</span><span>Out/IR</span>
      </div>

      {sort === 'position' ? (
        SLOT_ORDER.map((pos) => {
          const players = data.players
            .filter((p) => p.position === pos)
            .sort((a, b) => {
              const aS = starterIds.has(a.player_id) ? 0 : 1
              const bS = starterIds.has(b.player_id) ? 0 : 1
              return aS !== bS ? aS - bS : (b.projected_points ?? 0) - (a.projected_points ?? 0)
            })
          return <GroupSection key={pos} title={pos} players={players} starterIds={starterIds} />
        })
      ) : (
        <section>
          <div className="px-4 pt-3 pb-2">
            <h2 className="text-[18px] text-white" style={{ ...HEADER }}>All Players</h2>
          </div>
          <div className="mx-4 rounded-xl overflow-hidden yf-rows" style={{ background: '#1a1a1c' }}>
            {[...data.players]
              .sort((a, b) => (b.projected_points ?? 0) - (a.projected_points ?? 0))
              .map((p) => (
                <PlayerRow key={p.player_id} player={p} isStarter={starterIds.has(p.player_id)} />
              ))}
          </div>
        </section>
      )}
    </div>
  )
}
