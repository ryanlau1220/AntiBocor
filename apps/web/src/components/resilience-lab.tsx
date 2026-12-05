import { useMutation, useQuery } from '@tanstack/react-query'
import { Meta } from '@/components/paper'
import { useEffect, useState } from 'react'
import type { SimulationImpact, SimulationResult, SimulationScope, SiteAnalysis } from '@/client'
import { Button } from '@/components/ui/button'
import { PolicyComparisonPanel } from '@/components/policy-comparison'
import { api, nf, paperName, questionLabel, type Scenario } from '@/lib/api'
import { useT } from '@/lib/i18n'
import { cn } from '@/lib/utils'
import { NativeSelect } from '@/components/ui/native-select'

/** A what-if never creates an incident or changes the issued assignments. */
export function ResilienceLab({ scenario }: { scenario: Scenario }) {
  const t = useT().resilience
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
  return <section id="resilience-lab" className="paper-sheet scroll-mt-4 p-5" aria-labelledby="resilience-title">
    <div className="flex flex-wrap items-baseline justify-between gap-2 border-b pb-3"><h2 id="resilience-title" className="font-display text-title-3 font-medium text-ink">{t.title}</h2></div>
    <div className={cn('mt-4 grid gap-6', (simulate.data || simulate.isError) && 'lg:grid-cols-[minmax(220px,1fr)_minmax(0,1.4fr)]')}>
      <div className="max-w-xl space-y-4"><label className="block text-sm font-medium" htmlFor="simulation-type">{t.hypothetical}</label>
        <NativeSelect id="simulation-type"  value={type} onChange={(e) => { setType(e.target.value as SimulationScope['type']); setIds([]); simulate.reset() }}>{(Object.keys(t.scopeTypes) as (keyof typeof t.scopeTypes)[]).map((kind) => <option key={kind} value={kind}>{t.scopeTypes[kind]}</option>)}</NativeSelect>
        <fieldset className="max-h-52 space-y-2 overflow-auto"><legend className="sr-only">{t.selectItems}</legend>{options.map((option) => <label key={option.id} className="flex min-h-10 items-center gap-3 text-sm"><input type="checkbox" checked={ids.includes(option.id)} disabled={!ids.includes(option.id) && ids.length >= 10} onChange={(e) => { setIds(e.target.checked ? [...ids, option.id] : ids.filter((id) => id !== option.id)); simulate.reset() }} /><span>{option.label}</span></label>)}{!options.length && <p className="text-sm text-muted-foreground">{t.noItems}</p>}</fieldset>
        <label className="flex min-h-10 items-center gap-3 text-sm"><input type="checkbox" checked={checkReplacement} onChange={(e) => { setCheckReplacement(e.target.checked); simulate.reset() }} /> {t.checkReplacement}</label>
        <Button type="button" disabled={!ids.length || simulate.isPending} onClick={() => simulate.mutate(ids.map((id) => ({ type, id })))}>{simulate.isPending ? t.calculating : t.calculate}</Button>
      </div>
      <div aria-live="polite">{simulate.isError && <p role="alert" className="text-sm text-compromise">{simulate.error.message}</p>}{stale && <p className="text-sm text-compromise">{t.stale}</p>}{simulate.data && !stale && <div className="grid gap-4 sm:grid-cols-2"><Impact title={t.currentPapers} impact={simulate.data.current} />{simulate.data.shared_baseline ? <Impact title={t.sharedBaseline} impact={simulate.data.shared_baseline} /> : <p className="text-sm text-ink-soft">{simulate.data.shared_baseline_reason}</p>}{simulate.data.replacement && <p className="border-t pt-2 text-sm sm:col-span-2">{t.replacement(simulate.data.replacement.reason)}</p>}</div>}</div>
    </div>
    <div className="mt-5 border-t pt-4"><Button type="button" variant="outline" size="sm" aria-expanded={rankingOpen} onClick={() => setRankingOpen(!rankingOpen)}>{rankingOpen ? t.hideSites : t.compareSites}</Button>
      {rankingOpen && <div className="mt-3 text-sm">{ranking.isPending ? t.calculating : ranking.isError ? <p role="alert" className="text-compromise">{ranking.error.message}</p> : ranking.data && (!ranking.data.complete ? <p>{t.tooManySites(ranking.data.site_limit)}</p> : <ol className="divide-y">{ranking.data.sites.map((site) => <li key={site.site_id} className="flex justify-between gap-3 py-2"><span>{site.site_name}</span><span className="font-mono">{nf.format(site.impact.affected_candidate_count)}</span></li>)}</ol>)}</div>}
    </div>
    <PolicyComparisonPanel key={`${scenario.scenario.id}-${scenario.blueprint.version}-${scenario.state?.version}-${scenario.families.length}`} scenario={scenario} />
  </section>
}

export function Impact({ title, impact }: { title: string; impact: SimulationImpact }) {
  const t = useT().resilience
  return <div className="border-t-2 border-ink pt-2"><h3 className="font-display text-lg">{title}</h3><p className="numeral mt-2 text-3xl text-ink">{nf.format(impact.affected_candidate_count)}</p><p className="text-xs text-ink-soft">{t.ofCandidates(nf.format(impact.total_candidate_count))}</p><p className="mt-2 text-xs text-ink-soft"><Meta><span>{t.outsideRecorded(nf.format(impact.outside_recorded_exposure))}</span><span>{t.uncertainRelated(nf.format(impact.uncertain_related_candidate_count))}</span></Meta></p><p className="mt-2 text-xs">{impact.required_reserves ? t.reserves(impact.eligible_reserve_ids.length, impact.required_reserves) : t.noPrimary}</p></div>
}
