import { NetworkMap } from '@/components/network'
import type { Impact, Scenario } from '@/lib/api'
import { useT } from '@/lib/i18n'
import { cn } from '@/lib/utils'
export type NetworkState = 'distributed' | 'compromised' | 'recovered'
const states: NetworkState[] = ['distributed', 'compromised', 'recovered']
const tone = { distributed: 'border-ink bg-ink text-sheet', compromised: 'border-compromise bg-compromise text-white', recovered: 'border-verified bg-verified text-white' }
/** The distribution network, labelled by what the scenario says about it: distributed, compromised by an impact, recovered once a plan is applied. */
export function NetworkStage({ scenario, impact, applied, changed, total }: { scenario: Scenario; impact?: Impact | null; applied: boolean; changed: number; total: number }) {
  const t = useT().command.network
  const state: NetworkState = applied ? 'recovered' : impact ? 'compromised' : 'distributed'
  const line = { distributed: t.distributedLine(scenario.network.batches.length), compromised: impact ? t.compromisedLine(impact.affected_candidate_count, impact.total_candidate_count) : '', recovered: t.recoveredLine(changed, total) }[state]
  return <section aria-label={t.title} className="space-y-3">
    <div className="flex flex-wrap items-center justify-between gap-3">
      <ol className="flex gap-1.5" aria-label={t.title}>{states.map(s => <li key={s} aria-current={s === state ? 'step' : undefined} className={cn('stamp motion-safe:transition-colors motion-safe:duration-700', s === state ? tone[s] : 'border-rule text-ink-soft')}>{t[s]}</li>)}</ol>
      <p className={cn('numeral text-lg', state === 'compromised' && 'text-compromise', state === 'recovered' && 'text-verified')} aria-live="polite">{line}</p>
    </div>
    <NetworkMap scenario={scenario} impact={applied ? null : impact} />
  </section>
}
