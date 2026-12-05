import { Check } from 'lucide-react'
import { useT } from '@/lib/i18n'
import { cn } from '@/lib/utils'
const keys = ['prepare', 'investigate', 'authorize', 'recover'] as const
/** The four stages of the incident; the current one is marked, finished ones are checked. */
export function IncidentTimeline({ stage }: { stage: number }) {
  const t = useT().command
  return <ol aria-label={t.timeline} className="grid grid-cols-2 border-t border-l sm:grid-cols-4">
    {keys.map((key, i) => <li key={key} aria-current={i === stage ? 'step' : undefined} className={cn('flex min-w-0 flex-col gap-0.5 border-r border-b px-3 py-2 xl:px-2 motion-safe:transition-colors', i === stage ? 'bg-ink text-sheet' : i < stage ? 'bg-verified-soft text-verified' : 'text-ink-soft')}>
      <span className="flex items-center gap-1.5 text-sm font-semibold xl:flex-col xl:items-start xl:gap-0"><span className="font-mono text-xs">{i < stage ? <Check aria-hidden="true" className="size-3.5" /> : `0${i + 1}`}</span><span>{t.stages[key]}</span></span>
      <span className="hidden text-xs opacity-80 2xl:block">{t.stageHints[key]}</span>
    </li>)}
  </ol>
}
