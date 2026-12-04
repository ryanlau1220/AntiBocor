import { Link } from '@tanstack/react-router'
import { PenLine } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { objectiveTitle, type Incident, type Scenario, type Shortage } from '@/lib/api'
import { shortageGap } from '@/lib/recovery'

const count = (value: number | null | undefined) => value ?? '—'

/** REC-04: per short slot, how many families it needs against what is left, exposed or held by papers in use, with a link to author the gap. */
export function ShortageCapacity({ incident, scenario, shortages }: { incident: Incident; scenario: Scenario; shortages: Shortage[] }) {
  return (
    <div className="overflow-x-auto rounded-md bg-card text-ink">
      <table className="w-full min-w-[560px] text-sm">
        <caption className="sr-only">Family capacity per objective</caption>
        <thead>
          <tr className="text-left text-[11px] text-muted-foreground">
            <th className="p-2 font-normal">Objective</th><th className="p-2 text-right font-normal">Marks</th><th className="p-2 text-right font-normal">Needed</th>
            <th className="p-2 text-right font-normal">Remaining families</th><th className="p-2 text-right font-normal">Remaining instances</th>
            <th className="p-2 text-right font-normal">Exposed</th><th className="p-2 text-right font-normal">Held by papers in use</th><th className="p-2"><span className="sr-only">Action</span></th>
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
                  <Button asChild size="sm" variant="outline"><Link to="/studio" search={{ objective: s.objective_id, incident: incident.id }}><PenLine /> Author {gap} {objectiveTitle(scenario, s.objective_id)} famil{gap > 1 ? 'ies' : 'y'}</Link></Button>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
