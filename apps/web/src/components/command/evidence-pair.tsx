import { MatchedPaper } from '@/components/matched-paper'
import type { Incident, Scenario } from '@/lib/api'
import { useT } from '@/lib/i18n'
/** The submitted evidence beside the original paper it matches. */
export function EvidencePair({ incident, scenario, selectedId, onSelect }: { incident: Incident; scenario: Scenario; selectedId?: string; onSelect: (instanceId: string) => void }) {
  const t = useT().command.evidence
  const report = incident.report
  return <section className="grid items-start gap-4 lg:grid-cols-2">
    <div className="border bg-sheet p-4"><p className="eyebrow">{t.title}</p><img className="mt-3 max-h-[340px] w-full object-contain" alt={t.alt} src={`/api/incidents/${incident.id}/evidence/${incident.evidence[0].sha256}`} /></div>
    {report && <MatchedPaper incident={incident} scenario={scenario} candidates={report.fusion.instances} selectedId={selectedId} onSelect={onSelect} />}
  </section>
}
