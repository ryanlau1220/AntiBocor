import { ArrowRight, FileText } from 'lucide-react'
import { DocumentSheet, StatusStamp } from '@/components/paper'
import { Button } from '@/components/ui/button'
import { batchOf, objectiveTitle, paperName, shortId, type Plan, type QuestionChange, type Scenario } from '@/lib/api'
import { previewCounts } from '@/lib/recovery'

const changeTone: Record<QuestionChange['change'], 'neutral' | 'uncertain' | 'verified'> = { retained: 'neutral', renumbered: 'uncertain', replaced: 'verified' }
const changeText: Record<QuestionChange['change'], string> = { retained: 'Kept', renumbered: 'Same family, new numbers', replaced: 'Replaced' }

/** REC-03: what each affected batch would sit if this plan were applied, question by question, with the real papers. Nothing changes until apply. */
export function AssignmentChanges({ plan, scenario }: { plan: Plan; scenario: Scenario }) {
  if (!plan.preview?.length) return null
  const pdf = (formId: string, kind: 'paper' | 'marking-scheme') =>
    plan.kind === 'reserve' ? `/api/forms/${formId}/${kind}` : `/api/recovery-plans/${plan.id}/forms/${formId}/${kind}`
  return (
    <DocumentSheet title="Before and after" folio="Not applied">
      <div className="space-y-5 px-5 pb-5">
        {plan.preview.map((p) => {
          const counts = previewCounts(p)
          return (
            <div key={p.batch_id} className="space-y-3">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <p className="font-display text-lg font-medium text-ink">{batchOf(scenario, p.batch_id)?.name ?? p.batch_id}</p>
                <p className="font-mono text-xs">
                  <span className="text-compromise">{paperName(scenario, p.before_form_id)}</span>
                  <ArrowRight className="mx-1 inline size-3" aria-label="would be replaced by" />
                  <span className="text-verified">{paperName(scenario, p.after_form_id)}</span>
                </p>
              </div>
              <table className="w-full text-sm">
                <caption className="sr-only">Questions before and after</caption>
                <thead><tr className="text-left text-[11px] text-muted-foreground"><th className="pb-1 font-normal">No.</th><th className="pb-1 font-normal">Objective</th><th className="pb-1 text-right font-normal">Marks</th><th className="pb-1 pl-3 font-normal">Change</th></tr></thead>
                <tbody>
                  {p.questions.map((q) => (
                    <tr key={q.number} className="border-t">
                      <td className="py-1.5 font-mono text-xs">{q.number}</td>
                      <td className="py-1.5 text-ink-soft">{objectiveTitle(scenario, q.objective_id)}</td>
                      <td className="py-1.5 text-right font-mono text-xs">{q.marks}</td>
                      <td className="flex flex-wrap gap-1.5 py-1.5 pl-3">
                        <StatusStamp tone={changeTone[q.change]}>{changeText[q.change]}</StatusStamp>
                        {q.exposed && <StatusStamp tone="compromise">Exposed</StatusStamp>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="text-xs text-ink-soft">{counts.retained} kept · {counts.renumbered} renumbered · {counts.replaced} replaced</p>
              <dl className="grid gap-1 text-xs sm:grid-cols-3">
                {([['Families kept', p.retained_family_ids], ['Families removed', p.removed_family_ids], ['Families added', p.added_family_ids]] as const).map(([label, ids]) => (
                  <div key={label}><dt className="text-muted-foreground">{label} ({ids.length})</dt><dd className="font-mono text-[10.5px] text-ink-soft">{ids.map(shortId).join(', ') || '—'}</dd></div>
                ))}
              </dl>
              <div className="flex gap-2">
                <Button asChild size="sm" variant="outline"><a href={pdf(p.after_form_id, 'paper')} target="_blank" rel="noreferrer"><FileText /> Paper PDF</a></Button>
                <Button asChild size="sm" variant="ghost"><a href={pdf(p.after_form_id, 'marking-scheme')} target="_blank" rel="noreferrer">Marking scheme PDF</a></Button>
              </div>
            </div>
          )
        })}
      </div>
    </DocumentSheet>
  )
}
