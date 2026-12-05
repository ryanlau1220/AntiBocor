import { ArrowRight } from 'lucide-react'
import { nf, paperName, type Plan, type RecoveryOption, type Scenario } from '@/lib/api'
import { useT } from '@/lib/i18n'
import { Diagnostic } from './diagnostic'
/** The reserve option for a confirmed scope: why it is eligible, what it excludes, who is affected and which paper replaces which. */
export function ReserveOption({ scenario, plan, option, reason }: { scenario: Scenario; plan: Plan; option: RecoveryOption; reason: string }) {
  const t = useT().command.reserve
  return <div className="grid gap-4 lg:grid-cols-2">
    <div className="space-y-3 text-sm">
      <p className="eyebrow">{t.eligibility}</p>
      <Diagnostic>{option.available ? reason : option.disabled_reason}</Diagnostic>
      <p>{t.eligible}: <span className="font-semibold">{option.eligible_reserve_ids.map(id => paperName(scenario, id)).join(', ') || t.none}</span></p>
      <p>{t.excluded}: <span className="font-semibold">{option.exposure.excluded_family_count} {t.families}</span></p>
      <p className="text-ink-soft">{nf.format(option.exposure.candidates_switched)} {t.switched} · {nf.format(option.exposure.uncertain_related_candidates)} {t.uncertain}</p>
    </div>
    <div className="space-y-2">
      <p className="eyebrow">{t.centres}</p>
      {plan.assignments.map(a => <div key={a.batch_id} className="border bg-canvas p-3 text-sm">
        <div className="flex flex-wrap items-center gap-3"><span className="text-compromise">{paperName(scenario, a.superseded_form_id)}</span><ArrowRight aria-hidden="true" className="size-4"/><span className="font-semibold text-verified">{paperName(scenario, a.reserve_form_id ?? '')}</span></div>
        <ul className="mt-2 text-xs text-ink-soft">{plan.affected_centres.filter(c => c.batch_id === a.batch_id).map(c => <li key={c.centre_id}>{c.name} · {nf.format(c.candidate_count)} {t.candidates}</li>)}</ul>
      </div>)}
    </div>
  </div>
}
