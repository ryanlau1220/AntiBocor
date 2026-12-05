import { Library, LoaderCircle, QrCode, Save, ScanText, type LucideIcon } from 'lucide-react'
import { ApprovalIcon, AuthorIcon, EvidenceIcon, LanguageIcon, LeadIcon, RefusalIcon, ScopeIcon } from '@/components/icons'
import { stepLabel, type AgentRun } from '@/lib/agent'
import { useT } from '@/lib/i18n'
import { cn } from '@/lib/utils'

const stepIcons: Array<[RegExp, LucideIcon]> = [
  [/^decode_codes/, QrCode], [/^(ocr_|read_)/, ScanText], [/^derive_copy/, EvidenceIcon], [/^match_channels/, ScopeIcon],
  [/^semantic_retrieval/, LanguageIcon], [/^fuse_evidence/, LeadIcon], [/^(embed|retrieve)_sources/, Library],
  [/^(draft_|interpret_)/, AuthorIcon], [/^save_/, Save],
]
function StepIcon({ name }: { name: string }) {
  const Icon = stepIcons.find(([pattern]) => pattern.test(name))?.[1] ?? ApprovalIcon
  return <Icon aria-hidden="true" className="size-3" />
}
/** Real agent step events, with measured durations. */
export function StepTimeline({ run, title }: { run: AgentRun; title: string }) {
  const t = useT()
  if (!run.steps.length && !run.running && !run.error) return null
  return (
    <div className="rounded-lg border bg-card/80 p-4">
      <p className="eyebrow mb-3">{title}</p>
      <ol className="space-y-2">
        {run.steps.map((step, index) => (
          <li key={`${step.name}-${index}`} className="rise flex gap-3" style={{ animationDelay: `${index * 40}ms` }}>
            <span className={cn('mt-0.5 grid size-5 shrink-0 place-items-center rounded-full border', step.status === 'done' && 'border-verified bg-verified text-white', step.status === 'failed' && 'border-compromise bg-compromise text-white', step.status === 'running' && 'border-ink text-ink')}>
              {step.status === 'running' ? <LoaderCircle aria-hidden="true" className="size-3 animate-spin" /> : step.status === 'failed' ? <RefusalIcon aria-hidden="true" className="size-3" /> : <StepIcon name={step.name} />}
            </span>
            <div className="min-w-0 flex-1">
              <div className="flex items-baseline justify-between gap-3">
                <span className="text-sm text-ink">{stepLabel(step.name)}</span>
                <span className="font-mono text-[10.5px] text-muted-foreground">{step.endedAt ? `${((step.endedAt - step.startedAt) / 1000).toFixed(1)} s` : t.steps.running}</span>
              </div>
              {step.detail?.summary && <p className="text-[11px] text-muted-foreground">{step.detail.summary}</p>}
              {step.detail?.intent && <p className="text-[11px] text-muted-foreground">{step.detail.intent.item_ms} / {step.detail.intent.item_en} · {step.detail.intent.reason}</p>}
              {step.detail?.chunks && <p className="font-mono text-[11px] text-muted-foreground">{t.steps.sources(step.detail.chunks.join(', '))}</p>}
              {step.detail?.errors?.map((error) => <p key={error} className="text-xs text-compromise">{error}</p>)}
            </div>
          </li>
        ))}
      </ol>
      {run.error && <p role="alert" className="mt-3 rounded-md bg-compromise-soft px-3 py-2 text-sm text-compromise">{run.error}</p>}
    </div>
  )
}
