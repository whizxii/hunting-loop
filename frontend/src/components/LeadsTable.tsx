import { useState } from 'react'
import { AnimatePresence, motion } from 'framer-motion'
import { ChevronDown, Loader2, Sparkles } from 'lucide-react'
import Disclaimer from './primitives/Disclaimer'
import GlassCard from './primitives/GlassCard'
import { getHuntDraft, type DraftResult, type HuntLead } from '../lib/api'

const TIER_COLOR: Record<'A' | 'B' | 'C', string> = {
  A: 'text-emerald-600 border-emerald-500/30 bg-emerald-500/5',
  B: 'text-amber-600 border-amber-500/30 bg-amber-500/5',
  C: 'text-rose-600 border-rose-500/30 bg-rose-500/5',
}

interface DraftPanelProps {
  draft: DraftResult
}

function DraftPanel({ draft }: DraftPanelProps) {
  const isLive = draft.provider.startsWith('groq:')
  const decisionColor = draft.decision === 'dispatched' ? 'text-emerald-600' : 'text-amber-600'

  return (
    <div className="flex flex-col gap-3 px-4 pb-4 pt-1 sm:px-6">
      <div className="flex flex-wrap items-center gap-2 text-[11px]">
        <span
          className={`flex items-center gap-1 rounded-full border px-2 py-0.5 ${
            isLive ? 'border-brand-orange/40 text-brand-orange' : 'border-maze-black/15 text-maze-gray'
          }`}
        >
          <Sparkles size={11} />
          {isLive ? `live re-generation for this view · ${draft.provider}` : draft.provider}
        </span>
        <span className={`rounded-full border border-maze-black/10 px-2 py-0.5 ${decisionColor}`}>
          gate: {draft.decision} ({draft.confidence.toFixed(2)})
        </span>
        <Disclaimer
          now="Running a free hosted model for the demo."
          unlock="Production uses a stronger tuned model plus guardrails for higher-fidelity output."
        />
      </div>

      <p className="whitespace-pre-line text-sm leading-relaxed text-maze-black/85">{draft.opener}</p>
      <p className="whitespace-pre-line border-t border-maze-black/10 pt-3 text-sm leading-relaxed text-maze-gray">
        {draft.report}
      </p>
    </div>
  )
}

interface LeadsTableProps {
  leads: HuntLead[]
  newsAccountIds?: string[]
}

function LeadsTable({ leads, newsAccountIds = [] }: LeadsTableProps) {
  const newsSet = new Set(newsAccountIds)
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
      getHuntDraft(accountId)
        .then((draft) => {
          setDrafts((prev) => new Map(prev).set(accountId, draft))
        })
        .catch(() => {
          // leave unset; row shows a quiet inline empty state
        })
        .finally(() => setPendingId(null))
    }
  }

  return (
    <GlassCard className="flex flex-col gap-2 p-6">
      <div className="flex items-center justify-between gap-3">
        <div className="text-[11px] uppercase tracking-wider text-maze-gray">
          Leads — ranked by ICP fit + signal density, click to see a live draft
        </div>
        <Disclaimer
          now="Firmographics and contacts shown here are illustrative."
          unlock="Production plugs in Clay/Apollo-class providers for verified data."
        />
      </div>
      {leads.map((lead) => {
        const isExpanded = expandedId === lead.account_id
        const draft = drafts.get(lead.account_id)
        const isPending = pendingId === lead.account_id

        return (
          <div
            key={lead.account_id}
            className="overflow-hidden rounded-2xl border border-maze-black/10 bg-white/40"
          >
            <button
              type="button"
              onClick={() => toggle(lead.account_id)}
              className="flex w-full flex-col gap-1.5 px-4 py-3 text-left transition-colors hover:bg-white/40 sm:px-6"
            >
              <div className="flex items-center gap-3 text-sm">
                <span
                  className={`rounded-full border px-2 py-0.5 text-[10px] uppercase tracking-wider ${TIER_COLOR[lead.tier]}`}
                >
                  {lead.tier}
                </span>
                <span className="w-40 truncate font-medium text-maze-black">{lead.account_name}</span>
                <span className="hidden text-maze-gray sm:inline">{lead.sector}</span>
                {newsSet.has(lead.account_id) && (
                  <span className="hidden rounded-full border border-brand-orange/30 px-1.5 py-0.5 text-[9px] uppercase tracking-wider text-brand-orange sm:inline">
                    live news
                  </span>
                )}
                <span className="ml-auto font-display font-semibold text-maze-black">{lead.score}</span>
                <div className="hidden w-24 items-center gap-1.5 md:flex">
                  <div className="h-1 flex-1 overflow-hidden rounded-full bg-maze-black/10">
                    <div className="h-full bg-brand-orange" style={{ width: `${lead.fit * 100}%` }} />
                  </div>
                </div>
                <ChevronDown
                  size={15}
                  className={`text-maze-gray transition-transform ${isExpanded ? 'rotate-180' : ''}`}
                />
              </div>
              {lead.rationale && (
                <p className="truncate pl-0.5 text-xs italic text-maze-gray">{lead.rationale}</p>
              )}
            </button>

            <AnimatePresence initial={false}>
              {isExpanded && (
                <motion.div
                  initial={{ height: 0, opacity: 0 }}
                  animate={{ height: 'auto', opacity: 1 }}
                  exit={{ height: 0, opacity: 0 }}
                  transition={{ duration: 0.25, ease: 'easeOut' }}
                  className="border-t border-maze-black/10"
                >
                  {isPending && (
                    <div className="flex items-center gap-2 px-4 py-4 text-sm text-maze-gray sm:px-6">
                      <Loader2 size={14} className="animate-spin" />
                      generating with Groq…
                    </div>
                  )}
                  {!isPending && draft && <DraftPanel draft={draft} />}
                  {!isPending && !draft && (
                    <div className="px-4 py-4 text-sm text-maze-gray sm:px-6">
                      couldn't load a draft for this account.
                    </div>
                  )}
                </motion.div>
              )}
            </AnimatePresence>
          </div>
        )
      })}
    </GlassCard>
  )
}

export default LeadsTable
