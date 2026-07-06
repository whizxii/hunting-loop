import { useState } from 'react'
import { Loader2, Sparkles } from 'lucide-react'
import Disclaimer from './primitives/Disclaimer'
import GlassCard from './primitives/GlassCard'
import type { HuntOptions, HuntRequestBody } from '../lib/api'

interface SetupPanelProps {
  options: HuntOptions | null
  activePreset: string | null
  isHunting: boolean
  onHunt: (body: HuntRequestBody) => void
}

function SetupPanel({ options, activePreset, isHunting, onHunt }: SetupPanelProps) {
  const [icpText, setIcpText] = useState('')
  const [companiesText, setCompaniesText] = useState('')
  const [selectedTypes, setSelectedTypes] = useState<Set<string>>(new Set())
  const [preset, setPreset] = useState<string | null>(activePreset)

  const toggleType = (id: string): void => {
    setSelectedTypes((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const pickPreset = (id: string): void => {
    setPreset(id)
    setIcpText('')
  }

  const submit = (): void => {
    const companies = companiesText
      .split(/[,\n]/)
      .map((c) => c.trim())
      .filter(Boolean)
    const body: HuntRequestBody = {}
    if (icpText.trim()) {
      body.icp_text = icpText.trim()
      body.preset = undefined
    } else if (preset) {
      body.preset = preset
    }
    if (companies.length > 0) body.companies = companies
    if (selectedTypes.size > 0) body.signal_types = Array.from(selectedTypes)
    onHunt(body)
  }

  return (
    <GlassCard className="flex flex-col gap-6 p-6 sm:p-8">
      <div className="flex flex-col gap-2">
        <span className="text-[11px] uppercase tracking-wider text-maze-gray">Setup</span>
        <h2 className="font-display text-2xl font-bold tracking-tight text-maze-black sm:text-3xl">
          What do you sell, and who do you want to reach?
        </h2>
      </div>

      <textarea
        value={icpText}
        onChange={(e) => {
          setIcpText(e.target.value)
          if (e.target.value.trim()) setPreset(null)
        }}
        placeholder="e.g. We sell an AI observability platform to engineering teams shipping LLM-powered products."
        rows={3}
        className="w-full resize-none rounded-2xl border border-white/70 bg-white/50 px-4 py-3 text-sm text-maze-black placeholder:text-maze-gray/70 focus:border-brand-orange/50 focus:outline-none focus:ring-2 focus:ring-brand-orange/20"
      />

      {options && (
        <div className="flex flex-wrap gap-2">
          {options.presets.map((p) => (
            <button
              key={p.id}
              type="button"
              onClick={() => pickPreset(p.id)}
              title={p.tagline}
              className={`rounded-full border px-3.5 py-1.5 text-xs font-medium transition-colors ${
                preset === p.id && !icpText.trim()
                  ? 'border-brand-orange bg-brand-orange/10 text-brand-orange'
                  : 'border-maze-black/10 bg-white/40 text-maze-gray hover:border-brand-orange/30 hover:text-maze-black'
              }`}
            >
              {p.label}
            </button>
          ))}
        </div>
      )}

      <div className="flex flex-col gap-2">
        <div className="flex items-center justify-between gap-3">
          <span className="text-[11px] uppercase tracking-wider text-maze-gray">
            Optional -- paste target companies (comma or newline separated)
          </span>
          <Disclaimer
            now="Real company names get one real, free public-news lookup per company (when available)."
            unlock="Production adds paid signal sources for full, structured coverage beyond headlines."
          />
        </div>
        <textarea
          value={companiesText}
          onChange={(e) => setCompaniesText(e.target.value)}
          placeholder="Acme Inc, Northwind Corp, ..."
          rows={2}
          className="w-full resize-none rounded-2xl border border-white/70 bg-white/50 px-4 py-3 text-sm text-maze-black placeholder:text-maze-gray/70 focus:border-brand-orange/50 focus:outline-none focus:ring-2 focus:ring-brand-orange/20"
        />
      </div>

      {options && (
        <div className="flex flex-col gap-2">
          <span className="text-[11px] uppercase tracking-wider text-maze-gray">Signal types</span>
          <div className="flex flex-wrap gap-2">
            {options.signal_types.map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => toggleType(t.id)}
                className={`rounded-full border px-3 py-1.5 text-xs font-medium transition-colors ${
                  selectedTypes.has(t.id)
                    ? 'border-brand-orange bg-brand-orange/10 text-brand-orange'
                    : 'border-maze-black/10 bg-white/40 text-maze-gray hover:border-brand-orange/30 hover:text-maze-black'
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>
        </div>
      )}

      <button
        type="button"
        onClick={submit}
        disabled={isHunting}
        className="flex items-center justify-center gap-2 self-start rounded-full px-6 py-3 text-sm font-semibold text-white shadow-[var(--shadow-brand-glow)] transition-transform hover:scale-[1.02] disabled:opacity-60 disabled:hover:scale-100"
        style={{ background: 'linear-gradient(135deg, #FF9F43, #FF6B00 50%, #FF3800)' }}
      >
        {isHunting ? <Loader2 size={16} className="animate-spin" /> : <Sparkles size={16} />}
        {isHunting ? 'Hunting…' : 'Hunt'}
      </button>
    </GlassCard>
  )
}

export default SetupPanel
