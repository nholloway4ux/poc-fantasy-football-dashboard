import { useEffect, useState } from 'react'
import { api } from '../api'
import type { BacktestResponse, BacktestWeek } from '../types'
import { SkeletonCard } from '../components/SkeletonCard'
import { CONDENSED, HEADER } from '../components/PlayerCard'

const CHART_H = 160
const BAR_W = 16

function BarChart({ weeks }: { weeks: BacktestWeek[] }) {
  if (weeks.length === 0) return null

  const maxPts = Math.max(...weeks.map((w) => w.optimal_points), 1)
  const GROUP_W = BAR_W * 2 + 4
  const STEP = GROUP_W + 14
  const chartW = weeks.length * STEP + 24

  return (
    <div className="overflow-x-auto scrollbar-none">
      <svg width={chartW} height={CHART_H + 36} className="block" style={{ minWidth: '100%' }}>
        {/* Gridlines */}
        {[0, 50, 100, 150].map((v) => {
          if (v > maxPts * 1.1) return null
          const y = CHART_H - (v / (maxPts * 1.1)) * CHART_H
          return (
            <g key={v}>
              <line x1={18} x2={chartW - 4} y1={y} y2={y} stroke="rgba(60,60,67,0.4)" strokeWidth={0.5} />
              <text x={16} y={y + 3.5} fill="#636366" fontSize={8} textAnchor="end">{v}</text>
            </g>
          )
        })}

        {weeks.map((w, i) => {
          const x = 20 + i * STEP
          const optH = Math.max(2, (w.optimal_points / (maxPts * 1.1)) * CHART_H)
          const appH = Math.max(2, (w.model_points / (maxPts * 1.1)) * CHART_H)
          const effColor = w.efficiency >= 90 ? '#34c759' : w.efficiency >= 75 ? '#ff9500' : '#ff3b30'

          return (
            <g key={w.week}>
              {/* Optimal bar */}
              <rect x={x} y={CHART_H - optH} width={BAR_W} height={optH} rx={3} fill="#3a3a3c" />
              {/* Model bar */}
              <rect x={x + BAR_W + 4} y={CHART_H - appH} width={BAR_W} height={appH} rx={3} fill="#6001d2" />
              {/* Efficiency % */}
              <text
                x={x + BAR_W + 2}
                y={CHART_H - Math.max(optH, appH) - 5}
                fill={effColor}
                fontSize={8}
                fontWeight="bold"
                textAnchor="middle"
              >
                {w.efficiency.toFixed(0)}%
              </text>
              {/* Week label */}
              <text x={x + BAR_W + 2} y={CHART_H + 13} fill="#636366" fontSize={9} textAnchor="middle">
                W{w.week}
              </text>
            </g>
          )
        })}
      </svg>

      <div className="flex items-center gap-4 mt-2 px-1 text-[12px] text-yf-tertiary">
        <span className="flex items-center gap-1.5">
          <span className="w-3 h-3 rounded-sm bg-yf-raised inline-block" /> Optimal
        </span>
        <span className="flex items-center gap-1.5">
          <span className="w-3 h-3 rounded-sm bg-yf-purple inline-block" /> App Pick
        </span>
      </div>
    </div>
  )
}

function StatCard({ label, value, sub, valueColor }: {
  label: string; value: string; sub?: string; valueColor?: string
}) {
  return (
    <div className="px-4 py-3.5 flex-1 min-w-0 rounded-xl" style={{ background: '#1c1c1e' }}>
      <div className="text-[22px] font-bold leading-none tabular-nums" style={{ color: valueColor ?? '#ffffff' }}>
        {value}
      </div>
      <div className="text-[11px] mt-1 leading-snug" style={{ color: '#636366' }}>{label}</div>
      {sub && <div className="text-[10px] mt-0.5 leading-snug" style={{ color: '#48484a' }}>{sub}</div>}
    </div>
  )
}

function WeekRow({ week, isExpanded, onToggle }: {
  week: BacktestWeek
  isExpanded: boolean
  onToggle: () => void
}) {
  const effColor =
    week.efficiency >= 90 ? 'text-yf-green' :
    week.efficiency >= 75 ? 'text-yf-orange' : 'text-yf-red'

  const left = Math.round((week.optimal_points - week.model_points) * 100) / 100

  return (
    <div className="bg-yf-card rounded-xl overflow-hidden">
      <button onClick={onToggle} className="w-full flex items-center gap-3 px-4 py-3.5 text-left">
        <span className="text-[13px] font-semibold text-yf-secondary w-8 shrink-0">
          W{week.week}
        </span>

        {/* Mini progress bar */}
        <div className="flex-1 h-1.5 rounded-full overflow-hidden bg-yf-raised">
          <div
            className="bg-yf-purple h-full rounded-full"
            style={{ width: `${Math.min(100, (week.model_points / week.optimal_points) * 100)}%` }}
          />
        </div>

        <span className={`text-[15px] font-bold shrink-0 tabular-nums ${effColor}`}>
          {week.efficiency.toFixed(1)}%
        </span>
        <span className="text-[13px] text-yf-tertiary shrink-0 tabular-nums">
          {week.model_points.toFixed(1)}<span className="text-yf-tertiary mx-0.5">/</span>{week.optimal_points.toFixed(1)}
        </span>
        {left > 0.5 && (
          <span className="text-[12px] text-yf-red shrink-0 tabular-nums">−{left.toFixed(1)}</span>
        )}
        <span className="text-yf-tertiary text-[11px] ml-1">{isExpanded ? '▲' : '▼'}</span>
      </button>

      {isExpanded && (
        <div className="px-4 pb-4 pt-0 border-t border-yf-raised/40 space-y-4">
          {/* Starter comparison */}
          <div className="grid grid-cols-2 gap-4 mt-3 text-[12px]">
            <div>
              <div className="text-[10px] font-bold text-yf-purple uppercase tracking-widest mb-2">
                App Pick
              </div>
              <div className="space-y-1.5">
                {week.model_starters.map((s, i) => (
                  <div key={i} className="flex items-center justify-between gap-2">
                    <span className="text-yf-tertiary w-7 shrink-0 text-[11px]">{s.slot}</span>
                    <span className="text-yf-secondary flex-1 truncate">{s.player_name}</span>
                    <span className={`font-semibold shrink-0 tabular-nums ${
                      s.actual > s.projected ? 'text-yf-green' : 'text-yf-secondary'
                    }`}>
                      {s.actual.toFixed(1)}
                    </span>
                  </div>
                ))}
              </div>
            </div>
            <div>
              <div className="text-[10px] font-bold text-yf-tertiary uppercase tracking-widest mb-2">
                Optimal
              </div>
              <div className="space-y-1.5">
                {week.optimal_starters.map((s, i) => (
                  <div key={i} className="flex items-center justify-between gap-2">
                    <span className="text-yf-tertiary w-7 shrink-0 text-[11px]">{s.slot}</span>
                    <span className="text-yf-secondary flex-1 truncate">{s.player_name}</span>
                    <span className="font-semibold text-yf-secondary shrink-0 tabular-nums">
                      {s.actual.toFixed(1)}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>

          {week.misses.length > 0 && (
            <div>
              <div className="text-[10px] font-bold text-yf-red uppercase tracking-widest mb-2">
                Left on Bench
              </div>
              <div className="flex flex-wrap gap-1.5">
                {week.misses.map((m, i) => (
                  <span
                    key={i}
                    className="text-[11px] bg-yf-red/10 text-yf-red px-2.5 py-1 rounded-full"
                  >
                    {m.player_name} · {m.actual_pts.toFixed(1)} pts
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

export function BacktestPage() {
  const [data, setData] = useState<BacktestResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [expanded, setExpanded] = useState<number | null>(null)

  useEffect(() => {
    api.backtest()
      .then(setData)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [])

  if (loading) {
    return (
      <div className="max-w-lg mx-auto px-4 py-5 space-y-3">
        <div className="h-8 w-40 bg-yf-card rounded animate-pulse mb-2" />
        <div className="h-44 bg-yf-card rounded-xl animate-pulse" />
        {Array.from({ length: 4 }).map((_, i) => (
          <div key={i} className="bg-yf-card rounded-xl overflow-hidden">
            <SkeletonCard />
          </div>
        ))}
      </div>
    )
  }

  if (error || !data) {
    return (
      <div className="max-w-lg mx-auto px-4 py-16 text-center">
        <div className="text-[17px] font-semibold text-yf-text">Failed to load analysis</div>
        <div className="text-[14px] text-yf-secondary mt-1">{error}</div>
      </div>
    )
  }

  if (data.weeks.length === 0) {
    return (
      <div className="max-w-lg mx-auto px-4 py-16 text-center">
        <div className="text-[17px] font-semibold text-yf-text">No data yet</div>
        <div className="text-[14px] text-yf-secondary mt-1">
          Analysis is available after Week 1 completes.
        </div>
      </div>
    )
  }

  const s = data.summary
  const bestWeek  = [...data.weeks].sort((a, b) => b.efficiency - a.efficiency)[0]
  const worstWeek = [...data.weeks].sort((a, b) => a.efficiency - b.efficiency)[0]

  return (
    <div className="max-w-lg mx-auto px-4 py-5">
      <div className="mb-5">
        <h1 className="text-[22px] text-yf-text" style={{ ...HEADER }}>ANALYSIS</h1>
        <p className="text-[12px] text-yf-tertiary mt-0.5">
          {data.season} · {s.weeks_computed} weeks analyzed
        </p>
      </div>

      {/* Summary stats */}
      <div className="flex gap-2 mb-5">
        <StatCard
          label="Avg app pick"
          value={s.avg_model.toFixed(1)}
          sub="pts / week"
          valueColor="#6001d2"
        />
        <StatCard
          label="Avg optimal"
          value={s.avg_optimal.toFixed(1)}
          sub="pts / week"
        />
        <StatCard
          label="Efficiency"
          value={`${s.avg_efficiency.toFixed(1)}%`}
          sub={`best W${bestWeek.week}`}
          valueColor={
            s.avg_efficiency >= 90 ? '#34c759' :
            s.avg_efficiency >= 75 ? '#ff9500' : '#ff3b30'
          }
        />
      </div>

      {/* Chart */}
      <div className="bg-yf-card rounded-xl p-4 mb-5">
        <h2 className="text-[11px] font-semibold text-yf-tertiary uppercase tracking-widest mb-3">
          Points by Week
        </h2>
        <BarChart weeks={data.weeks} />
      </div>

      {/* Best / Worst callouts */}
      <div className="flex gap-2 mb-5">
        <div className="flex-1 bg-yf-green/10 rounded-xl px-4 py-3">
          <div className="text-[10px] text-yf-green font-bold uppercase tracking-widest">Best Week</div>
          <div className="text-[17px] font-bold text-yf-text mt-0.5">Week {bestWeek.week}</div>
          <div className="text-[12px] text-yf-secondary">
            {bestWeek.efficiency.toFixed(1)}% · {bestWeek.model_points.toFixed(1)} pts
          </div>
        </div>
        <div className="flex-1 bg-yf-red/10 rounded-xl px-4 py-3">
          <div className="text-[10px] text-yf-red font-bold uppercase tracking-widest">Worst Week</div>
          <div className="text-[17px] font-bold text-yf-text mt-0.5">Week {worstWeek.week}</div>
          <div className="text-[12px] text-yf-secondary">
            {worstWeek.efficiency.toFixed(1)}% · {worstWeek.model_points.toFixed(1)} pts
          </div>
        </div>
      </div>

      {/* Week rows */}
      <h2 className="text-[11px] font-semibold text-yf-tertiary uppercase tracking-widest mb-2 px-1">
        Week Detail
      </h2>
      <div className="space-y-2">
        {[...data.weeks].reverse().map((w) => (
          <WeekRow
            key={w.week}
            week={w}
            isExpanded={expanded === w.week}
            onToggle={() => setExpanded(expanded === w.week ? null : w.week)}
          />
        ))}
      </div>
    </div>
  )
}
