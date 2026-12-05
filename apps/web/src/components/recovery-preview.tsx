import { LeakIcon, PdfIcon, ReplacementIcon } from '@/components/icons'
import { DocumentSheet, Meta, StatusStamp } from '@/components/paper'
import { Button } from '@/components/ui/button'
import { batchOf, objectiveTitle, paperName, type Plan, type QuestionChange, type Scenario } from '@/lib/api'
import { previewCounts } from '@/lib/recovery'
import { useLocale } from '@/lib/i18n'

const changeTone: Record<QuestionChange['change'], 'neutral' | 'uncertain' | 'verified'> = { retained: 'neutral', renumbered: 'uncertain', replaced: 'verified' }
const changeText: Record<QuestionChange['change'], string> = { retained: 'Kept', renumbered: 'Same family, new numbers', replaced: 'Replaced' }

/** REC-03: what each affected batch would sit if this plan were applied, question by question, with the real papers. Nothing changes until apply. */
export function AssignmentChanges({ plan, scenario }: { plan: Plan; scenario: Scenario }) {
  const ms = useLocale().locale === 'ms'
  if (!plan.preview?.length) return null
  const pdf = (formId: string, kind: 'paper' | 'marking-scheme') =>
    plan.kind === 'reserve' ? `/api/forms/${formId}/${kind}` : `/api/recovery-plans/${plan.id}/forms/${formId}/${kind}`
  return (
    <DocumentSheet title={ms ? 'Sebelum dan selepas' : 'Before and after'} folio={ms ? 'Belum dilaksanakan' : 'Not applied'}>
      <div className="space-y-5 px-5 pb-5">
        {plan.preview.map((p) => {
          const counts = previewCounts(p)
          return (
            <div key={p.batch_id} className="space-y-3">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <p className="font-display text-lg font-medium text-ink">{batchOf(scenario, p.batch_id)?.name ?? p.batch_id}</p>
                <p className="font-mono text-xs">
                  <span className="text-compromise">{paperName(scenario, p.before_form_id)}</span>
                  <ReplacementIcon className="mx-1 inline size-3.5" aria-label={ms ? 'akan digantikan dengan' : 'would be replaced by'} />
                  <span className="text-verified">{paperName(scenario, p.after_form_id)}</span>
                </p>
              </div>
              <table className="w-full text-sm">
                <caption className="sr-only">{ms ? 'Soalan sebelum dan selepas' : 'Questions before and after'}</caption>
                <thead><tr className="text-left text-xs text-muted-foreground"><th className="pb-1 font-normal">{ms ? 'Bil.' : 'No.'}</th><th className="pb-1 font-normal">{ms ? 'Objektif' : 'Objective'}</th><th className="pb-1 text-right font-normal">{ms ? 'Markah' : 'Marks'}</th><th className="pb-1 pl-3 font-normal">{ms ? 'Perubahan' : 'Change'}</th></tr></thead>
                <tbody>
                  {p.questions.map((q) => (
                    <tr key={q.number} className="border-t">
                      <td className="py-2 font-mono text-xs">{q.number}</td>
                      <td className="py-2 text-ink-soft">{objectiveTitle(scenario, q.objective_id)}</td>
                      <td className="py-2 text-right font-mono text-xs">{q.marks}</td>
                      <td className="flex flex-wrap gap-2 py-2 pl-3">
                        <StatusStamp tone={changeTone[q.change]}>{ms ? ({ retained: 'Dikekalkan', renumbered: 'Keluarga sama, nombor baharu', replaced: 'Digantikan' } as const)[q.change] : changeText[q.change]}</StatusStamp>
                        {q.exposed && <StatusStamp tone="compromise" icon={LeakIcon}>{ms ? 'Terdedah' : 'Exposed'}</StatusStamp>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <p className="text-xs text-ink-soft"><Meta><span>{counts.retained} {ms ? 'dikekalkan' : 'kept'}</span><span>{counts.renumbered} {ms ? 'dinomborkan semula' : 'renumbered'}</span><span>{counts.replaced} {ms ? 'digantikan' : 'replaced'}</span></Meta></p>
              <p className="text-xs text-ink-soft"><Meta><span>{p.retained_family_ids.length} {ms ? 'keluarga dikekalkan' : 'families kept'}</span><span>{p.removed_family_ids.length} {ms ? 'dibuang' : 'removed'}</span><span>{p.added_family_ids.length} {ms ? 'ditambah' : 'added'}</span></Meta></p>
              <div className="flex gap-2">
                <Button asChild size="sm" variant="outline"><a href={pdf(p.after_form_id, 'paper')} target="_blank" rel="noreferrer"><PdfIcon aria-hidden="true" /> {ms ? 'PDF kertas' : 'Paper PDF'}</a></Button>
                <Button asChild size="sm" variant="ghost"><a href={pdf(p.after_form_id, 'marking-scheme')} target="_blank" rel="noreferrer">{ms ? 'PDF skema pemarkahan' : 'Marking scheme PDF'}</a></Button>
              </div>
            </div>
          )
        })}
      </div>
    </DocumentSheet>
  )
}
