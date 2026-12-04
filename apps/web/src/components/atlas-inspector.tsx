import { ArrowRight, FileSearch, Layers3 } from 'lucide-react'
import { Link } from '@tanstack/react-router'
import { StatusStamp } from '@/components/paper'
import { Button } from '@/components/ui/button'
import { nf, paperName, totalCandidates, type Impact, type Scenario } from '@/lib/api'
import { useT } from '@/lib/i18n'
import { cn } from '@/lib/utils'
import type { Selection } from '@/components/atlas'

/** A summary of the current distribution and, when available, its shared-paper baseline. */
export function HeadlineBand({ scenario, latest, onCompileIsolated, onCompileShared, busy }: {
  scenario: Scenario
  latest?: { id: string; impact: Impact }
  onCompileIsolated: () => void
  onCompileShared: () => void
  busy: boolean
}) {
  const t = useT()
  const deployed = scenario.active_deployments
  const total = deployed?.total_candidate_count ?? totalCandidates(scenario)
  const baseline = deployed?.shared_baseline
  const worst = deployed?.worst_reach_candidate_count ?? 0
  const isolated = scenario.compilation?.mode !== 'shared'
  const headline = latest ? `${t.containment.affected}: ${nf.format(latest.impact.affected_candidate_count)} ${t.atlas.candidatesLabel}`
    : deployed && isolated ? t.atlas.isolatedHeadline(scenario.network.batches.length, total)
    : scenario.compilation ? t.atlas.sharedHeadline(total) : t.atlas.notCompiledHeadline
  const detail = latest ? t.containment.summary(latest.impact.affected_candidate_count, latest.impact.total_candidate_count, Math.round(latest.impact.total_candidate_count ? latest.impact.affected_candidate_count / latest.impact.total_candidate_count * 100 : 0))
    : deployed && isolated ? t.atlas.isolatedDetail(worst, total)
    : scenario.compilation ? t.atlas.sharedDetail(total) : t.atlas.notCompiledDetail
  return (
    <section aria-label={t.atlas.comparison} className="overflow-hidden border border-ink bg-ink text-sheet">
      <div className="grid md:grid-cols-[minmax(0,1.4fr)_minmax(16rem,0.6fr)]">
        <div className="p-6 sm:p-8">
          <p className="mb-3 font-mono text-[10px] uppercase tracking-[0.18em] text-sheet/70">{t.atlas.eyebrow}</p>
          <h2 className="max-w-2xl font-display text-3xl leading-tight text-sheet sm:text-4xl">{headline}</h2>
          <p className="mt-3 max-w-prose text-sm text-sheet/75">{detail}</p>
          <div className="mt-6 flex flex-wrap gap-2">
            {!scenario.compilation || !isolated ? (
              <Button disabled={busy} onClick={onCompileIsolated} className="border border-sheet bg-sheet text-ink hover:bg-sheet/90"><Layers3 /> {busy ? '…' : t.atlas.compileIsolated}</Button>
            ) : (
              <Button asChild className="border border-sheet bg-sheet text-ink hover:bg-sheet/90"><Link to="/forensics" search={{ incident: undefined }}><FileSearch /> {t.atlas.investigate}</Link></Button>
            )}
            {scenario.compilation && <Button variant="outline" disabled={busy} onClick={onCompileShared} className="border-sheet/40 bg-transparent text-sheet hover:bg-sheet/10 hover:text-sheet">{busy ? '…' : t.atlas.compileShared}</Button>}
          </div>
        </div>
        {deployed && baseline && isolated ? (
          <div aria-label={t.atlas.comparison} className="border-t border-sheet/20 bg-sheet/5 p-6 sm:p-8 md:border-t-0 md:border-l">
            <p className="mb-3 font-mono text-[10px] uppercase tracking-[0.18em] text-sheet/70">{t.atlas.comparison}</p>
            <dl className="grid grid-cols-2 gap-4">
              <div><dt className="text-sm text-sheet/75">{t.atlas.oneLeakReaches} · {t.atlas.compileIsolated}</dt><dd className="numeral mt-2 text-4xl text-sheet">{nf.format(worst)}</dd></div>
              <div><dt className="text-sm text-sheet/75">{t.atlas.oneLeakReaches} · {t.stage.sharedBaseline}</dt><dd className="numeral mt-2 text-4xl text-sheet">{nf.format(baseline.reach_candidate_count)}</dd></div>
            </dl>
            <p className="mt-4 font-mono text-[11px] text-sheet/70">{scenario.active?.forms.length ?? 0} {t.atlas.papersLabel} · {deployed.shared_families_between_papers} {t.atlas.sharedFamiliesLabel}</p>
          </div>
        ) : (
          <div className="flex items-end justify-between gap-4 border-t border-sheet/20 bg-sheet/5 p-6 sm:p-8 md:border-t-0 md:border-l">
            <div><p className="font-mono text-[10px] uppercase tracking-[0.18em] text-sheet/70">{t.atlas.population}</p><p className="numeral mt-2 text-5xl text-sheet">{nf.format(total)}</p><p className="mt-1 text-sm text-sheet/75">{t.atlas.candidatesLabel}</p></div>
            <div className="text-right"><p className="numeral text-3xl text-sheet">{scenario.network.storage_sites.filter((site) => site.id !== scenario.network.reserve_storage_site_id).length}</p><p className="text-sm text-sheet/75">{t.atlas.vaultsLabel}</p></div>
          </div>
        )}
      </div>
    </section>
  )
}

/** Facts about whatever the examiner selected on the atlas: current paper, population and exposure. */
export function AtlasInspector({ scenario, selection, impact, latestIncidentId }: {
  scenario: Scenario
  selection: Selection
  impact?: Impact | null
  latestIncidentId?: string
}) {
  const t = useT()
  const { network } = scenario
  const deployments = new Map(scenario.deployments.map((d) => [d.batch_id, d]))
  let body: { title: string; kind: 'storage_site' | 'batch' | 'centre'; paper: string | null; paperSource?: string; siteName: string; population: number; centres: number; exposure: 'exposed' | 'uncertain' | 'none' } | null = null
  if (selection?.kind === 'storage_site') {
    const site = network.storage_sites.find((s) => s.id === selection.id)
    if (site) {
      const batches = network.batches.filter((b) => b.storage_site_id === site.id)
      const exposedBatches = batches.filter((b) => impact?.affected_batch_ids?.includes(b.id))
      const uncertainBatches = batches.filter((b) => impact?.related?.some((r) => r.batch_ids.includes(b.id) && !impact.affected_batch_ids.includes(b.id)))
      const population = batches.reduce((sum, b) => sum + b.centres.reduce((s, c) => s + c.candidate_count, 0), 0)
      const forms = scenario.active?.forms.filter((f) => batches.some((b) => b.id === f.batch_id)) ?? []
      body = { title: site.name, kind: 'storage_site', paper: forms.length ? forms.map((f) => paperName(scenario, f.id)).join(', ') : null, siteName: site.name,
               population, centres: batches.reduce((sum, b) => sum + b.centres.length, 0),
               exposure: exposedBatches.length ? 'exposed' : uncertainBatches.length ? 'uncertain' : 'none' }
    }
  } else if (selection?.kind === 'batch') {
    const batch = network.batches.find((b) => b.id === selection.id)
    if (batch) {
      const deployment = deployments.get(batch.id)
      const form = scenario.active?.forms.find((f) => f.batch_id === batch.id)
      body = { title: batch.name, kind: 'batch', paper: form ? paperName(scenario, form.id) : null,
               paperSource: deployment && deployment.active_form_id !== deployment.original_form_id ? 'replaced' : undefined,
               siteName: network.storage_sites.find((s) => s.id === batch.storage_site_id)?.name ?? '',
               population: batch.centres.reduce((s, c) => s + c.candidate_count, 0), centres: batch.centres.length,
               exposure: impact?.affected_batch_ids?.includes(batch.id) ? 'exposed' : impact?.related?.some((r) => r.batch_ids.includes(batch.id)) ? 'uncertain' : 'none' }
    }
  } else if (selection?.kind === 'centre') {
    for (const batch of network.batches) {
      const centre = batch.centres.find((c) => c.id === selection.id)
      if (centre) {
        const form = scenario.active?.forms.find((f) => f.batch_id === batch.id)
        body = { title: centre.name, kind: 'centre', paper: form ? paperName(scenario, form.id) : null,
                 siteName: network.storage_sites.find((s) => s.id === batch.storage_site_id)?.name ?? '',
                 population: centre.candidate_count, centres: 1,
                 exposure: impact?.affected_batch_ids?.includes(batch.id) ? 'exposed' : impact?.related?.some((r) => r.batch_ids.includes(batch.id)) ? 'uncertain' : 'none' }
        break
      }
    }
  }
  return (
    <aside aria-label={t.atlas.inspector} className="paper-sheet flex flex-col p-5">
      <p className="eyebrow mb-1">{t.atlas.inspector}</p>
      {!body ? (
        <>
          <p className="text-sm text-ink-soft">{t.atlas.inspectorEmpty}</p>
          <ReserveList scenario={scenario} impact={impact} />
        </>
      ) : (
        <>
          <h3 className="font-display text-xl text-ink">{body.title}</h3>
          <p className="mt-0.5 text-xs text-muted-foreground">{body.kind === 'storage_site' ? (scenario.network.reserve_storage_site_id === selection?.id ? t.atlas.reserveStore : t.atlas.vault) : body.kind === 'batch' ? t.network.batch : t.network.candidates} · {body.siteName}</p>
          <dl className="mt-4 space-y-3 text-sm">
            <div className="flex items-baseline justify-between gap-3">
              <dt className="text-ink-soft">{t.atlas.currentPaper}</dt>
              <dd className="min-w-0 text-right font-mono text-xs break-words text-ink">{body.paper ?? t.network.noPaper}{body.paperSource && body.paperSource !== 'original' ? ` (${body.paperSource})` : ''}</dd>
            </div>
            <div className="flex items-baseline justify-between gap-3">
              <dt className="text-ink-soft">{t.atlas.population}</dt>
              <dd className="numeral text-xl text-ink">{nf.format(body.population)}</dd>
            </div>
            <div className="flex items-baseline justify-between gap-3">
              <dt className="text-ink-soft">{t.atlas.centres(body.centres)}</dt>
              <dd />
            </div>
            <div className="flex items-baseline justify-between gap-3">
              <dt className="text-ink-soft">{t.atlas.exposure}</dt>
              <dd>{body.exposure === 'exposed' ? <StatusStamp tone="compromise">{t.network.exposed}</StatusStamp> : body.exposure === 'uncertain' ? <StatusStamp tone="uncertain">{t.network.uncertain}</StatusStamp> : <span className="text-sm text-ink-soft">{t.atlas.noRecordedExposure}</span>}</dd>
            </div>
          </dl>
          {body.exposure === 'exposed' && latestIncidentId && (
            <Link to="/recovery" search={{ incident: latestIncidentId }} className="mt-4 inline-flex h-9 items-center gap-2 rounded-md border border-compromise bg-compromise-soft px-4 text-sm font-medium text-compromise hover:bg-compromise-soft/70">
              {t.atlas.openRecovery} <ArrowRight className="size-4" />
            </Link>
          )}
          {scenario.active && selection && (selection.kind === 'storage_site' || selection.kind === 'batch') && (
            <a href={`/compile?simulation_type=${selection.kind}&simulation_id=${encodeURIComponent(selection.id)}#resilience-lab`} className="mt-4 inline-flex text-sm font-medium text-ink underline underline-offset-4 hover:text-verified">Explore this exposure <ArrowRight className="ml-2 size-4" /></a>
          )}
          <Link to="/network" className="mt-4 inline-flex text-xs text-ink-soft underline underline-offset-2 hover:text-ink">{t.atlas.editNetwork}</Link>
        </>
      )}
    </aside>
  )
}

function ReserveList({ scenario, impact }: { scenario: Scenario; impact?: Impact | null }) {
  const t = useT()
  const reserves = (scenario.active?.forms ?? []).filter((f) => f.is_reserve)
  const compromised = new Set(impact?.compromised_reserve_ids ?? [])
  const uncertain = new Set(impact?.related?.flatMap((r) => r.reserve_ids) ?? [])
  if (!reserves.length && !scenario.compilation) return null
  return (
    <div className="mt-6 border-t border-rule pt-4">
      <p className="eyebrow mb-2">{t.atlas.reserves}</p>
      {reserves.length ? (
        <ul className="space-y-1.5">
          {reserves.map((form) => {
            const state = scenario.active_deployments?.reserves.find((r) => r.form_id === form.id)
            return (
              <li key={form.id} className="flex items-center justify-between font-mono text-[11px]">
                <span className="text-ink-soft">{paperName(scenario, form.id)}</span>
                <span className={cn('uppercase tracking-wide', compromised.has(form.id) ? 'text-compromise' : uncertain.has(form.id) ? 'text-uncertain' : state?.status === 'assigned' ? 'text-verified' : 'text-muted-foreground')}>
                  {compromised.has(form.id) ? t.network.exposed : uncertain.has(form.id) ? t.network.uncertain : state?.status ?? t.network.sealed}
                </span>
              </li>
            )
          })}
        </ul>
      ) : <p className="text-xs text-muted-foreground">{t.network.compileToSeal}</p>}
    </div>
  )
}
