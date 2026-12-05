import { useMutation } from '@tanstack/react-query'
import { ArrowRight } from 'lucide-react'
import type { SimulationResult } from '@/client'
import { Impact } from '@/components/resilience-lab'
import { Meta, StatusStamp } from '@/components/paper'
import { Button } from '@/components/ui/button'
import { api, type Scenario } from '@/lib/api'
import { useT } from '@/lib/i18n'

type Scope = { type: 'storage_site' | 'batch'; id: string }

/** Non-mutating "if this leaked": the same simulation the Compiler lab runs, for the site or batch selected on the atlas. */
export function ExposureWhatIf({ scenario, scope, name }: { scenario: Scenario; scope: Scope; name: string }) {
  const t = useT()
  const simulate = useMutation({ mutationFn: () => api<SimulationResult>('/resilience/simulate', { scopes: [scope], check_replacement: false }) })
  const result = simulate.data
  const stale = result && (result.compilation_id !== scenario.state?.compilation_id || result.view_version !== scenario.state?.version)
  const fresh = result && !stale ? result : null
  const reserves = fresh?.current
  return (
    <section aria-label={t.whatIf.title} className="mt-5 border-t border-rule pt-4">
      <div className="mb-2 flex items-center justify-between gap-2">
        <p className="eyebrow">{t.whatIf.title}</p>
        <StatusStamp tone="neutral" className="border-dashed">{t.resilience.hypotheticalStamp}</StatusStamp>
      </div>
      {!fresh && <Button type="button" size="sm" disabled={simulate.isPending} onClick={() => simulate.mutate()}>{simulate.isPending ? t.whatIf.running : t.whatIf.run(name)}</Button>}
      <div aria-live="polite" className="space-y-3">
        {simulate.isError && <p role="alert" className="mt-2 text-sm text-compromise">{simulate.error.message}</p>}
        {stale && <p className="mt-2 text-sm text-compromise">{t.resilience.stale}</p>}
        {fresh && reserves && (
          <>
            <p className="font-mono text-[11px] text-muted-foreground"><Meta>{name}{t.whatIf.snapshot(fresh.view_version)}</Meta></p>
            <div className="grid grid-cols-1 gap-4">
              <Impact title={t.resilience.currentPapers} impact={fresh.current} />
              {fresh.shared_baseline ? <Impact title={t.resilience.sharedBaseline} impact={fresh.shared_baseline} /> : <div className="border-t-2 border-rule pt-2"><h3 className="font-display text-lg">{t.resilience.sharedBaseline}</h3><p className="mt-2 text-xs text-ink-soft">{fresh.shared_baseline_reason ?? t.whatIf.noBaseline}</p></div>}
            </div>
            <p className="text-sm text-ink">
              {!reserves.required_reserves ? t.whatIf.nothingHeld : reserves.reserve_capacity_sufficient === false ? t.whatIf.reservesShort(reserves.eligible_reserve_ids.length, reserves.required_reserves) : t.whatIf.reservesCover}
            </p>
            <a href={`/compile?simulation_type=${scope.type}&simulation_id=${encodeURIComponent(scope.id)}#resilience-lab`} className="inline-flex items-center gap-2 text-sm font-medium text-ink underline underline-offset-4 hover:text-verified">{t.whatIf.open} <ArrowRight aria-hidden="true" className="size-4" /></a>
          </>
        )}
      </div>
    </section>
  )
}
