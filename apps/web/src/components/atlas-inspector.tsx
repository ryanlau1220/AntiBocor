import { ArrowRight, FileSearch, Layers3 } from 'lucide-react'
import { Link } from '@tanstack/react-router'
import { StatusStamp } from '@/components/paper'
import { nf, paperName, type Impact, type Scenario } from '@/lib/api'
import { useT } from '@/lib/i18n'
import { cn } from '@/lib/utils'
import type { Selection } from '@/components/atlas'

/** The five-second story: what one leaked paper reaches under the current deployment versus the shared-paper baseline. */
export function HeadlineBand({ scenario, latest, onCompileIsolated, onCompileShared, busy }: {
  scenario: Scenario
  latest?: { id: string; impact: Impact }
  onCompileIsolated: () => void
  onCompileShared: () => void
  busy: boolean
}) {
  const t = useT()
  const deployed = scenario.active_deployments
  const total = deployed?.total_candidate_count ?? 0
  const baseline = deployed?.shared_baseline
  const worst = deployed?.worst_reach_candidate_count ?? 0
  const isolated = scenario.compilation?.mode !== 'shared'
  return (
    <section aria-label={t.atlas.comparison} className="paper-sheet p-6">
      <div className="grid gap-8 md:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <div>
          <p className="eyebrow mb-2">{t.atlas.eyebrow}</p>
          {latest ? (
            <>
              <h2 className="font-display text-2xl leading-tight text-ink">{t.containment.affected}: {nf.format(latest.impact.affected_candidate_count)} {t.atlas.candidatesLabel}</h2>
              <p className="mt-2 max-w-prose text-sm text-ink-soft">{t.containment.summary(latest.impact.affected_candidate_count, latest.impact.total_candidate_count, Math.round(latest.impact.total_candidate_count ? latest.impact.affected_candidate_count / latest.impact.total_candidate_count * 100 : 0))}</p>
            </>
          ) : deployed && isolated ? (
            <>
              <h2 className="font-display text-2xl leading-tight text-ink">{t.atlas.isolatedHeadline(scenario.network.storage_sites.filter((s) => s.id !== scenario.network.reserve_storage_site_id).length, total)}</h2>
              <p className="mt-2 max-w-prose text-sm text-ink-soft">{t.atlas.isolatedDetail(worst, total)}</p>
            </>
          ) : scenario.compilation ? (
            <>
              <h2 className="font-display text-2xl leading-tight text-ink">{t.atlas.sharedHeadline(total)}</h2>
              <p className="mt-2 max-w-prose text-sm text-ink-soft">{t.atlas.sharedDetail(total)}</p>
            </>
          ) : (
            <>
              <h2 className="font-display text-2xl leading-tight text-ink">{t.atlas.notCompiledHeadline}</h2>
              <p className="mt-2 max-w-prose text-sm text-ink-soft">{t.atlas.notCompiledDetail}</p>
            </>
          )}
          <div className="mt-5 flex flex-wrap gap-2">
            {!scenario.compilation || !isolated ? (
              <button type="button" disabled={busy} onClick={onCompileIsolated} className="inline-flex h-9 items-center gap-2 rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground shadow hover:bg-primary/90 disabled:pointer-events-none disabled:opacity-50">
                <Layers3 className="size-4" /> {busy ? '…' : t.atlas.compileIsolated}
              </button>
            ) : (
              <Link to="/forensics" search={{ incident: undefined }} className="inline-flex h-9 items-center gap-2 rounded-md bg-primary px-4 text-sm font-medium text-primary-foreground shadow hover:bg-primary/90">
                <FileSearch className="size-4" /> {t.atlas.investigate}
              </Link>
            )}
            {scenario.compilation && (
              <button type="button" disabled={busy} onClick={onCompileShared} className="inline-flex h-9 items-center gap-2 rounded-md border border-input bg-background px-4 text-sm font-medium shadow-sm hover:bg-canvas disabled:pointer-events-none disabled:opacity-50">
                {busy ? '…' : t.atlas.compileShared}
              </button>
            )}
          </div>
        </div>
        {deployed && baseline && isolated && (
          <div aria-label={t.atlas.comparison} className="border-l border-rule pl-6">
            <p className="eyebrow mb-3">{t.atlas.comparison}</p>
            <dl className="space-y-4">
              <div>
                <dt className="text-sm text-ink-soft">{t.atlas.oneLeakReaches} · {t.pages.compile}</dt>
                <dd className="numeral text-3xl text-verified">{nf.format(worst)}</dd>
              </div>
              <div>
                <dt className="text-sm text-ink-soft">{t.atlas.oneLeakReaches} · {t.stage.sharedBaseline}</dt>
                <dd className="numeral text-3xl text-compromise">{nf.format(baseline.reach_candidate_count)}</dd>
              </div>
            </dl>
            <p className="mt-4 font-mono text-[11px] text-muted-foreground">{scenario.active?.forms.length ?? 0} {t.atlas.papersLabel} · {deployed.shared_families_between_papers} {t.atlas.sharedFamiliesLabel}</p>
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
      const form = scenario.active?.forms.find((f) => batches.some((b) => b.id === f.batch_id))
      body = { title: site.name, kind: 'storage_site', paper: form ? paperName(scenario, form.id) : null, siteName: site.name,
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
              <dd className="font-mono text-xs text-ink">{body.paper ?? t.network.noPaper}{body.paperSource && body.paperSource !== 'original' ? ` (${body.paperSource})` : ''}</dd>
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
          <Link to="/network" className="mt-4 inline-flex text-xs text-ink-soft underline underline-offset-2 hover:text-ink">Edit the distribution network</Link>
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
