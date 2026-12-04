import { ArrowDown, CircleHelp, LockKeyhole, ShieldAlert, Users, Vault } from 'lucide-react'
import { candidates, nf, paperName, type Impact, type Scenario } from '@/lib/api'
import { cn } from '@/lib/utils'

type Props = { scenario: Scenario; impact?: Impact | null; compact?: boolean }

/** Storage sites, the batches they supply and the centres that sit each paper. */
export function NetworkMap({ scenario, impact, compact }: Props) {
  const { network } = scenario
  const active = new Map((scenario.active?.forms ?? []).filter((f) => f.batch_id).map((f) => [f.batch_id as string, f]))
  const deployments = new Map(scenario.deployments.map((d) => [d.batch_id, d]))
  const affected = new Set(impact?.affected_batch_ids ?? [])
  const breached = new Set(impact?.scope_type === 'storage_site' ? [impact.scope_id] : [])
  const reserveSite = network.storage_sites.find((s) => s.id === network.reserve_storage_site_id)
  const sealed = (scenario.active?.forms ?? []).filter((f) => f.is_reserve)
  const compromisedReserves = new Set(impact?.compromised_reserve_ids ?? [])
  const uncertain = new Set((impact?.related ?? []).flatMap((r) => r.batch_ids).filter((id) => !affected.has(id)))
  const uncertainReserves = new Set((impact?.related ?? []).flatMap((r) => r.reserve_ids).filter((id) => !compromisedReserves.has(id)))
  return (
    <div className={cn('grid gap-4', compact ? 'md:grid-cols-4' : 'md:grid-cols-[repeat(3,minmax(0,1fr))_minmax(0,0.9fr)]')}>
      {network.batches.map((batch, index) => {
        const site = network.storage_sites.find((s) => s.id === batch.storage_site_id)!
        const form = active.get(batch.id)
        const deployment = deployments.get(batch.id)
        const switched = deployment && deployment.active_form_id !== deployment.original_form_id
        const exposed = affected.has(batch.id)
        const doubtful = uncertain.has(batch.id)
        const siteBreached = breached.has(site.id)
        return (
          <div key={batch.id} className="rise flex flex-col" style={{ animationDelay: `${index * 80}ms` }}>
            <div className={cn('relative rounded-lg border bg-card px-4 py-3 transition-colors', siteBreached && 'border-compromise bg-compromise-soft pulse-ring')}>
              <div className="flex items-center gap-2">
                <Vault className={cn('size-4', siteBreached ? 'text-compromise' : 'text-ink')} />
                <span className="text-sm font-semibold text-ink">{site.name}</span>
                {siteBreached && <span className="stamp ml-auto border-compromise text-compromise">Breach</span>}
              </div>
              <p className="mt-1 font-mono text-[11px] text-muted-foreground">{!form ? 'no paper compiled' : form.storage_site_id === site.id ? `holds the ${paperName(scenario, form.id)}` : `${batch.name} now sits ${paperName(scenario, form.id)}, held elsewhere`}</p>
            </div>
            <div className="flex justify-center py-1 text-border"><ArrowDown className="size-4" /></div>
            <div className={cn('flex-1 rounded-lg border bg-card p-4 transition-colors', exposed && 'border-compromise/70 bg-compromise-soft/70', doubtful && 'border-dashed border-uncertain bg-uncertain-soft', !exposed && !doubtful && switched && 'border-verified/60 bg-verified-soft/60')}>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="eyebrow">Batch</p>
                  <p className="font-display text-xl font-medium text-ink">{batch.name}</p>
                </div>
                {exposed ? <span className="stamp border-compromise text-compromise">Exposed</span> : doubtful ? <span className="stamp border-uncertain text-uncertain">Uncertain</span> : switched ? <span className="stamp border-verified text-verified">{form?.id.includes('reserve') ? 'Reserve active' : 'Replaced'}</span> : form ? <span className="stamp border-ink/50 text-ink">Sealed</span> : null}
              </div>
              <ul className="mt-3 space-y-1.5">
                {batch.centres.map((centre) => (
                  <li key={centre.id} className="flex items-center justify-between text-sm">
                    <span className="text-ink-soft">{centre.name}</span>
                    <span className="font-mono text-xs tabular-nums text-ink">{nf.format(centre.candidate_count)}</span>
                  </li>
                ))}
              </ul>
              <div className="mt-3 flex items-center justify-between border-t pt-2">
                <span className="flex items-center gap-1.5 text-xs text-muted-foreground"><Users className="size-3.5" /> candidates</span>
                <span className={cn('numeral text-2xl', exposed ? 'text-compromise' : doubtful ? 'text-uncertain' : 'text-ink')}>{nf.format(candidates(batch))}</span>
              </div>
            </div>
          </div>
        )
      })}
      {reserveSite && (
        <div className="rise flex flex-col" style={{ animationDelay: '260ms' }}>
          <div className="rounded-lg border border-dashed border-uncertain/60 bg-uncertain-soft/50 px-4 py-3">
            <div className="flex items-center gap-2"><LockKeyhole className="size-4 text-uncertain" /><span className="text-sm font-semibold text-ink">{reserveSite.name}</span></div>
            <p className="mt-1 font-mono text-[11px] text-muted-foreground">held apart from every primary paper</p>
          </div>
          <div className="flex justify-center py-1 text-border"><ArrowDown className="size-4" /></div>
          <div className="guilloche flex-1 rounded-lg border border-uncertain/40 bg-card p-4">
            <p className="eyebrow">Sealed reserves</p>
            <p className="numeral text-3xl text-uncertain">{sealed.length}</p>
            <ul className="mt-2 space-y-1">
              {sealed.map((form) => (
                <li key={form.id} className={cn('flex items-center justify-between font-mono text-[11px]', compromisedReserves.has(form.id) ? 'text-compromise' : uncertainReserves.has(form.id) ? 'text-uncertain' : 'text-ink-soft')}>
                  {paperName(scenario, form.id)} {compromisedReserves.has(form.id) ? <ShieldAlert className="size-3.5" /> : uncertainReserves.has(form.id) && <CircleHelp className="size-3.5" aria-label="Uncertain related exposure" />}
                </li>
              ))}
              {!sealed.length && <li className="text-xs text-muted-foreground">{scenario.compilation ? 'All reserves are in use' : 'Compile papers to seal reserves'}</li>}
            </ul>
          </div>
        </div>
      )}
    </div>
  )
}

/** Candidates who depend on the exposure and, when that is not everyone, the count if every centre shared one paper. */
export function Containment({ impact }: { impact: Impact }) {
  const total = impact.total_candidate_count
  const share = total ? impact.affected_candidate_count / total : 0
  return (
    <div className="grid gap-3">
      <div>
        <div className="mb-1 flex items-baseline justify-between text-sm"><span className="text-ink">Affected candidates</span><span className="numeral text-xl text-compromise">{nf.format(impact.affected_candidate_count)}</span></div>
        <div className="h-3 overflow-hidden rounded-full bg-muted"><div className="h-full rounded-full bg-compromise transition-[width] duration-700" style={{ width: `${Math.max(share * 100, 1.5)}%` }} /></div>
      </div>
      {impact.affected_candidate_count < total && (
        <div>
          <div className="mb-1 flex items-baseline justify-between text-sm"><span className="text-ink-soft">If every centre shared one paper</span><span className="numeral text-xl text-ink-soft">{nf.format(total)}</span></div>
          <div className="h-3 overflow-hidden rounded-full bg-muted"><div className="h-full w-full rounded-full bg-ink-soft/50" /></div>
        </div>
      )}
      <p className="text-xs text-muted-foreground">{nf.format(impact.affected_candidate_count)} of {nf.format(total)} candidates ({Math.round(share * 100)}%) depend on the exposed content. These are dependency counts for the synthetic scenario, not observed spread or resit decisions.</p>
    </div>
  )
}
