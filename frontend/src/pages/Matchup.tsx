import { useEffect, useState } from 'react'
import { api } from '../api'
import { useWeek } from '../WeekContext'
import type { MatchupPlayersResponse, Player } from '../types'
import { SkeletonCard } from '../components/SkeletonCard'
import { POS_COLOR, CONDENSED, HEADER, shortName } from '../components/PlayerCard'

const SLOT_ORDER = ['QB', 'RB', 'WR', 'TE', 'K', 'DEF', 'D', 'DL', 'LB', 'DB'] as const

const STATUS_BADGE: Record<string, { label: string; bg: string; color: string }> = {
  questionable: { label: 'Q',   bg: 'rgba(255,149,0,0.2)',  color: '#ff9500' },
  doubtful:     { label: 'D',   bg: 'rgba(255,59,48,0.2)',  color: '#ff3b30' },
  out:          { label: 'OUT', bg: 'rgba(255,59,48,0.2)',  color: '#ff3b30' },
  ir:           { label: 'IR',  bg: 'rgba(255,59,48,0.2)',  color: '#ff3b30' },
}

// Only count starters' points — bench doesn't contribute to matchup score
function starterActual(players: Player[]) {
  return players
    .filter((p) => p.is_starter !== false)
    .reduce((s, p) => s + (p.actual_points ?? 0), 0)
}
function starterProjected(players: Player[]) {
  return players
    .filter((p) => p.is_starter !== false)
    .reduce((s, p) => s + (p.projected_points ?? 0), 0)
}

/** Head-to-head score card — team names on top, big scores, colored win bar */
function MatchupHeader({ data }: { data: MatchupPlayersResponse }) {
  const myActual  = starterActual(data.my_players)
  const oppActual = starterActual(data.opponent_players)
  const myScore   = myActual > 0 ? myActual : starterProjected(data.my_players)
  const oppScore  = oppActual > 0 ? oppActual : data.matchup.opponent_projected

  const total = myScore + oppScore
  const myPct = total > 0 ? (myScore / total) * 100 : 50
  const diff  = myScore - oppScore
  const ahead = diff >= 0
  const isLive = myActual > 0 || oppActual > 0

  return (
    <div className="px-4 pt-4 pb-5 mb-3" style={{ background: '#1a1a1c' }}>
      {/* Week label */}
      <div
        className="text-center text-[11px] font-semibold mb-3 tracking-widest"
        style={{ ...CONDENSED, color: '#8e8e93' }}
      >
        WEEK {data.week} · {data.season}
      </div>

      {/* Team names — prominent white at the top */}
      <div className="flex items-center justify-between mb-3">
        <div className="text-[20px] leading-none" style={{ ...HEADER, color: '#ffffff' }}>
          SNAKE EYES
        </div>
        <div
          className="text-[20px] leading-none text-right flex-1 ml-3 truncate"
          style={{ ...HEADER, color: '#d0d0d5' }}
        >
          {data.opponent_name.toUpperCase()}
        </div>
      </div>

      {/* Scores row */}
      <div className="flex items-center justify-between">
        <div className="text-[42px] leading-none tabular-nums" style={{ ...CONDENSED, fontWeight: 800, color: '#ffffff' }}>
          {myScore.toFixed(2)}
        </div>

        {/* Center diff pill */}
        <div className="flex flex-col items-center px-2">
          <div
            className="text-[13px] font-bold px-3 py-1 rounded-full tabular-nums"
            style={{
              ...CONDENSED,
              background: ahead ? 'rgba(52,199,89,0.15)' : 'rgba(255,59,48,0.15)',
              color: ahead ? '#34c759' : '#ff3b30',
            }}
          >
            {ahead ? '+' : ''}{diff.toFixed(2)}
          </div>
          <div className="text-[9px] font-semibold mt-1 tracking-widest" style={{ color: '#8e8e93' }}>
            {isLive ? 'LIVE' : 'PROJ'}
          </div>
        </div>

        <div className="text-[42px] leading-none tabular-nums text-right" style={{ ...CONDENSED, fontWeight: 800, color: '#d0d0d5' }}>
          {oppScore.toFixed(2)}
        </div>
      </div>

      {/* Win bar — percentages inline on same row */}
      <div className="mt-5 flex items-center gap-2">
        <span
          className="text-[11px] font-bold tabular-nums shrink-0"
          style={{ ...CONDENSED, color: ahead ? '#34c759' : '#ff3b30' }}
        >
          {myPct.toFixed(0)}%
        </span>
        <div className="flex-1 h-2 rounded-full overflow-hidden" style={{ background: 'rgba(255,255,255,0.08)' }}>
          <div
            className="h-full rounded-full transition-all duration-700"
            style={{ width: `${myPct}%`, background: ahead ? '#34c759' : '#ff3b30' }}
          />
        </div>
        <span
          className="text-[11px] font-bold tabular-nums shrink-0"
          style={{ ...CONDENSED, color: ahead ? '#636366' : '#ff3b30' }}
        >
          {(100 - myPct).toFixed(0)}%
        </span>
      </div>
    </div>
  )
}

/** Center position pill — shows BN for bench rows */
function PosPill({ position, isBench }: { position: string; isBench: boolean }) {
  if (isBench) {
    return (
      <div
        className="shrink-0 w-9 h-6 flex items-center justify-center rounded-md"
        style={{ background: 'rgba(99,99,102,0.15)', border: '1px solid rgba(99,99,102,0.3)' }}
      >
        <span className="text-[10px]" style={{ ...CONDENSED, fontWeight: 800, color: '#636366' }}>BN</span>
      </div>
    )
  }
  const color = POS_COLOR[position] ?? '#8e8e93'
  return (
    <div
      className="shrink-0 w-9 h-6 flex items-center justify-center rounded-md"
      style={{ background: `${color}22`, border: `1px solid ${color}55` }}
    >
      <span className="text-[10px]" style={{ ...CONDENSED, fontWeight: 800, color }}>{position}</span>
    </div>
  )
}

/** One player cell — 2-line layout: [name · actual] on row 1, [pos•team · projected] on row 2
 *  Left side: name left-aligned, numbers right-aligned
 *  Right side: numbers left-aligned (near pos pill), name right-aligned
 */
function PlayerCell({ player, side }: { player: Player | null; side: 'left' | 'right' }) {
  if (!player) return <div className="flex-1" />

  const statusBadge = STATUS_BADGE[player.status]
  const posColor    = POS_COLOR[player.position] ?? '#8e8e93'
  const hasActual   = !player.on_bye && player.actual_points != null && player.actual_points > 0
  const actualStr   = hasActual ? player.actual_points!.toFixed(2) : '—'
  const projStr     = !player.on_bye && player.projected_points > 0 ? player.projected_points.toFixed(2) : ''
  const nameStr     = shortName(player.player_name, player.position)

  const nameEl = (
    <span style={{ ...CONDENSED, fontWeight: 800, fontSize: 13, color: '#ffffff' }}>
      {nameStr}
      {statusBadge && (
        <span
          className="ml-1 text-[9px] font-bold px-1 py-0.5 rounded"
          style={{ backgroundColor: statusBadge.bg, color: statusBadge.color }}
        >
          {statusBadge.label}
        </span>
      )}
    </span>
  )

  const actualEl = (
    <span className="tabular-nums shrink-0" style={{ ...CONDENSED, fontWeight: 800, fontSize: 13, color: '#ffffff' }}>
      {actualStr}
    </span>
  )

  const posTeamEl = (
    <span className="truncate" style={{ fontSize: 10 }}>
      <span style={{ ...CONDENSED, fontWeight: 700, color: posColor }}>{player.position}</span>
      {player.team && <span style={{ color: '#aeaeb2' }}> • {player.team}</span>}
    </span>
  )

  const projEl = projStr ? (
    <span className="tabular-nums shrink-0" style={{ ...CONDENSED, fontWeight: 700, fontSize: 11, color: '#8e8e93' }}>
      {projStr}
    </span>
  ) : null

  if (side === 'left') {
    return (
      <div className="flex-1 min-w-0">
        {/* Row 1: name (left) · actual (right) — same size */}
        <div className="flex items-baseline justify-between gap-1">
          <span className="truncate min-w-0">{nameEl}</span>
          {actualEl}
        </div>
        {/* Row 2: pos•team (left) · projected (right) */}
        <div className="flex items-baseline justify-between gap-1" style={{ marginTop: 1 }}>
          {posTeamEl}
          {projEl}
        </div>
        {player.on_bye ? (
          <div style={{ fontSize: 9, marginTop: 1, fontWeight: 700, color: '#ff3b30' }}>NO GAME</div>
        ) : player.game_status ? (
          <div className="truncate" style={{ fontSize: 9, marginTop: 1, color: '#aeaeb2' }}>
            {player.game_status}
          </div>
        ) : null}
      </div>
    )
  }

  return (
    <div className="flex-1 min-w-0">
      {/* Row 1: actual (left, near pos pill) · name (right) */}
      <div className="flex items-baseline justify-between gap-1">
        {actualEl}
        <span className="truncate min-w-0 text-right">{nameEl}</span>
      </div>
      {/* Row 2: projected (left) · pos•team (right) */}
      <div className="flex items-baseline justify-between gap-1" style={{ marginTop: 1 }}>
        {projEl}
        <span className="truncate text-right" style={{ fontSize: 10 }}>
          {player.team && <span style={{ color: '#aeaeb2' }}>{player.team} • </span>}
          <span style={{ ...CONDENSED, fontWeight: 700, color: posColor }}>{player.position}</span>
        </span>
      </div>
      {player.on_bye ? (
        <div className="text-right" style={{ fontSize: 9, marginTop: 1, fontWeight: 700, color: '#ff3b30' }}>NO GAME</div>
      ) : player.game_status ? (
        <div className="truncate text-right" style={{ fontSize: 9, marginTop: 1, color: '#aeaeb2' }}>
          {player.game_status}
        </div>
      ) : null}
    </div>
  )
}

/** Side-by-side rows: starters first (dark bg), bench last (lighter bg) */
function MatchupPlayerRows({ data }: { data: MatchupPlayersResponse }) {
  type Row = { slot: string; mine: Player | null; opp: Player | null; isBench: boolean }

  function buildStarterRows(myPlayers: Player[], oppPlayers: Player[]): Row[] {
    // Match starters by position slot — 1 QB vs 1 QB, 2 RBs vs 2 RBs, etc.
    const myStarters  = myPlayers.filter((p) => p.is_starter !== false)
    const oppStarters = oppPlayers.filter((p) => p.is_starter !== false)

    const myBySlot: Record<string, Player[]>  = {}
    const oppBySlot: Record<string, Player[]> = {}
    for (const p of myStarters)  (myBySlot[p.position]  ??= []).push(p)
    for (const p of oppStarters) (oppBySlot[p.position] ??= []).push(p)

    const slots   = new Set([...Object.keys(myBySlot), ...Object.keys(oppBySlot)])
    const ordered = SLOT_ORDER.filter((s) => slots.has(s))
    const rows: Row[] = []

    for (const slot of ordered) {
      const mine = myBySlot[slot] ?? []
      const opp  = oppBySlot[slot] ?? []
      const len  = Math.max(mine.length, opp.length)
      for (let i = 0; i < len; i++) {
        rows.push({ slot, mine: mine[i] ?? null, opp: opp[i] ?? null, isBench: false })
      }
    }
    return rows
  }

  function buildBenchRows(myPlayers: Player[], oppPlayers: Player[]): Row[] {
    // Bench: pair by index — avoids gaps from position mismatches
    const myBench  = myPlayers.filter((p) => p.is_starter === false)
    const oppBench = oppPlayers.filter((p) => p.is_starter === false)
    const len = Math.max(myBench.length, oppBench.length)
    return Array.from({ length: len }, (_, i) => ({
      slot: (myBench[i] ?? oppBench[i])?.position ?? '',
      mine: myBench[i] ?? null,
      opp:  oppBench[i] ?? null,
      isBench: true,
    }))
  }

  const starterRows = buildStarterRows(data.my_players, data.opponent_players)
  const benchRows   = buildBenchRows(data.my_players, data.opponent_players)

  const renderRow = (row: Row, i: number) => (
    <div
      key={`${row.slot}-${row.isBench ? 'b' : 's'}-${i}`}
      className="flex items-center px-3 py-2 gap-2"
      style={{
        background: row.isBench ? '#222224' : '#1a1a1c',
        borderTop: '0.5px solid rgba(255,255,255,0.05)',
      }}
    >
      <div
        className="flex-1 min-w-0 rounded-md"
        style={row.mine?.on_bye ? { background: 'rgba(180,0,0,0.20)', padding: '4px 8px' } : undefined}
      >
        <PlayerCell player={row.mine} side="left" />
      </div>
      <div className="mx-1 shrink-0">
        <PosPill position={row.slot} isBench={row.isBench} />
      </div>
      <div
        className="flex-1 min-w-0 rounded-md"
        style={row.opp?.on_bye ? { background: 'rgba(180,0,0,0.20)', padding: '4px 8px' } : undefined}
      >
        <PlayerCell player={row.opp} side="right" />
      </div>
    </div>
  )

  return (
    <div className="overflow-hidden">
      {/* Column headers */}
      <div
        className="flex items-center px-3 py-2"
        style={{ background: '#141416', borderBottom: '0.5px solid rgba(255,255,255,0.08)' }}
      >
        <div className="flex-1 text-left text-[12px] pl-0" style={{ ...CONDENSED, fontWeight: 800, color: '#ffffff' }}>
          SNAKE EYES
        </div>
        <div className="w-9 mx-2 shrink-0" />
        <div className="flex-1 text-right text-[12px] pr-0 truncate" style={{ ...CONDENSED, fontWeight: 800, color: '#d0d0d5' }}>
          {data.opponent_name.toUpperCase()}
        </div>
      </div>

      {/* Starters */}
      {starterRows.map((row, i) => renderRow(row, i))}

      {/* Bench divider */}
      {benchRows.length > 0 && (
        <div
          className="px-3 py-1.5 text-[10px] font-semibold tracking-widest"
          style={{ ...CONDENSED, background: '#1e1e20', color: '#8e8e93', borderTop: '0.5px solid rgba(255,255,255,0.1)' }}
        >
          BENCH
        </div>
      )}

      {/* Bench rows */}
      {benchRows.map((row, i) => renderRow(row, i))}
    </div>
  )
}

export function MatchupPage() {
  const [data, setData] = useState<MatchupPlayersResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const { week } = useWeek()

  useEffect(() => {
    if (week == null) return
    setLoading(true)
    setError(null)
    api.matchupPlayers(week)
      .then(setData)
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false))
  }, [week])

  if (loading) {
    return (
      <div className="max-w-lg mx-auto py-4">
        <div className="h-44 mx-4 rounded-xl animate-pulse mb-4" style={{ background: '#1a1a1c' }} />
        <div className="mx-4 rounded-xl overflow-hidden yf-rows" style={{ background: '#1a1a1c' }}>
          {Array.from({ length: 9 }).map((_, i) => <SkeletonCard key={i} />)}
        </div>
      </div>
    )
  }
  if (error || !data) {
    return (
      <div className="max-w-lg mx-auto px-4 py-16 text-center">
        <div className="text-[17px] font-semibold text-white">Failed to load matchup</div>
        <div className="text-[14px] mt-1" style={{ color: '#aeaeb2' }}>{error}</div>
      </div>
    )
  }

  return (
    <div className="max-w-lg mx-auto">
      <MatchupHeader data={data} />

      <div className="flex items-baseline justify-between px-4 pt-3 pb-2">
        <h2 className="text-[18px] text-white" style={{ ...HEADER }}>
          MATCHUP
        </h2>
        <span className="text-[11px]" style={{ color: '#aeaeb2' }}>Actual / Proj</span>
      </div>

      <MatchupPlayerRows data={data} />
    </div>
  )
}
