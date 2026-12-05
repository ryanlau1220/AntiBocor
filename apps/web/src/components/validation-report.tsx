import { useQuery } from '@tanstack/react-query'
import { Meta } from '@/components/paper'
import { FileCheck, ListChecks } from 'lucide-react'
import { useState } from 'react'
import type { FairnessFlag, Overlap, QuestionProfile, ValidationReport } from '@/client'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from '@/components/ui/dialog'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { api, objectiveTitle, paperName, type Scenario } from '@/lib/api'
import { useT } from '@/lib/i18n'
import { cn } from '@/lib/utils'

/** Structural features of some questions, with every flagged feature marked. */
export function Structure({ questions, flagged = [] }: { questions: QuestionProfile[]; flagged?: FairnessFlag['check'][] }) {
  const ops = questions.reduce((s, q) => s + q.operations, 0)
  const shown = questions.reduce((s, q) => s + q.shown_values, 0)
  const digits = Math.max(0, ...questions.map((q) => q.answer_digits))
  const choice = questions.some((q) => q.kind === 'multiple_choice')
  const structured = questions.some((q) => q.kind === 'structured')
  const mark = (check: FairnessFlag['check']) => flagged.includes(check) && 'rounded-sm bg-compromise-soft px-1 font-semibold text-compromise'
  const part = (check: FairnessFlag['check'], text: string) => <span className={cn('whitespace-nowrap', mark(check))}>{text}</span>
  return (
    <>
      <Meta>
        {part('operations', `${ops} ops`)}{part('shown_values', `${shown} values`)}{part('answer_magnitude', `${digits}-digit`)}
        {flagged.includes('cognitive_level') && part('cognitive_level', [...new Set(questions.map((q) => q.cognitive_level))].join(' + '))}
      </Meta>
      {(choice || flagged.includes('kind')) && <span className={cn('ml-1.5 rounded border border-current px-1 text-[9.5px]', mark('kind'))}>{choice ? 'MCQ' : structured ? 'Structured' : 'Written'}</span>}
    </>
  )
}

export function FlagList({ flags, scenario }: { flags: FairnessFlag[]; scenario: Scenario }) {
  return (
    <ul className="grid gap-x-6 gap-y-1 text-xs text-compromise sm:grid-cols-2">
      {flags.map((f) => <li key={`${f.check}-${f.objective_id}`}><Meta>{objectiveTitle(scenario, f.objective_id)}{f.detail}</Meta></li>)}
    </ul>
  )
}

/** The per-paper validation report of any issued paper, including recovery replacements. */
export function ValidationReportDialog({ formId, scenario }: { formId: string; scenario: Scenario }) {
  const v = useT().validation
  const [open, setOpen] = useState(false)
  const endpoint = `/forms/${formId}/validation-report`
  const report = useQuery({ queryKey: ['validation', formId], queryFn: () => api<ValidationReport>(endpoint), enabled: open, retry: false })
  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild><Button variant="ghost" size="sm"><ListChecks aria-hidden="true" /> {v.open}</Button></DialogTrigger>
      <DialogContent aria-describedby={undefined} className="max-h-[85vh] overflow-y-auto sm:max-w-2xl">
        <DialogHeader><DialogTitle>{v.title(paperName(scenario, formId))}</DialogTitle></DialogHeader>
        {report.isError ? <p role="alert" className="text-sm text-compromise">{report.error.message}</p>
          : report.data ? <ValidationBody report={report.data} scenario={scenario} />
          : <p className="text-sm text-muted-foreground">{v.checking}</p>}
        <DialogFooter>
          <Button asChild variant="outline" size="sm"><a href={`/api${endpoint}`} download={`${formId}-validation-report.json`}><FileCheck aria-hidden="true" /> {v.download}</a></Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function ValidationBody({ report, scenario }: { report: ValidationReport; scenario: Scenario }) {
  const v = useT().validation
  const validated = report.instances.filter((i) => i.passed).length
  const exceeds = (o: Overlap) => !o.same_paper && (o.shared_families > report.max_shared_families || o.shared_instances > report.max_shared_instances)
  const copyName = (id: string) => `${v.copy(scenario.network.batches.find((b) => id.endsWith(`-${b.id}`))?.name ?? '?')}`
  return (
    <div className="space-y-5 text-sm">
      <div className="flex flex-wrap items-center gap-3">
        <Badge variant="outline" className={report.passed ? 'border-verified/40 bg-verified-soft text-verified' : 'border-compromise/40 bg-compromise-soft text-compromise'}>{report.passed ? v.passed : v.failed}</Badge>
        <span>{v.validated(validated, report.instances.length)}</span>
        {!report.blueprint_satisfied && <span className="text-compromise">{v.blueprintNotMet}</span>}
      </div>
      <section>
        <p className="eyebrow mb-1">{v.overlap}</p>
        <Table className="font-mono text-[11px]">
          <TableHeader>
            <TableRow><TableHead>{v.paper}</TableHead><TableHead>{v.families(report.max_shared_families)}</TableHead><TableHead>{v.questions(report.max_shared_instances)}</TableHead></TableRow>
          </TableHeader>
          <TableBody>
            {report.overlap.map((o) => (
              <TableRow key={o.form_id} className={cn(exceeds(o) && 'bg-compromise-soft text-compromise')}>
                <TableCell className="font-sans">{o.same_paper ? copyName(o.form_id) : paperName(scenario, o.form_id)}{o.same_paper && <Badge variant="outline" className="ml-2 text-muted-foreground">{v.samePaper}</Badge>}</TableCell>
                <TableCell>{o.shared_families}</TableCell>
                <TableCell>{o.shared_instances}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </section>
      <section className="space-y-2">
        <p className="eyebrow">{v.structure}</p>
        <ol className="space-y-1 font-mono text-[11px]">
          {report.profile.questions.map((q, n) => <li key={q.instance_id}>{v.marksOf(n + 1, objectiveTitle(scenario, q.objective_id), q.marks)} <Structure questions={[q]} flagged={report.flags.filter((f) => f.objective_id === q.objective_id).map((f) => f.check)} /></li>)}
        </ol>
        {report.flags.length > 0 && <FlagList flags={report.flags} scenario={scenario} />}
      </section>
      <section className="space-y-1">
        <p className="eyebrow">{v.artifacts}</p>
        <p className={cn('text-sm', report.artifacts.every((a) => a.intact) ? 'text-verified' : 'text-compromise')}>{report.artifacts.every((a) => a.intact) ? v.intact : v.altered}</p>
      </section>
    </div>
  )
}
