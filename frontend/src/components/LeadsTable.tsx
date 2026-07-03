import { useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { ChevronDown, Loader2, Sparkles } from 'lucide-react'
import { getDraft, type DraftResult, type Lead } from '../lib/api'

const TIER_COLOR: Record<'A' | 'B' | 'C', string> = {
  A: 'text-emerald-400 border-emerald-500/30',
  B: 'text-amber-400 border-amber-500/30',
  C: 'text-rose-400 border-rose-500/30',
}

interface DraftPanelProps {
  draft: DraftResult
}

function DraftPanel({ draft }: DraftPanelProps) {
  const isLive = draft.provider.startsWith('groq:')
  const decisionColor = draft.decision === 'dispatched' ? 'text-emerald-400' : 'text-amber-400'

  return (
    <div className="flex flex-col gap-3 px-4 pb-4 pt-1">
      <div className="flex flex-wrap items-center gap-2 text-[11px]">
        <span
          className={`flex items-center gap-1 px-2 py-0.5 rounded-full border ${
            isLive
              ? 'border-brand-orange/40 text-brand-orange'
              : 'border-white/15 text-white/50'
          }`}
        >
          <Sparkles size={11} />
          {isLive
            ? `live re-generation for this view · ${draft.provider}`
            : draft.provider}
        </span>
        <span className={`px-2 py-0.5 rounded-full border border-white/10 ${decisionColor}`}>
          gate: {draft.decision} ({draft.confidence.toFixed(2)})
        </span>
      </div>

      <p className="text-sm text-white/80 whitespace-pre-line leading-relaxed">{draft.opener}</p>
      <p className="text-sm text-white/60 whitespace-pre-line leading-relaxed border-t border-white/10 pt-3">
        {draft.report}
      </p>
    </div>
  )
}

interface LeadsTableProps {
  leads: Lead[]
}

function LeadsTable({ leads }: LeadsTableProps) {
  const [expandedId, setExpandedId] = useState<string | null>(null)
  const [drafts, setDrafts] = useState<Map<string, DraftResult>>(new Map())
  const [pendingId, setPendingId] = useState<string | null>(null)

  const toggle = (accountId: string): void => {
    if (expandedId === accountId) {
      setExpandedId(null)
      return
    }
    setExpandedId(accountId)
    if (!drafts.has(accountId)) {
      setPendingId(accountId)
      getDraft(accountId)
        .then((draft) => {
          setDrafts((prev) => new Map(prev).set(accountId, draft))
        })
        .catch(() => {
          // leave unset; row shows a quiet inline retry-free empty state
        })
        .finally(() => setPendingId(null))
    }
  }

  return (
    <section className="border border-white/10 bg-white/5 backdrop-blur-md rounded-[28px] p-6 flex flex-col gap-2">
      <div className="text-[10px] uppercase tracking-wider text-white/40">
        Leads — click to see a live draft
      </div>
      {leads.map((lead) => {
        const isExpanded = expandedId === lead.account_id
        const draft = drafts.get(lead.account_id)
        const isPending = pendingId === lead.account_id

        return (
          <div
            key={lead.account_id}
            className="border border-white/10 bg-white/[0.03] rounded-2xl overflow-hidden"
          >
            <button
              type="button"
              onClick={() => toggle(lead.account_id)}
              className="w-full flex items-center gap-3 px-4 py-3 text-sm text-left hover:bg-white/5 transition-colors"
            >
              <span
                className={`text-[10px] uppercase tracking-wider px-2 py-0.5 rounded-full border ${TIER_COLOR[lead.tier]}`}
              >
                {lead.tier}
              </span>
              <span className="font-medium text-white/90 w-40 truncate">{lead.account_name}</span>
              <span className="text-white/30 hidden sm:inline">{lead.sector}</span>
              <span className="font-display font-semibold ml-auto">{lead.score}</span>
              <div className="hidden md:flex items-center gap-1.5 w-24">
                <div className="flex-1 h-1 rounded-full bg-white/10 overflow-hidden">
                  <div
                    className="h-full bg-white/40"
                    style={{ width: `${lead.fit * 100}%` }}
                  />
                </div>
              </div>
              <ChevronDown
                size={15}
                className={`text-white/40 transition-transform ${isExpanded ? 'rotate-180' : ''}`}
              />
            </button>

            <AnimatePresence initial={false}>
              {isExpanded && (
                <motion.div
                  initial={{ height: 0, opacity: 0 }}
                  animate={{ height: 'auto', opacity: 1 }}
                  exit={{ height: 0, opacity: 0 }}
                  transition={{ duration: 0.25, ease: 'easeOut' }}
                  className="border-t border-white/10"
                >
                  {isPending && (
                    <div className="flex items-center gap-2 px-4 py-4 text-sm text-white/50">
                      <Loader2 size={14} className="animate-spin" />
                      generating with Groq…
                    </div>
                  )}
                  {!isPending && draft && <DraftPanel draft={draft} />}
                  {!isPending && !draft && (
                    <div className="px-4 py-4 text-sm text-white/40">
                      couldn't load a draft for this account.
                    </div>
                  )}
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        )
      })}
    </section>
  )
}

export default LeadsTable
