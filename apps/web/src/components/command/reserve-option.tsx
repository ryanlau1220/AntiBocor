import { ArrowRight } from 'lucide-react'
import { nf, paperName, type Plan, type RecoveryOption, type Scenario } from '@/lib/api'
import { useLocale } from '@/lib/i18n'

/** The reserve option for a confirmed scope: why it is eligible, what it excludes, who is affected and which paper replaces which. */
export function ReserveOption({ scenario, plan, option, reason }: { scenario: Scenario; plan: Plan; option: RecoveryOption; reason: string }) {
  const ms = useLocale().locale === 'ms'
  const tr = (en: string, my: string) => ms ? my : en
  return <div className="my-4 grid gap-4 lg:grid-cols-2">
    <div className="space-y-3 text-sm">
      <p className="eyebrow">{tr('Reserve eligibility', 'Kelayakan simpanan')}</p>
      <p className="text-ink-soft">{option.available ? reason : option.disabled_reason}</p>
      <p>{tr('Eligible independent reserves', 'Kertas simpanan bebas yang layak')}: <span className="font-semibold">{option.eligible_reserve_ids.map(id => paperName(scenario, id)).join(', ') || tr('none', 'tiada')}</span></p>
      <p>{tr('Excluded from the reserve', 'Dikecualikan daripada simpanan')}: <span className="font-semibold">{option.exposure.excluded_family_count} {tr('question families', 'keluarga soalan')}</span></p>
      <p className="text-ink-soft">{nf.format(option.exposure.candidates_switched)} {tr('candidates sit a different paper', 'calon menduduki kertas lain')} · {nf.format(option.exposure.uncertain_related_candidates)} {tr('uncertain related, not counted', 'berkaitan belum pasti, tidak dikira')}</p>
    </div>
    <div className="space-y-2">
      <p className="eyebrow">{tr('Affected centres and paper change', 'Pusat terjejas dan pertukaran kertas')}</p>
      {plan.assignments.map(a => <div key={a.batch_id} className="border bg-canvas p-3 text-sm">
        <div className="flex flex-wrap items-center gap-3"><span className="text-compromise">{paperName(scenario, a.superseded_form_id)}</span><ArrowRight className="size-4"/><span className="font-semibold text-verified">{paperName(scenario, a.reserve_form_id ?? '')}</span></div>
        <ul className="mt-2 text-xs text-ink-soft">{plan.affected_centres.filter(c => c.batch_id === a.batch_id).map(c => <li key={c.centre_id}>{c.name} · {nf.format(c.candidate_count)} {tr('candidates', 'calon')}</li>)}</ul>
      </div>)}
    </div>
  </div>
}
