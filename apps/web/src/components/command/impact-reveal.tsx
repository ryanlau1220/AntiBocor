import { Containment } from '@/components/network'
import { nf, type Impact } from '@/lib/api'
import { useT } from '@/lib/i18n'
/** The scenario's own numbers: candidates inside and outside the scope and, once recovered, batches that kept their paper. */
export function ImpactReveal({ impact, stage, kept }: { impact: Impact; stage: number; kept?: { kept: number; total: number; planned: boolean } }) {
  const t = useT().command.impact
  return <section className="grid gap-6 border bg-sheet p-6 lg:grid-cols-2">
    <div>
      <p className="eyebrow">{stage === 3 ? t.historical : stage === 2 ? t.confirmed : t.proposed}</p>
      <h2 className="mt-2 font-display text-3xl">{t.title}<br /><em className="text-verified">{t.titleEm}</em></h2>
      <div className="mt-5 grid grid-cols-2 gap-4">
        <div><p className="numeral text-4xl text-compromise">{nf.format(impact.affected_candidate_count)}</p><p className="text-xs text-ink-soft">{t.affected}</p></div>
        <div><p className="numeral text-4xl text-verified">{nf.format(impact.total_candidate_count - impact.affected_candidate_count)}</p><p className="text-xs text-ink-soft">{t.outside}</p></div>
      </div>
      {kept && <p className="mt-4 text-sm font-semibold">{kept.planned ? t.kept(kept.kept, kept.total) : t.differs}</p>}
    </div>
    <div><Containment impact={impact} /><p className="mt-3 text-xs text-ink-soft">{t.note}</p></div>
  </section>
}
