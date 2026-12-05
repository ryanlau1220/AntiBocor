import type { Compilation, Impact, Plan, RecoveryOptions, Report, Scope } from '@/lib/api'
import type { Messages } from '@/lib/i18n'
export type ViewFinding = { label: string; detail: string }
type Inputs = { compilation?: Compilation | null; report?: Report | null; lead?: { scope: Scope; id: string; detail: string }; impact?: Impact | null; options?: RecoveryOptions; applied?: Plan }
/** The wording shown for each finding the specialists receive. The findings themselves stay as built in incident-facts.ts. */
export function viewFindings(t: Messages['command'], { compilation, report, lead, impact, options, applied }: Inputs): Record<string, ViewFinding> {
  const f = t.findings
  const reserve = options?.options.find(o => o.kind === 'reserve')
  const view: Record<string, ViewFinding> = {}
  if (compilation) {
    view.papers = { label: f.papers, detail: f.papersDetail(compilation.forms.length) }
    view.fairness = { label: f.fairness, detail: f.fairnessDetail(compilation.fairness.flags.length) }
  }
  if (report) {
    view.lead = lead ? { label: t.scopeTitles[lead.scope], detail: lead.detail } : { label: f.leadFallback, detail: f.leadFallbackDetail }
    view.limits = { label: f.limits, detail: f.limitsDetail(report.fusion.contradictions.length) }
  }
  if (impact) {
    view.affected = { label: f.affected(impact.affected_candidate_count), detail: f.affectedDetail(impact.affected_centres.length) }
    view.related = { label: f.related, detail: f.relatedDetail(impact.related_candidate_count) }
  }
  if (reserve) {
    view.reserve = reserve.available
      ? { label: f.reserveAvailable, detail: f.reserveDetail(reserve.eligible_reserve_ids.length, reserve.exposure.excluded_family_count, reserve.exposure.candidates_switched) }
      : { label: f.reserveRequired, detail: reserve.disabled_reason ?? t.panel.noReserve }
    view.logistics = { label: f.logistics, detail: f.logisticsDetail }
  }
  if (applied) {
    view.applied = { label: f.applied, detail: f.appliedDetail(applied.assignments.length, applied.affected_candidate_count) }
    view.delivery = { label: f.delivery, detail: f.deliveryDetail }
  }
  return view
}
