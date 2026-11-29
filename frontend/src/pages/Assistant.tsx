import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { useWeek } from '../WeekContext'
import type { AssistantResponse, AIRecommendation, Player } from '../types'
import { SkeletonCard } from '../components/SkeletonCard'
import { POS_COLOR, CONDENSED, HEADER, shortName, Headshot } from '../components/PlayerCard'

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------
interface ChatMessage {
  role: 'user' | 'assistant'
  content: string
}

// ---------------------------------------------------------------------------
// Player row (ADD / DROP cards)
// ---------------------------------------------------------------------------
const STATUS_BADGE: Record<string, { label: string; bg: string; color: string }> = {
  questionable: { label: 'Q',   bg: 'rgba(255,149,0,0.2)',  color: '#ff9500' },
  out:          { label: 'OUT', bg: 'rgba(255,59,48,0.2)',  color: '#ff3b30' },
  ir:           { label: 'IR',  bg: 'rgba(255,59,48,0.2)',  color: '#ff3b30' },
}

function PlayerRow({ player, action, gain }: { player: Player; action: 'add' | 'drop'; gain?: number }) {
  const badge    = STATUS_BADGE[player.status]
  const posColor = POS_COLOR[player.position] ?? '#8e8e93'

  return (
    <div className="flex items-center px-3 py-2.5 gap-2">
      <div className="w-9 shrink-0 text-center">
        <span
          className="text-[10px] font-bold leading-none"
          style={{ ...CONDENSED, color: action === 'add' ? '#34c759' : '#ff3b30' }}
        >
          {action === 'add' ? '+ ADD' : '– DROP'}
        </span>
      </div>
      <Headshot player={player} size={40} />
      <div className="flex-1 min-w-0 pl-1">
        <div className="flex items-center gap-1.5">
          <span
            className="text-[15px] leading-tight truncate"
            style={{ ...CONDENSED, fontWeight: 800, color: '#ffffff' }}
          >
            {shortName(player.player_name, player.position)}
          </span>
          {badge && (
            <span
              className="text-[10px] font-bold px-1.5 py-0.5 shrink-0 leading-none"
              style={{ borderRadius: 4, backgroundColor: badge.bg, color: badge.color }}
            >
              {badge.label}
            </span>
          )}
        </div>
        <div className="text-[11px] mt-0.5 truncate">
          <span className="font-semibold" style={{ color: posColor }}>{player.position}</span>
          {player.team && <span style={{ color: '#636366' }}> • {player.team}</span>}
          {player.opponent && <span style={{ color: '#636366' }}> • vs {player.opponent}</span>}
        </div>
      </div>
      <div className="shrink-0 text-right" style={{ minWidth: 46 }}>
        <div className="text-[18px] font-bold text-white leading-none tabular-nums" style={CONDENSED}>
          {(player.projected_points ?? 0) > 0 ? (player.projected_points ?? 0).toFixed(1) : '—'}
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

function RecommendationCard({ rec }: { rec: AIRecommendation }) {
  return (
    <div className="mx-4 rounded-xl overflow-hidden mb-3" style={{ background: '#1a1a1c' }}>
      <div className="flex items-center gap-2 px-3 pt-2.5">
        <div
          className="w-6 h-6 rounded-full flex items-center justify-center text-[11px] font-bold shrink-0"
          style={{ background: 'rgba(96,1,210,0.25)', color: '#a855f7' }}
        >
          {rec.rank}
        </div>
        <span className="text-[11px] font-semibold" style={{ color: '#636366' }}>
          Recommendation #{rec.rank}
        </span>
        {rec.gain > 0 && (
          <span
            className="ml-auto text-[12px] font-bold tabular-nums"
            style={{ color: rec.gain >= 5 ? '#34c759' : rec.gain >= 2 ? '#ff9500' : '#aeaeb2' }}
          >
            +{rec.gain.toFixed(1)} pts
          </span>
        )}
      </div>
      <div className="mx-3 mt-1" style={{ height: '0.5px', background: 'rgba(255,255,255,0.06)' }} />
      <PlayerRow player={rec.add}  action="add"  gain={rec.gain} />
      <div style={{ height: '0.5px', background: 'rgba(255,255,255,0.06)', margin: '0 12px' }} />
      <PlayerRow player={rec.drop} action="drop" />
      {rec.reason && (
        <div
          className="px-3 py-2.5 text-[12px] leading-relaxed"
          style={{ color: '#aeaeb2', borderTop: '0.5px solid rgba(255,255,255,0.06)' }}
        >
          {rec.reason}
        </div>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// AI summary bubble
// ---------------------------------------------------------------------------
function AISummaryCard({ summary, week }: { summary: string; week: number }) {
  return (
    <div className="mx-4 rounded-xl p-4 mb-4" style={{ background: 'rgba(96,1,210,0.12)', border: '1px solid rgba(96,1,210,0.25)' }}>
      <div className="flex items-center gap-2 mb-2">
        <SparkleIcon />
        <span className="text-[12px] font-bold" style={{ color: '#a855f7' }}>AI Analysis · Week {week}</span>
      </div>
      <FormattedMessage text={summary} />
    </div>
  )
}

// ---------------------------------------------------------------------------
// Chat
// ---------------------------------------------------------------------------
function SparkleIcon({ size = 16 }: { size?: number }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" style={{ width: size, height: size, flexShrink: 0 }} stroke="#a855f7" strokeWidth={2}>
      <path d="M12 2l1.5 4.5L18 8l-4.5 1.5L12 14l-1.5-4.5L6 8l4.5-1.5z" fill="rgba(168,85,247,0.3)" strokeLinejoin="round" />
      <path d="M19 15l.75 2.25L22 18l-2.25.75L19 21l-.75-2.25L16 18l2.25-.75z" fill="rgba(168,85,247,0.3)" strokeLinejoin="round" />
    </svg>
  )
}

/** Renders AI reply text with basic markdown-like formatting */
function FormattedMessage({ text }: { text: string }) {
  // Split into paragraphs on blank lines
  const paragraphs = text.split(/\n{2,}/)

  function renderInline(raw: string): React.ReactNode[] {
    // Bold: **text**
    const parts = raw.split(/(\*\*[^*]+\*\*)/)
    return parts.map((part, i) =>
      part.startsWith('**') && part.endsWith('**')
        ? <strong key={i} style={{ color: '#ffffff', fontWeight: 700 }}>{part.slice(2, -2)}</strong>
        : <span key={i}>{part}</span>
    )
  }

  const nodes: React.ReactNode[] = []

  paragraphs.forEach((para, pi) => {
    const lines = para.split('\n').filter(Boolean)
    // Detect bullet list block
    const isBulletBlock = lines.every((l) => /^[-•*]\s/.test(l))
    const isNumberBlock = lines.every((l) => /^\d+\.\s/.test(l))

    if (isBulletBlock) {
      nodes.push(
        <ul key={pi} className="space-y-1 pl-1 my-1">
          {lines.map((l, li) => (
            <li key={li} className="flex gap-2 text-[13px] leading-relaxed" style={{ color: '#e5e5ea' }}>
              <span style={{ color: '#a855f7', flexShrink: 0, marginTop: 1 }}>•</span>
              <span>{renderInline(l.replace(/^[-•*]\s/, ''))}</span>
            </li>
          ))}
        </ul>
      )
    } else if (isNumberBlock) {
      nodes.push(
        <ol key={pi} className="space-y-1 pl-1 my-1">
          {lines.map((l, li) => (
            <li key={li} className="flex gap-2 text-[13px] leading-relaxed" style={{ color: '#e5e5ea' }}>
              <span style={{ color: '#a855f7', flexShrink: 0, fontWeight: 700, minWidth: 16 }}>{li + 1}.</span>
              <span>{renderInline(l.replace(/^\d+\.\s/, ''))}</span>
            </li>
          ))}
        </ol>
      )
    } else {
      nodes.push(
        <p key={pi} className="text-[13px] leading-relaxed" style={{ color: '#e5e5ea', marginBottom: pi < paragraphs.length - 1 ? 8 : 0 }}>
          {lines.map((line, li) => (
            <span key={li}>
              {renderInline(line)}
              {li < lines.length - 1 && <br />}
            </span>
          ))}
        </p>
      )
    }
  })

  return <div className="space-y-2">{nodes}</div>
}

function ChatBubble({ msg }: { msg: ChatMessage }) {
  const isUser = msg.role === 'user'
  return (
    <div className={`flex gap-2 mb-3 ${isUser ? 'flex-row-reverse' : 'flex-row'}`}>
      {!isUser && (
        <div
          className="w-7 h-7 rounded-full flex items-center justify-center shrink-0 mt-0.5"
          style={{ background: 'rgba(96,1,210,0.2)' }}
        >
          <SparkleIcon size={14} />
        </div>
      )}
      <div
        className="max-w-[80%] px-3.5 py-2.5 rounded-2xl"
        style={
          isUser
            ? { background: '#6001d2', color: '#fff', borderBottomRightRadius: 4 }
            : { background: '#1a1a1c', borderBottomLeftRadius: 4 }
        }
      >
        {isUser
          ? <span className="text-[13px] leading-relaxed" style={{ color: '#fff' }}>{msg.content}</span>
          : <FormattedMessage text={msg.content} />
        }
      </div>
    </div>
  )
}

function TypingIndicator() {
  return (
    <div className="flex gap-2 mb-3">
      <div
        className="w-7 h-7 rounded-full flex items-center justify-center shrink-0"
        style={{ background: 'rgba(96,1,210,0.2)' }}
      >
        <SparkleIcon size={14} />
      </div>
      <div
        className="px-4 py-3 rounded-2xl flex items-center gap-1"
        style={{ background: '#1a1a1c', borderBottomLeftRadius: 4 }}
      >
        {[0, 1, 2].map((i) => (
          <div
            key={i}
            className="w-1.5 h-1.5 rounded-full animate-bounce"
            style={{ background: '#636366', animationDelay: `${i * 150}ms` }}
          />
        ))}
      </div>
    </div>
  )
}

const STORAGE_KEY = (week: number | null) => `assistant_chat_w${week ?? 0}`

function ChatSection({ initialSummary, week }: { initialSummary: string; week: number | null }) {
  const [messages, setMessages] = useState<ChatMessage[]>(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY(week))
      if (saved) return JSON.parse(saved) as ChatMessage[]
    } catch { /* ignore */ }
    return [{ role: 'assistant', content: initialSummary }]
  })
  const [input, setInput]       = useState('')
  const [sending, setSending]   = useState(false)
  const bottomRef               = useRef<HTMLDivElement>(null)

  // Persist messages whenever they change
  useEffect(() => {
    try {
      localStorage.setItem(STORAGE_KEY(week), JSON.stringify(messages))
    } catch { /* ignore */ }
  }, [messages, week])

  // Reset chat when week changes
  useEffect(() => {
    try {
      const saved = localStorage.getItem(STORAGE_KEY(week))
      if (saved) {
        setMessages(JSON.parse(saved) as ChatMessage[])
        return
      }
    } catch { /* ignore */ }
    setMessages([{ role: 'assistant', content: initialSummary }])
    setInput('')
  }, [week])

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, sending])

  const send = async () => {
    const text = input.trim()
    if (!text || sending) return
    const updated: ChatMessage[] = [...messages, { role: 'user', content: text }]
    setMessages(updated)
    setInput('')
    setSending(true)
    try {
      const { reply } = await api.chat(updated, week)
      setMessages((prev) => [...prev, { role: 'assistant', content: reply }])
    } catch {
      setMessages((prev) => [...prev, { role: 'assistant', content: "Sorry, I couldn't reach the AI. Please try again." }])
    } finally {
      setSending(false)
    }
  }

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      send()
    }
  }

  return (
    <div className="mx-4 mt-2 mb-4">
      {/* Section header */}
      <div className="flex items-center gap-2 mb-3">
        <div style={{ flex: 1, height: '0.5px', background: 'rgba(255,255,255,0.08)' }} />
        <span className="text-[11px] font-semibold px-2" style={{ color: '#636366' }}>ASK A FOLLOW-UP</span>
        <div style={{ flex: 1, height: '0.5px', background: 'rgba(255,255,255,0.08)' }} />
        {messages.length > 1 && (
          <button
            onClick={() => {
              const reset = [{ role: 'assistant' as const, content: initialSummary }]
              setMessages(reset)
              localStorage.removeItem(STORAGE_KEY(week))
            }}
            className="text-[11px] px-2 py-0.5 rounded-full shrink-0"
            style={{ color: '#636366', border: '0.5px solid rgba(255,255,255,0.1)' }}
          >
            Clear
          </button>
        )}
      </div>

      {/* Message history */}
      <div className="space-y-0 mb-3">
        {messages.map((m, i) => <ChatBubble key={i} msg={m} />)}
        {sending && <TypingIndicator />}
        <div ref={bottomRef} />
      </div>

      {/* Suggested prompts (shown until first user message) */}
      {messages.filter((m) => m.role === 'user').length === 0 && (
        <div className="flex flex-wrap gap-2 mb-3">
          {[
            'Who should I drop for a bye week?',
            'Any streaming options this week?',
            'Should I start or sit my QB?',
          ].map((prompt) => (
            <button
              key={prompt}
              onClick={() => { setInput(prompt); }}
              className="text-[12px] px-3 py-1.5 rounded-full"
              style={{ background: '#1a1a1c', color: '#aeaeb2', border: '0.5px solid rgba(255,255,255,0.1)' }}
            >
              {prompt}
            </button>
          ))}
        </div>
      )}

      {/* Input row */}
      <div
        className="flex items-end gap-2 rounded-2xl px-3 py-2"
        style={{ background: '#1a1a1c', border: '0.5px solid rgba(255,255,255,0.1)' }}
      >
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={onKeyDown}
          placeholder="Ask about your roster, bye weeks, matchups…"
          rows={1}
          className="flex-1 bg-transparent text-[14px] resize-none outline-none leading-relaxed"
          style={{ color: '#ffffff', maxHeight: 100 }}
        />
        <button
          onClick={send}
          disabled={!input.trim() || sending}
          className="w-8 h-8 rounded-full flex items-center justify-center shrink-0 transition-opacity"
          style={{
            background: input.trim() && !sending ? '#6001d2' : 'rgba(96,1,210,0.3)',
            opacity: input.trim() && !sending ? 1 : 0.5,
          }}
        >
          <svg viewBox="0 0 24 24" fill="none" className="w-4 h-4" stroke="#fff" strokeWidth={2.5}>
            <path d="M12 19V5M5 12l7-7 7 7" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Idle / prompt screen
// ---------------------------------------------------------------------------
function IdleScreen({ week, onAnalyze }: { week: number | null; onAnalyze: () => void }) {
  return (
    <div className="max-w-lg mx-auto px-4 py-10 flex flex-col items-center text-center gap-6">
      <div
        className="w-16 h-16 rounded-2xl flex items-center justify-center"
        style={{ background: 'rgba(96,1,210,0.18)', border: '1px solid rgba(96,1,210,0.35)' }}
      >
        <SparkleIcon size={32} />
      </div>
      <div>
        <h1 className="text-[26px] text-white mb-1" style={{ ...HEADER }}>
          FANTASY ASSISTANT
        </h1>
        <p className="text-[13px]" style={{ color: '#aeaeb2' }}>
          {week != null ? `Week ${week} · AI-powered roster analysis` : 'Loading week…'}
        </p>
      </div>
      <p className="text-[14px] leading-relaxed max-w-sm" style={{ color: '#aeaeb2' }}>
        Get personalized add/drop recommendations based on your roster, available free agents, matchups, and bye weeks.
      </p>
      <button
        onClick={onAnalyze}
        disabled={week == null}
        className="flex items-center gap-2.5 px-12 py-4 rounded-full transition-opacity w-full max-w-xs justify-center"
        style={{ background: '#6001d2', color: '#fff', opacity: week != null ? 1 : 0.4, ...HEADER, fontSize: 18 }}
      >
        <SparkleIcon size={20} />
        Analyze My Roster
      </button>
      <p className="text-[11px]" style={{ color: '#aeaeb2' }}>
        Analysis typically takes 5–10 seconds
      </p>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Loading screen
// ---------------------------------------------------------------------------
function LoadingScreen() {
  return (
    <div className="max-w-lg mx-auto py-5">
      <div className="mx-4 rounded-xl p-4 mb-4" style={{ background: 'rgba(96,1,210,0.08)', border: '1px solid rgba(96,1,210,0.15)' }}>
        <div className="flex items-center gap-2 mb-3">
          <SparkleIcon />
          <span className="text-[12px] font-bold" style={{ color: '#a855f7' }}>Analyzing your roster…</span>
        </div>
        <div className="space-y-2">
          <div className="h-3 rounded-full animate-pulse" style={{ background: 'rgba(255,255,255,0.06)', width: '90%' }} />
          <div className="h-3 rounded-full animate-pulse" style={{ background: 'rgba(255,255,255,0.06)', width: '75%' }} />
          <div className="h-3 rounded-full animate-pulse" style={{ background: 'rgba(255,255,255,0.06)', width: '60%' }} />
        </div>
      </div>
      {Array.from({ length: 3 }).map((_, i) => (
        <div key={i} className="mx-4 rounded-xl overflow-hidden mb-3" style={{ background: '#1a1a1c' }}>
          <SkeletonCard /><SkeletonCard />
        </div>
      ))}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Main page
// ---------------------------------------------------------------------------
const DATA_KEY = (week: number | null) => `assistant_data_w${week ?? 0}`

export function AssistantPage() {
  const { week } = useWeek()

  const [data, setData] = useState<AssistantResponse | null>(() => {
    try {
      const saved = localStorage.getItem(DATA_KEY(week))
      if (saved) return JSON.parse(saved) as AssistantResponse
    } catch { /* ignore */ }
    return null
  })
  const [error, setError]     = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  // When week changes, restore saved data for that week (or reset to idle)
  useEffect(() => {
    setError(null)
    setLoading(false)
    try {
      const saved = localStorage.getItem(DATA_KEY(week))
      setData(saved ? (JSON.parse(saved) as AssistantResponse) : null)
    } catch {
      setData(null)
    }
  }, [week])

  const analyze = () => {
    if (week == null || loading) return
    setLoading(true)
    setError(null)
    api.assistant(week)
      .then((d) => {
        setData(d)
        try { localStorage.setItem(DATA_KEY(week), JSON.stringify(d)) } catch { /* ignore */ }
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false))
  }

  if (loading) return <LoadingScreen />

  if (!data) {
    return (
      <>
        <IdleScreen week={week} onAnalyze={analyze} />
        {error && (
          <p className="text-center text-[13px] mt-2 px-4" style={{ color: '#ff3b30' }}>{error}</p>
        )}
      </>
    )
  }

  return (
    <div className="max-w-lg mx-auto py-5">
      {/* Header */}
      <div className="flex items-baseline justify-between px-4 mb-4">
        <div>
          <h1 className="text-[20px] text-white" style={{ ...HEADER }}>FANTASY ASSISTANT</h1>
          <p className="text-[12px] mt-0.5" style={{ color: '#aeaeb2' }}>
            Week {data.week} · {data.recommendations.length} recommendations
          </p>
        </div>
        <button
          onClick={analyze}
          className="flex items-center gap-1.5 px-3 py-1.5 rounded-full text-[12px] font-semibold"
          style={{ background: 'rgba(96,1,210,0.15)', color: '#a855f7' }}
        >
          <svg viewBox="0 0 24 24" fill="none" className="w-3.5 h-3.5" stroke="currentColor" strokeWidth={2.5}>
            <path d="M1 4v6h6M23 20v-6h-6" strokeLinecap="round" strokeLinejoin="round" />
            <path d="M20.49 9A9 9 0 005.64 5.64L1 10M23 14l-4.64 4.36A9 9 0 013.51 15" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          Regenerate
        </button>
      </div>

      {/* AI summary */}
      {data.summary && <AISummaryCard summary={data.summary} week={data.week} />}

      {/* Recommendations */}
      {data.recommendations.length === 0 ? (
        <div className="text-center py-8 text-[15px]" style={{ color: '#636366' }}>
          No recommendations available
        </div>
      ) : (
        data.recommendations.map((rec) => (
          <RecommendationCard key={rec.rank} rec={rec} />
        ))
      )}

      {/* Chat */}
      <ChatSection initialSummary={data.summary} week={week} />
    </div>
  )
}
