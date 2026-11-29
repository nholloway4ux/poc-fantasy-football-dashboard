import { useEffect, useState } from 'react'
import { api } from '../api'
import type { WaiversResponse, WaiverRecommendation, Player } from '../types'
import { SkeletonCard } from '../components/SkeletonCard'
import { POS_COLOR, CONDENSED, HEADER, shortName, Headshot } from '../components/PlayerCard'

const POSITION_FILTERS = ['All', 'QB', 'RB', 'WR', 'TE', 'K', 'DEF'] as const
type PositionFilter = (typeof POSITION_FILTERS)[number]

const STATUS_BADGE: Record<string, { label: string; bg: string; color: string }> = {
  questionable: { label: 'Q',   bg: 'rgba(255,149,0,0.2)',  color: '#ff9500' },
  out:          { label: 'OUT', bg: 'rgba(255,59,48,0.2)',  color: '#ff3b30' },
  ir:           { label: 'IR',  bg: 'rgba(255,59,48,0.2)',  color: '#ff3b30' },
}

function PlayerRow({
  player,
  action,
  gain,
}: {
  player: Player
  action: 'add' | 'drop'
  gain?: number
}) {
  const statusBadge = STATUS_BADGE[player.status]
  const posColor = POS_COLOR[player.position] ?? '#8e8e93'

  return (
    <div className="flex items-center px-3 py-2.5 gap-2">
      {/* Add/Drop label */}
      <div className="w-9 shrink-0 text-center">
        <span
          className="text-[10px] font-bold leading-none"
          style={{ ...CONDENSED, color: action === 'add' ? '#34c759' : '#ff3b30' }}
        >
          {action === 'add' ? '+ ADD' : '– DROP'}
        </span>
      </div>

      <Headshot player={player} size={40} />

      {/* Info */}
      <div className="flex-1 min-w-0 pl-1">
        <div className="flex items-center gap-1.5">
          <span
            className="text-[15px] leading-tight truncate"
            style={{ ...CONDENSED, fontWeight: 800, color: '#ffffff' }}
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
          <span className="font-semibold" style={{ color: posColor }}>{player.position}</span>
          {player.team && <span style={{ color: '#aeaeb2' }}> • {player.team}</span>}
          {player.opponent && <span style={{ color: '#aeaeb2' }}> • vs {player.opponent}</span>}
        </div>
      </div>

      {/* Score */}
      <div className="shrink-0 text-right" style={{ minWidth: 46 }}>
        <div className="text-[18px] font-bold text-white leading-none tabular-nums" style={CONDENSED}>
          {player.projected_points > 0 ? player.projected_points.toFixed(2) : '—'}
        </div>
        {action === 'add' && gain != null ? (
          <div
            className="text-[12px] font-bold mt-0.5 leading-none tabular-nums"
            style={{ color: gain >= 5 ? '#34c759' : gain >= 2 ? '#ff9500' : '#aeaeb2' }}
          >
            {gain >= 0 ? '+' : ''}{gain.toFixed(1)}
          </div>
        ) : (
          <div className="text-[11px] mt-0.5 leading-none font-semibold" style={{ color: '#636366' }}>PROJ</div>
        )}
      </div>
    </div>
  )
}

function RecommendationCard({ rec }: { rec: WaiverRecommendation }) {
  return (
    <div className="mx-4 rounded-xl overflow-hidden yf-rows mb-3" style={{ background: '#1a1a1c' }}>
      <PlayerRow player={rec.add} action="add" gain={rec.gain} />
      {rec.drop && <PlayerRow player={rec.drop} action="drop" />}
    </div>
  )
}

export function WaiversPage() {
  const [data, setData] = useState<WaiversResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState<PositionFilter>('All')

  useEffect(() => {
    api.waivers()
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="max-w-lg mx-auto py-5 space-y-3">
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="mx-4 rounded-xl overflow-hidden yf-rows" style={{ background: '#1c1c1e' }}>
            <SkeletonCard /><SkeletonCard />
          </div>
        ))}
      </div>
    )
  }
  if (error || !data) {
    return (
      <div className="max-w-lg mx-auto px-4 py-16 text-center">
        <div className="text-[17px] font-semibold text-white">Failed to load waiver wire</div>
        <div className="text-[14px] mt-1" style={{ color: '#aeaeb2' }}>{error}</div>
      </div>
    )
  }

  const filtered =
    filter === 'All'
      ? data.recommendations
      : data.recommendations.filter((r) => r.add.position === filter)

  const available = new Set(data.recommendations.map((r) => r.add.position))

  return (
    <div className="max-w-lg mx-auto py-5">
      <div className="flex items-baseline justify-between px-4 mb-4">
        <div>
          <h1 className="text-[20px] text-white" style={{ ...HEADER }}>ADD / DROP</h1>
          <p className="text-[12px] mt-0.5" style={{ color: '#aeaeb2' }}>
            Week {data.week} · {data.recommendations.length} recommendations
          </p>
        </div>
      </div>

      {/* Position filter pills */}
      <div className="flex gap-2 overflow-x-auto px-4 pb-1 mb-4 scrollbar-none">
        {POSITION_FILTERS.map((pos) => {
          const hasData = pos === 'All' || available.has(pos)
          const active = filter === pos
          return (
            <button
              key={pos}
              onClick={() => setFilter(pos)}
              disabled={!hasData}
              className="shrink-0 text-[13px] font-semibold px-4 py-1.5 rounded-full transition-colors"
              style={{
                background: active ? '#6001d2' : '#1c1c1e',
                color: active ? '#fff' : hasData ? '#aeaeb2' : '#3a3a3c',
              }}
            >
              {pos}
            </button>
          )
        })}
      </div>

      {filtered.length === 0 ? (
        <div className="text-center py-16 text-[15px]" style={{ color: '#636366' }}>
          No recommendations for {filter}
        </div>
      ) : (
        filtered.map((rec, i) => (
          <RecommendationCard key={`${rec.add.player_id}-${i}`} rec={rec} />
        ))
      )}
    </div>
  )
}
