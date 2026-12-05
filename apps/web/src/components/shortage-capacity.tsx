import { Link } from '@tanstack/react-router'
import { PenLine } from 'lucide-react'
import { Empty } from '@/components/paper'
import { Button } from '@/components/ui/button'
import { objectiveTitle, type Incident, type Scenario, type Shortage } from '@/lib/api'
import { useT } from '@/lib/i18n'
import { shortageGap } from '@/lib/recovery'

const count = (value: number | null | undefined) => value ?? <Empty />

/** REC-04: per short slot, how many families it needs against what is left, exposed or held by papers in use, with a link to author the gap. */
export function ShortageCapacity({ incident, scenario, shortages }: { incident: Incident; scenario: Scenario; shortages: Shortage[] }) {
  const t = useT().resilience
  return (
    <div className="overflow-x-auto rounded-md bg-card text-ink">
      <table className="w-full min-w-[560px] text-sm">
        <caption className="sr-only">{t.capacity}</caption>
        <thead>
          <tr className="text-left text-[11px] text-muted-foreground">
            <th className="p-2 font-normal">{t.objective}</th><th className="p-2 text-right font-normal">{t.marks}</th><th className="p-2 text-right font-normal">{t.needed}</th>
            <th className="p-2 text-right font-normal">{t.remainingFamilies}</th><th className="p-2 text-right font-normal">{t.remainingInstances}</th>
            <th className="p-2 text-right font-normal">{t.exposed}</th><th className="p-2 text-right font-normal">{t.heldInUse}</th><th className="p-2"><span className="sr-only">{t.action}</span></th>
          </tr>
        </thead>
        <tbody>
          {shortages.map((s, n) => {
            const gap = shortageGap(s)
            return (
              <tr key={`${s.objective_id}-${s.marks}-${n}`} className="border-t">
                <td className="p-2">{objectiveTitle(scenario, s.objective_id)}</td>
                <td className="p-2 text-right font-mono text-xs">{s.marks}</td>
                <td className="p-2 text-right font-mono text-xs">{s.needed}</td>
                <td className="p-2 text-right font-mono text-xs text-compromise">{s.available}</td>
                <td className="p-2 text-right font-mono text-xs">{count(s.remaining_instances)}</td>
                <td className="p-2 text-right font-mono text-xs">{count(s.exposed_families)}</td>
                <td className="p-2 text-right font-mono text-xs">{count(s.in_use_families)}</td>
                <td className="p-2 text-right">
                  <Button asChild size="sm" variant="outline"><Link to="/studio" search={{ objective: s.objective_id, incident: incident.id }}><PenLine aria-hidden="true" /> {t.author(gap, objectiveTitle(scenario, s.objective_id))}</Link></Button>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
