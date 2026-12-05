import { CandidateIcon, LeakIcon, ReserveIcon, UncertainIcon, VaultIcon } from '@/components/icons'
import { StatusStamp } from '@/components/paper'
import { candidates, nf, paperName, type Impact, type Scenario } from '@/lib/api'
import { useT } from '@/lib/i18n'
import { cn } from '@/lib/utils'

export type Selection =
  | { kind: 'storage_site'; id: string }
  | { kind: 'batch'; id: string }
  | { kind: 'centre'; id: string }
  | null

type Props = { scenario: Scenario; impact?: Impact | null; selection: Selection; onSelect: (selection: Selection) => void }

/** The interactive distribution atlas: storage sites, the batches they supply and the centres that sit each paper. */
export function Atlas({ scenario, impact, selection, onSelect }: Props) {
  const t = useT()
  const { network } = scenario
  const active = new Map((scenario.active?.forms ?? []).filter((f) => f.batch_id).map((f) => [f.batch_id as string, f]))
  const deployments = new Map(scenario.deployments.map((d) => [d.batch_id, d]))
  const sources = new Map((scenario.active_deployments?.batches ?? []).map((b) => [b.batch_id, b.active_form_source]))
  const affected = new Set(impact?.affected_batch_ids ?? [])
  const breached = new Set(impact?.scope_type === 'storage_site' ? [impact.scope_id] : [])
  const reserveSite = network.storage_sites.find((s) => s.id === network.reserve_storage_site_id)
  const sealed = (scenario.active?.forms ?? []).filter((f) => f.is_reserve)
  const compromisedReserves = new Set(impact?.compromised_reserve_ids ?? [])
  const uncertain = new Set((impact?.related ?? []).flatMap((r) => r.batch_ids).filter((id) => !affected.has(id)))
  const uncertainReserves = new Set((impact?.related ?? []).flatMap((r) => r.reserve_ids).filter((id) => !compromisedReserves.has(id)))
  return (
    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-[repeat(3,minmax(0,1fr))_minmax(0,0.9fr)]">
      {network.batches.map((batch, index) => {
        const site = network.storage_sites.find((s) => s.id === batch.storage_site_id)!
        const form = active.get(batch.id)
        const deployment = deployments.get(batch.id)
        const switched = deployment && deployment.active_form_id !== deployment.original_form_id
        const exposed = affected.has(batch.id)
        const doubtful = uncertain.has(batch.id)
        const siteBreached = breached.has(site.id)
        const selected = selection?.kind === 'storage_site' && selection.id === site.id
        return (
          <div key={batch.id} className="rise flex flex-col" style={{ animationDelay: `${index * 80}ms` }}>
            <button
              type="button"
              aria-pressed={selected}
              onClick={() => onSelect(selection?.kind === 'storage_site' && selection.id === site.id ? null : { kind: 'storage_site', id: site.id })}
              className={cn('relative w-full border border-rule bg-card px-4 py-3 text-left transition-colors hover:border-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink',
                siteBreached && 'border-compromise bg-compromise-soft pulse-ring', selected && 'outline-2 outline-offset-2 outline-ink')}
            >
              <span className="flex items-center gap-2">
                <VaultIcon aria-hidden="true" className={cn('size-4', siteBreached ? 'text-compromise' : 'text-ink')} />
                <span className="text-sm font-semibold text-ink">{site.name}</span>
                {siteBreached && <StatusStamp tone="compromise" icon={LeakIcon} className="ml-auto">{t.network.breach}</StatusStamp>}
              </span>
              {form && form.storage_site_id !== site.id && <span className="mt-1 block font-mono text-xs text-muted-foreground">{t.network.sitsElsewhere(batch.name, paperName(scenario, form.id))}</span>}
            </button>
            <div className="mx-auto h-6 w-px bg-rule" aria-hidden="true" />
            <div className={cn('flex flex-1 flex-col border border-rule bg-card transition-colors',
                exposed && 'border-compromise/70 bg-compromise-soft/70', doubtful && 'border-dashed border-uncertain bg-uncertain-soft',
                !exposed && !doubtful && switched && 'border-verified/60 bg-verified-soft/60')}>
              <button
                type="button"
                aria-pressed={selection?.kind === 'batch' && selection.id === batch.id}
                onClick={() => onSelect(selection?.kind === 'batch' && selection.id === batch.id ? null : { kind: 'batch', id: batch.id })}
                className={cn('w-full px-4 pt-4 text-left hover:text-verified focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink',
                  selection?.kind === 'batch' && selection.id === batch.id && 'outline-2 outline-offset-2 outline-ink')}
              >
                <span className="flex items-start justify-between gap-2">
                  <span className="block">
                    <span className="eyebrow block">{t.network.batch}</span>
                    <span className="font-display text-xl font-medium text-ink">{batch.name}</span>
                  </span>
                  {exposed ? <StatusStamp tone="compromise">{t.network.exposed}</StatusStamp> : doubtful ? <StatusStamp tone="uncertain">{t.network.uncertain}</StatusStamp> : switched ? <StatusStamp tone="verified">{sources.get(batch.id) === 'reserve' ? t.network.reserveActive : t.network.replaced}</StatusStamp> : form ? <StatusStamp tone="neutral">{t.network.sealed}</StatusStamp> : null}
                </span>
              </button>
              <ul className="mt-3 flex-1 space-y-1 px-3">
                {batch.centres.map((centre) => {
                  const centreSelected = selection?.kind === 'centre' && selection.id === centre.id
                  return (
                    <li key={centre.id}>
                      <button
                        type="button"
                        aria-pressed={centreSelected}
                        onClick={() => onSelect(centreSelected ? null : { kind: 'centre', id: centre.id })}
                        className={cn('flex min-h-10 w-full items-center justify-between gap-2 px-2 py-1 text-left text-sm transition-colors hover:bg-muted focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-ink', centreSelected && 'bg-muted outline-1 outline-ink')}
                      >
                        <span className="text-ink-soft">{centre.name}</span>
                        <span className="font-mono text-xs tabular-nums text-ink">{nf.format(centre.candidate_count)}</span>
                      </button>
                    </li>
                  )
                })}
              </ul>
              <span className="mx-4 mt-3 flex items-center justify-between border-t pt-2 pb-3">
                <span className="flex items-center gap-2 text-xs text-muted-foreground"><CandidateIcon className="size-3.5" aria-hidden="true" /><span className="sr-only">{t.network.candidates}</span></span>
                <span className={cn('numeral text-2xl', exposed ? 'text-compromise' : doubtful ? 'text-uncertain' : 'text-ink')}>{nf.format(candidates(batch))}</span>
              </span>
            </div>
          </div>
        )
      })}
      {reserveSite && (
        <div className="rise flex flex-col" style={{ animationDelay: '260ms' }}>
          <div className="border border-control bg-card px-4 py-3">
            <div className="flex items-center gap-2"><ReserveIcon aria-hidden="true" className="size-4 text-ink-soft" /><span className="text-sm font-semibold text-ink">{reserveSite.name}</span></div>
                      </div>
          <div className="mx-auto h-6 w-px bg-rule" aria-hidden="true" />
          <div className="flex-1 border border-control bg-card p-4">
          <button
            type="button"
            aria-pressed={selection?.kind === 'storage_site' && selection.id === reserveSite.id}
            onClick={() => onSelect(selection?.kind === 'storage_site' && selection.id === reserveSite.id ? null : { kind: 'storage_site', id: reserveSite.id })}
            className="block w-full text-left hover:text-verified focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink"
          >
            <span className="eyebrow block">{t.network.sealedReserves}</span>
            <span className="numeral block text-3xl text-ink">{sealed.length}</span>
          </button>
          <ul className="mt-3 space-y-2">
              {sealed.map((form) => (
                <li key={form.id} className={cn('flex items-center justify-between font-mono text-xs', compromisedReserves.has(form.id) ? 'text-compromise' : uncertainReserves.has(form.id) ? 'text-uncertain' : 'text-ink-soft')}>
                  {paperName(scenario, form.id)} {compromisedReserves.has(form.id) ? <LeakIcon className="size-3.5" aria-label={t.network.exposed} /> : uncertainReserves.has(form.id) && <UncertainIcon className="size-3.5" aria-label={t.network.uncertainExposure} />}
                </li>
              ))}
              {!sealed.length && <li className="text-xs text-muted-foreground">{scenario.compilation ? t.network.allReservesInUse : t.network.compileToSeal}</li>}
            </ul>
          </div>
        </div>
      )}
    </div>
  )
}
