import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import type { Policy, PolicyComparison } from '@/client'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { api, nf, type Scenario } from '@/lib/api'
import { useT } from '@/lib/i18n'

/** Solves two hypothetical policies using the current inventory; no result is issued. */
export function PolicyComparisonPanel({ scenario }: { scenario: Scenario }) {
  const t = useT().resilience
  const baseline: Policy = { mode: scenario.compilation?.mode ?? 'isolated', reserve_count: scenario.blueprint.reserve_count, max_shared_families: scenario.blueprint.max_shared_families, max_shared_instances: scenario.blueprint.max_shared_instances }
  const [candidate, setCandidate] = useState<Policy>({ ...baseline })
  const [open, setOpen] = useState(false)
  const comparison = useMutation({ mutationFn: () => api<PolicyComparison>('/resilience/compare-policies', { policies: [baseline, candidate] }) })
  function update(change: Partial<Policy>) { setCandidate({ ...candidate, ...change }); comparison.reset() }
  return <section className="mt-5 border-t pt-4" aria-labelledby="policy-comparison-title">
    <h3 id="policy-comparison-title" className="font-display text-lg">{t.policyTitle}</h3>
    <Button type="button" variant="outline" size="sm" className="mt-2" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? t.policyClose : t.policyOpen}</Button>
    {open && <div className="mt-4 space-y-3">
      <p className="text-xs text-ink-soft">{t.policyNote}</p>
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div><Label htmlFor="policy-mode">{t.paperMode}</Label><select id="policy-mode" className="mt-1 h-9 w-full rounded-md border border-input bg-background px-2 text-sm" value={candidate.mode} onChange={(e) => update({ mode: e.target.value as Policy['mode'] })}><option value="isolated">{t.isolatedVariants}</option><option value="shared">{t.sharedPaper}</option></select></div>
        {([['reserve_count', t.reservesField, 10], ['max_shared_families', t.sharedFamilies, 20], ['max_shared_instances', t.sharedQuestions, 20]] as const).map(([key, label, max]) => <div key={key}><Label htmlFor={`policy-${key}`}>{label}</Label><Input id={`policy-${key}`} className="mt-1" type="number" min={0} max={max} value={candidate[key]} onChange={(e) => update({ [key]: Number(e.target.value) })} /></div>)}
      </div>
      <Button type="button" disabled={comparison.isPending} onClick={() => comparison.mutate()}>{comparison.isPending ? t.solvingPolicies : t.comparePolicies}</Button>
      {comparison.isError && <p role="alert" className="text-sm text-compromise">{comparison.error.message}</p>}
      {comparison.data && <div role="status" className="grid gap-4 sm:grid-cols-2">{comparison.data.results.map((result, index) => <div key={index} className="border-t-2 border-ink pt-2">
        <h4 className="font-display text-lg">{index === 0 ? t.currentPolicy : t.proposedPolicy}</h4>
        <p className="mt-1 text-sm font-medium">{result.status}{result.solver_status && ` · ${result.solver_status}`}</p>
        {result.reason && <p className="mt-1 text-sm text-ink-soft">{result.reason}</p>}
        {result.worst_site_candidates !== null && <><p className="numeral mt-2 text-3xl">{nf.format(result.worst_site_candidates)}</p><p className="text-xs text-ink-soft">{t.worstSite(result.worst_sites.map((site) => site.site_name).join(', '))}</p><p className="mt-2 text-xs text-ink-soft">{t.sharedAcross(result.shared_families_between_papers ?? '—', result.fairness_flags ?? '—')}</p>{result.worst_sites.map((site) => <p key={site.site_id} className="mt-1 text-xs">{t.siteReserves(site.site_name, site.eligible_reserves ?? '—', site.required_reserves ?? '—')}</p>)}</>}
      </div>)}</div>}
    </div>}
  </section>
}
