import { useMutation, useQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import type { SimulationImpact, SimulationResult, SimulationScope, SiteAnalysis } from '@/client'
import { Button } from '@/components/ui/button'
import { PolicyComparisonPanel } from '@/components/policy-comparison'
import { api, nf, paperName, questionLabel, type Scenario } from '@/lib/api'

/** A what-if never creates an incident or changes the issued assignments. */
export function ResilienceLab({ scenario }: { scenario: Scenario }) {
  const [type, setType] = useState<SimulationScope['type']>('storage_site')
  const [ids, setIds] = useState<string[]>([])
  const [checkReplacement, setCheckReplacement] = useState(false)
  const [rankingOpen, setRankingOpen] = useState(false)
  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const kind = params.get('simulation_type')
    const id = params.get('simulation_id')
    if (id && ((kind === 'storage_site' && scenario.active?.forms.some((form) => form.storage_site_id === id)) ||
      (kind === 'batch' && scenario.network.batches.some((batch) => batch.id === id)))) {
      setType(kind as 'storage_site' | 'batch')
      setIds([id])
    }
  }, [scenario.scenario.id])
  const simulate = useMutation({ mutationFn: (scopes: SimulationScope[]) => api<SimulationResult>('/resilience/simulate', { scopes, check_replacement: checkReplacement }) })
  const ranking = useQuery({ queryKey: ['resilience-sites', scenario.scenario.id, scenario.state?.version], queryFn: () => api<SiteAnalysis>('/resilience/sites'), enabled: rankingOpen && !!scenario.active, retry: false })
  const forms = scenario.active?.forms ?? []
  const options: { id: string; label: string }[] = type === 'storage_site'
    ? scenario.network.storage_sites.filter((site) => forms.some((form) => form.storage_site_id === site.id)).map((site) => ({ id: site.id, label: site.name }))
    : type === 'batch' ? scenario.network.batches.map((batch) => ({ id: batch.id, label: batch.name }))
      : type === 'paper' ? forms.map((form) => ({ id: form.id, label: paperName(scenario, form.id) }))
        : type === 'family' ? [...new Set(forms.flatMap((form) => form.instances.map((item) => item.family_id)))].sort().map((id) => ({ id, label: id }))
          : [...new Map(forms.flatMap((form) => form.instances.map((item) => [item.id, { id: item.id, label: questionLabel(scenario, item.id) }] as const))).values()]
  const stale = simulate.data && (simulate.data.compilation_id !== scenario.state?.compilation_id || simulate.data.view_version !== scenario.state?.version)
  if (!scenario.active) return null
  return <section id="resilience-lab" className="paper-sheet mt-6 scroll-mt-4 p-5" aria-labelledby="resilience-title">
    <div className="flex flex-wrap items-baseline justify-between gap-2 border-b pb-3"><h2 id="resilience-title" className="font-display text-title-3 font-medium text-ink">Explore exposure</h2><span className="font-mono text-xs text-ink-soft">What-if · no changes to live papers</span></div>
    <div className="mt-4 grid gap-5 lg:grid-cols-[minmax(220px,1fr)_minmax(0,1.4fr)]">
      <div className="space-y-3"><label className="block text-sm font-medium" htmlFor="simulation-type">Hypothetical exposure</label>
        <select id="simulation-type" className="h-9 w-full rounded-md border border-input bg-background px-2 text-sm" value={type} onChange={(e) => { setType(e.target.value as SimulationScope['type']); setIds([]); simulate.reset() }}><option value="storage_site">Storage sites</option><option value="batch">Batches</option><option value="paper">Papers</option><option value="family">Question families</option><option value="instance">Questions</option></select>
        <fieldset className="max-h-52 space-y-2 overflow-auto"><legend className="sr-only">Select exposed items</legend>{options.map((option) => <label key={option.id} className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={ids.includes(option.id)} disabled={!ids.includes(option.id) && ids.length >= 10} onChange={(e) => { setIds(e.target.checked ? [...ids, option.id] : ids.filter((id) => id !== option.id)); simulate.reset() }} /><span>{option.label}</span></label>)}{!options.length && <p className="text-sm text-muted-foreground">No items available.</p>}</fieldset>
        <label className="flex items-start gap-2 text-sm"><input type="checkbox" className="mt-1" checked={checkReplacement} onChange={(e) => { setCheckReplacement(e.target.checked); simulate.reset() }} /> Check whether a replacement can be compiled</label>
        <Button type="button" disabled={!ids.length || simulate.isPending} onClick={() => simulate.mutate(ids.map((id) => ({ type, id })))}>{simulate.isPending ? 'Calculating…' : 'Calculate impact'}</Button>
      </div>
      <div aria-live="polite">{simulate.isError && <p role="alert" className="text-sm text-compromise">{simulate.error.message}</p>}{stale && <p className="text-sm text-compromise">Papers changed. Calculate again for the current assignments.</p>}{simulate.data && !stale && <div className="grid gap-4 sm:grid-cols-2"><Impact title="Current papers" impact={simulate.data.current} />{simulate.data.shared_baseline ? <Impact title="Shared-paper baseline" impact={simulate.data.shared_baseline} /> : <p className="text-sm text-ink-soft">{simulate.data.shared_baseline_reason}</p>}{simulate.data.replacement && <p className="border-t pt-2 text-sm sm:col-span-2">Replacement: {simulate.data.replacement.reason}</p>}</div>}</div>
    </div>
    <div className="mt-5 border-t pt-4"><Button type="button" variant="outline" size="sm" aria-expanded={rankingOpen} onClick={() => setRankingOpen(!rankingOpen)}>{rankingOpen ? 'Hide site analysis' : 'Compare single-site exposure'}</Button>
      {rankingOpen && <div className="mt-3 text-sm">{ranking.isPending ? 'Calculating…' : ranking.isError ? <p role="alert" className="text-compromise">{ranking.error.message}</p> : ranking.data && (!ranking.data.complete ? <p>More than {ranking.data.site_limit} active sites; a complete ranking is unavailable.</p> : <ol className="divide-y">{ranking.data.sites.map((site) => <li key={site.site_id} className="flex justify-between gap-3 py-2"><span>{site.site_name}</span><span className="font-mono">{nf.format(site.impact.affected_candidate_count)}</span></li>)}</ol>)}</div>}
    </div>
    <PolicyComparisonPanel key={`${scenario.scenario.id}-${scenario.blueprint.version}-${scenario.state?.version}-${scenario.families.length}`} scenario={scenario} />
  </section>
}

function Impact({ title, impact }: { title: string; impact: SimulationImpact }) {
  return <div className="border-t-2 border-ink pt-2"><h3 className="font-display text-lg">{title}</h3><p className="numeral mt-2 text-3xl text-ink">{nf.format(impact.affected_candidate_count)}</p><p className="text-xs text-ink-soft">of {nf.format(impact.total_candidate_count)} candidates in the recorded exposure</p><p className="mt-2 text-xs text-ink-soft">{nf.format(impact.outside_recorded_exposure)} outside recorded exposure · {nf.format(impact.uncertain_related_candidate_count)} uncertain related</p><p className="mt-2 text-xs">{impact.required_reserves ? `${impact.eligible_reserve_ids.length} eligible reserves for ${impact.required_reserves} affected papers` : 'No primary paper affected'}</p></div>
}
