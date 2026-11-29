import { useState } from 'react'
import type { Player } from '../types'

// Yahoo position badge colors
export const POS_COLOR: Record<string, string> = {
  QB:  '#4a90e2',
  RB:  '#34c759',
  WR:  '#ff9500',
  TE:  '#af52de',
  K:   '#8e8e93',
  DEF: '#ff3b30',
  D:   '#ff3b30',
  DL:  '#4a90e2',
  LB:  '#34c759',
  DB:  '#ff9500',
}

// Shared Barlow Condensed style — use everywhere player names appear
export const CONDENSED: React.CSSProperties = {
  fontFamily: '"Roboto Condensed", "Arial Narrow", sans-serif',
  fontWeight: 700,
}

// Afacad Flux — used for page-level headers (team names, section titles)
export const HEADER: React.CSSProperties = {
  fontFamily: '"Afacad Flux", "Roboto Condensed", sans-serif',
  fontWeight: 800,
}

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

/** "Patrick Mahomes" → "P. MAHOMES" */
export function shortName(fullName: string, position: string): string {
  const skip = new Set(['Jr.', 'Jr', 'Sr.', 'Sr', 'II', 'III', 'IV', 'V'])
  if (['DEF', 'D', 'DL', 'LB', 'DB'].includes(position)) return fullName.toUpperCase()
  const parts = fullName.trim().split(' ').filter((p) => !skip.has(p))
  if (parts.length < 2) return fullName.toUpperCase()
  return `${parts[0][0]}. ${parts.slice(1).join(' ')}`.toUpperCase()
}

/** Shared headshot — 48 × 48 rounded square, Yahoo CDN cutout images */
export function Headshot({ player, size = 48 }: { player: Player; size?: number }) {
  const [failed, setFailed] = useState(false)
  const initials = player.player_name
    .split(' ')
    .map((w) => w[0] ?? '')
    .join('')
    .slice(0, 2)
    .toUpperCase()
  const radius = Math.round(size * 0.21)

  return (
    <div
      className="shrink-0 overflow-hidden"
      style={{
        width: size,
        height: size,
        borderRadius: radius,
        background: player.team_color ? `${player.team_color}33` : '#2c2c2e',
      }}
    >
      {player.headshot_url && !failed ? (
        <img
          src={player.headshot_url}
          alt={player.player_name}
          onError={() => setFailed(true)}
          className="w-full h-full object-cover object-top"
        />
      ) : (
        <div
          className="w-full h-full flex items-center justify-center font-bold text-white"
          style={{
            fontSize: Math.round(size * 0.27),
            background: player.team_color ?? '#3a3a3c',
          }}
        >
          {initials}
        </div>
      )}
    </div>
  )
}

/** Plain colored slot text — no border box, matches Yahoo Team view */
export function SlotLabel({ slot, position, size = 32 }: { slot: string; position: string; size?: number }) {
  const color = POS_COLOR[position] ?? '#8e8e93'
  return (
    <div className="shrink-0 flex items-center justify-center" style={{ width: size }}>
      <span
        className="text-[11px] leading-none tracking-wide"
        style={{ ...CONDENSED, fontWeight: 800, color }}
      >
        {slot}
      </span>
    </div>
  )
}

/** Points column: actual on top (white/large), projected below (green) — exact Yahoo style */
export function PointsCol({
  actual,
  projected,
  gainLabel,
  gainColor,
  onBye,
}: {
  actual?: number | null
  projected?: number | null
  gainLabel?: string
  gainColor?: string
  onBye?: boolean
}) {
  const hasActual = !onBye && actual != null && actual > 0
  return (
    <div className="shrink-0 text-right" style={{ minWidth: 46 }}>
      <div className="text-[20px] font-bold text-white leading-none tabular-nums">
        {hasActual ? actual!.toFixed(2) : '—'}
      </div>
      {gainLabel != null ? (
        <div className="text-[12px] font-bold mt-0.5 leading-none tabular-nums" style={{ color: gainColor ?? '#636366' }}>
          {gainLabel}
        </div>
      ) : (
        <div
          className="text-[13px] font-semibold mt-0.5 leading-none tabular-nums"
          style={{ color: !onBye && projected != null && projected > 0 ? '#34c759' : '#636366' }}
        >
          {!onBye && projected != null ? projected.toFixed(2) : '—'}
        </div>
      )}
    </div>
  )
}

interface Props {
  player: Player
  slotLabel: string
}

export function PlayerCard({ player, slotLabel }: Props) {
  const statusBadge = STATUS_BADGE[player.status]
  const rowBg = player.on_bye ? 'rgba(180,0,0,0.15)' : STATUS_ROW_BG[player.status]
  const posColor = POS_COLOR[player.position] ?? '#8e8e93'

  return (
    <div
      className="flex items-center px-3 py-2.5 gap-2"
      style={rowBg ? { backgroundColor: rowBg } : undefined}
    >
      <SlotLabel slot={slotLabel} position={player.position} />
      <Headshot player={player} size={48} />

      <div className="flex-1 min-w-0 pl-1">
        {/* Row 1: name + status badge */}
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
        {/* Row 2: game status (if played/upcoming) OR pos•team•opp */}
        <div className="text-[11px] mt-0.5 truncate">
          {player.game_status ? (
            <span style={{ color: '#8e8e93' }}>{player.game_status}</span>
          ) : (
            <>
              <span className="font-semibold" style={{ color: posColor }}>{player.position}</span>
              {player.team && <span style={{ color: '#636366' }}> • {player.team}</span>}
              {player.opponent && <span style={{ color: '#636366' }}> • vs {player.opponent}</span>}
            </>
          )}
        </div>
        {/* Row 3: NO GAME label for bye week, or stats line */}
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
