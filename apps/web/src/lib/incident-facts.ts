import { nf, type Compilation, type Impact, type Plan, type RecoveryOptions, type Report } from './api'
export type Finding = { id: string; label: string; detail: string; available?: boolean }
/** The facts each specialist may reason over, built only from what the deterministic services returned. */
export function auditFacts(compilation: Compilation | null | undefined): Finding[] {
  if (!compilation) return []
  return [
    { id: 'papers', label: 'Independent examination variants', detail: `${compilation.forms.length} compiled forms under a shared blueprint.` },
    { id: 'fairness', label: 'Structural assessment review', detail: `${compilation.fairness.flags.length} advisory flags; difficulty is not empirically calibrated.` },
  ]
}
export function forensicsFacts(report: Report | null | undefined, lead: { title: string; detail: string } | undefined): Finding[] {
  if (!report) return []
  return [
    { id: 'lead', available: Boolean(lead), label: lead?.title ?? 'Evidence requires review', detail: lead?.detail ?? report.fusion.abstention_reason ?? 'Inspect the forensic report.' },
    { id: 'limits', label: 'Attribution limits', detail: `${report.fusion.contradictions.length} contradictions reported. A content match does not identify a person.` },
  ]
}
export function impactFacts(impact: Impact | null | undefined): Finding[] {
  if (!impact) return []
  return [
    { id: 'affected', label: `${nf.format(impact.affected_candidate_count)} potentially affected`, detail: `${impact.affected_centres.length} centres depend on the selected exposure.` },
    { id: 'related', label: 'Related exposure remains uncertain', detail: `${nf.format(impact.related_candidate_count)} candidates in related exposure; not counted as confirmed.` },
  ]
}
export function recoveryFacts(options: RecoveryOptions | undefined): Finding[] {
  const reserve = options?.options.find(o => o.kind === 'reserve')
  if (!reserve) return []
  return [
    { id: 'reserve', available: reserve.available, label: reserve.available ? 'Independent reserve available' : 'Further intervention required',
      detail: reserve.available
        ? `${reserve.eligible_reserve_ids.length} eligible independent reserves; ${reserve.exposure.excluded_family_count} question families excluded; ${nf.format(reserve.exposure.candidates_switched)} candidates would sit a different paper.`
        : reserve.disabled_reason ?? 'No independent reserve can be activated.' },
    { id: 'logistics', label: 'Human authorization required', detail: 'Confirm separate protection, physical copies and delivery before activation.' },
  ]
}
/** Historical facts remain available after the options preview is cleared or the page is reloaded. */
export function appliedRecoveryFacts(plan: Plan): Finding[] {
  return [
    { id: 'applied', label: 'Digital recovery applied', detail: `${plan.assignments.length} batch assignments updated for ${nf.format(plan.affected_candidate_count)} affected candidates.` },
    { id: 'delivery', label: 'Physical delivery remains separate', detail: 'Digital assignment changes do not confirm physical delivery.' },
  ]
}
