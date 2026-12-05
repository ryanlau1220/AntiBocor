import { UncertainIcon } from '@/components/icons'
import { useQuery } from '@tanstack/react-query'
import { DocumentSheet, Empty } from '@/components/paper'
import { api, nf, paperName, scopeLabel, totalCandidates, type CumulativeExposure, type Scenario } from '@/lib/api'

/** REC-05: exposure confirmed by every incident so far. Structural siblings share an exposed family's arithmetic but are not confirmed, so they stay usable. */
export function CumulativeExposurePanel({ scenario }: { scenario: Scenario }) {
  const { data } = useQuery({ queryKey: ['scenario', 'exposure'], queryFn: () => api<CumulativeExposure>('/recovery/exposure') })
  if (!data || (data.incidents.length < 2 && !data.allocated_reserve_ids.length && !data.compromised_reserve_ids.length)) return null
  const reserves = (label: string, ids: string[]) => (
    <div><p className="text-[11px] text-muted-foreground">{label} ({ids.length})</p><p className="text-sm text-ink-soft">{ids.map((id) => paperName(scenario, id)).join(', ') || <Empty />}</p></div>
  )
  return (
    <DocumentSheet title="Exposure across incidents" folio={`${nf.format(data.affected_candidate_count)} of ${nf.format(totalCandidates(scenario))}`}>
      <div className="space-y-4 px-5 pb-5">
        <table className="w-full text-sm">
          <caption className="sr-only">Confirmed incidents</caption>
          <thead><tr className="text-left text-[11px] text-muted-foreground"><th className="pb-1 font-normal">Scope</th><th className="pb-1 font-normal">Status</th><th className="pb-1 text-right font-normal">Families</th><th className="pb-1 text-right font-normal">Candidates</th></tr></thead>
          <tbody>
            {data.incidents.map((i) => (
              <tr key={i.incident_id} className="border-t">
                <td className="py-1.5 text-ink-soft">{scopeLabel(i, scenario)}</td>
                <td className="py-1.5 text-ink-soft">{i.status}</td>
                <td className="py-1.5 text-right font-mono text-xs">{i.family_count}</td>
                <td className="py-1.5 text-right font-mono text-xs">{nf.format(i.affected_candidate_count)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div>
          <p className="mb-1 text-[11px] text-muted-foreground">Confirmed exposed families ({data.family_ids.length})</p>
        </div>
        {data.structural_siblings.length > 0 && (
          <div>
            <p className="mb-1 flex items-center gap-1 text-[11px] text-uncertain"><UncertainIcon aria-hidden="true" className="size-3" /> Same structure, not confirmed; still usable ({data.structural_siblings.length})</p>
          </div>
        )}
        <div className="grid gap-3 sm:grid-cols-2">
          {reserves('Compromised reserves', data.compromised_reserve_ids)}
          {reserves('Reserves already allocated', data.allocated_reserve_ids)}
        </div>
      </div>
    </DocumentSheet>
  )
}
