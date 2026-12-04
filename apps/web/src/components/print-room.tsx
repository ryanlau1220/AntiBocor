import { FileText, ScrollText } from 'lucide-react'
import { useState } from 'react'
import { Question } from '@/components/question'
import { Button } from '@/components/ui/button'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { ValidationReportDialog } from '@/components/validation-report'
import { batchOf, nf, objectiveTitle, paperName, siteOf, type Compilation, type ExamForm, type Scenario } from '@/lib/api'
import { useLocale, useT } from '@/lib/i18n'
import { cn } from '@/lib/utils'

const mytTime = (iso: string, locale: string) => new Date(iso).toLocaleString(locale === 'ms' ? 'ms-MY' : 'en-MY', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kuala_Lumpur' })

function sharedFamilies(a: ExamForm, b: ExamForm) {
  const families = new Set(a.instances.map((item) => item.family_id))
  return new Set(b.instances.map((item) => item.family_id).filter((id) => families.has(id))).size
}

/** What one paper adds up to: its overlap with the others and what its leak would reach. */
export function paperFacts(form: ExamForm, forms: ExamForm[], compilation: Compilation, scenario: Scenario) {
  const overlap = Math.max(0, ...forms.filter((other) => other.id !== form.id).map((other) => sharedFamilies(form, other)))
  const flags = compilation.fairness.flags.filter((flag) => flag.form_ids.includes(form.id)).length
  const reach = scenario.active_deployments?.reach.find((item) => item.form_id === form.id)?.reach_candidate_count ?? null
  const candidates = batchOf(scenario, form.batch_id)?.centres.reduce((sum, centre) => sum + centre.candidate_count, 0) ?? null
  return { overlap, flags, reach, candidates }
}

/** Every paper in one compact row; one paper opens in full, two open side by side. */
export function PrintRoom({ scenario, compilation, forms }: { scenario: Scenario; compilation: Compilation; forms: ExamForm[] }) {
  const t = useT().paperRoom
  const [selected, setSelected] = useState(forms[0]?.id)
  const [compared, setCompared] = useState<string[]>([])
  const open = forms.filter((form) => (compared.length === 2 ? compared.includes(form.id) : form.id === (forms.some((f) => f.id === selected) ? selected : forms[0]?.id)))
  const comparing = compared.length === 2
  const toggle = (id: string) => setCompared((current) => current.includes(id) ? current.filter((item) => item !== id) : current.length < 2 ? [...current, id] : [current[1], id])
  return (
    <div className="space-y-4">
      <div className="paper-sheet max-h-[min(22rem,40vh)] overflow-auto">
        <Table className="min-w-[640px] text-sm">
          <caption className="sr-only">{t.index}</caption>
          <TableHeader className="sticky top-0 bg-card">
            <TableRow>
              <TableHead>{t.paper}</TableHead>
              <TableHead className="text-right">{t.marksQuestions}</TableHead>
              <TableHead className="text-right">{t.candidates}</TableHead>
              <TableHead className="text-right">{t.leakReaches}</TableHead>
              <TableHead className="text-right">{t.overlap}</TableHead>
              <TableHead className="text-right">{t.flags}</TableHead>
              <TableHead className="text-right">{t.compare}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {forms.map((form) => {
              const facts = paperFacts(form, forms, compilation, scenario)
              const name = paperName(scenario, form.id)
              const isOpen = open.some((item) => item.id === form.id)
              return (
                <TableRow key={form.id} data-state={isOpen ? 'selected' : undefined} className="[content-visibility:auto]">
                  <TableCell className="whitespace-normal">
                    <button type="button" aria-pressed={isOpen} onClick={() => { setSelected(form.id); setCompared([]) }} className="text-left font-medium text-ink underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink">{name}</button>
                    <span className="block font-mono text-[11px] text-muted-foreground">{siteOf(scenario, form.storage_site_id)?.name}{form.is_reserve ? ` · ${t.reserve}` : ''}</span>
                  </TableCell>
                  <TableCell className="text-right font-mono text-xs">{form.total_marks} · {form.instances.length}</TableCell>
                  <TableCell className="text-right font-mono text-xs">{facts.candidates === null ? '—' : nf.format(facts.candidates)}</TableCell>
                  <TableCell className="text-right font-mono text-xs">{facts.reach === null ? '—' : nf.format(facts.reach)}</TableCell>
                  <TableCell className="text-right font-mono text-xs">{facts.overlap}</TableCell>
                  <TableCell className={cn('text-right font-mono text-xs', facts.flags && 'text-compromise')}>{facts.flags}</TableCell>
                  <TableCell className="text-right"><input type="checkbox" className="size-4" aria-label={t.compareWith(name)} checked={compared.includes(form.id)} onChange={() => toggle(form.id)} /></TableCell>
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
      </div>
      {comparing ? <CompareView scenario={scenario} forms={open as [ExamForm, ExamForm]} onClose={() => setCompared([])} /> : open[0] && <PaperDetail form={open[0]} scenario={scenario} />}
    </div>
  )
}

function PaperDetail({ form, scenario, compact = false }: { form: ExamForm; scenario: Scenario; compact?: boolean }) {
  const t = useT()
  const p = t.paperRoom
  const batch = batchOf(scenario, form.batch_id)
  const artifact = scenario.artifacts.find((a) => a.form_id === form.id && a.kind === 'paper') as { sha256?: string } | undefined
  const sitting = scenario.active_sittings[form.id]
  const { locale } = useLocale()
  return (
    <article aria-label={paperName(scenario, form.id)} className="paper-sheet flex min-w-0 flex-col p-5">
      <div className="flex items-start justify-between gap-2 border-b pb-3">
        <div className="min-w-0">
          <p className={cn('stamp', form.is_reserve ? 'border-control text-ink-soft' : 'border-ink text-ink')}>{form.is_reserve ? p.reserve : batch?.name}</p>
          <p className="mt-2 font-mono text-[11px] text-muted-foreground">{paperName(scenario, form.id)} · {siteOf(scenario, form.storage_site_id)?.name}</p>
          {sitting && <p className="mt-1 text-[11px] text-muted-foreground">{sitting.paper_code} · {mytTime(sitting.starts_at, locale)} MYT</p>}
        </div>
        <div className="text-right"><p className="numeral text-2xl text-ink">{form.total_marks}</p><p className="text-[10px] text-muted-foreground">{t.printRoom.marks}</p></div>
      </div>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Button asChild variant="outline" size="sm"><a href={`/api/forms/${form.id}/paper`} target="_blank" rel="noreferrer"><FileText /> {p.paperPdf}</a></Button>
        <Button asChild variant="ghost" size="sm"><a href={`/api/forms/${form.id}/marking-scheme`} target="_blank" rel="noreferrer"><ScrollText /> {p.markingScheme}</a></Button>
        <ValidationReportDialog formId={form.id} scenario={scenario} />
      </div>
      <Tabs defaultValue="questions" className="mt-3 min-w-0">
        <TabsList variant="line" aria-label={paperName(scenario, form.id)}><TabsTrigger value="questions">{p.questions(form.instances.length)}</TabsTrigger><TabsTrigger value="pdf">{p.pdf}</TabsTrigger></TabsList>
        <TabsContent value="questions"><ol className={cn('space-y-3 overflow-y-auto pr-1', compact ? 'max-h-[60vh]' : 'max-h-[min(34rem,60vh)]')}>{form.instances.map((item, n) => <li key={item.id}><Question item={item} number={n + 1} compact /></li>)}</ol></TabsContent>
        <TabsContent value="pdf"><iframe title={p.pdfOf(paperName(scenario, form.id))} src={`/api/forms/${form.id}/paper#navpanes=0`} className="h-[min(34rem,60vh)] w-full border" /></TabsContent>
      </Tabs>
      {artifact?.sha256 && <p className="mt-2 truncate font-mono text-[10px] text-muted-foreground">sha256 {artifact.sha256}</p>}
    </article>
  )
}

function CompareView({ scenario, forms, onClose }: { scenario: Scenario; forms: [ExamForm, ExamForm]; onClose: () => void }) {
  const tt = useT()
  const t = tt.printRoom
  const [a, b] = forms
  const marksBy = (form: ExamForm) => {
    const map = new Map<string, number>()
    for (const item of form.instances) map.set(item.objective_id, (map.get(item.objective_id) ?? 0) + item.marks)
    return map
  }
  const [marksA, marksB] = [marksBy(a), marksBy(b)]
  const objectives = [...new Set([...marksA.keys(), ...marksB.keys()])]
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <p className="eyebrow">{t.comparisonOf(paperName(scenario, a.id), paperName(scenario, b.id))}</p>
        <Button variant="outline" size="sm" onClick={onClose}>{tt.paperRoom.closeComparison}</Button>
      </div>
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <PaperDetail form={a} scenario={scenario} compact />
        <PaperDetail form={b} scenario={scenario} compact />
      </div>
      <div className="paper-sheet p-5">
        <p className="eyebrow mb-3">{t.marksPerObjective}</p>
        <Table className="font-mono text-[11px]">
          <TableHeader><TableRow><TableHead className="font-sans" /><TableHead>{paperName(scenario, a.id)}</TableHead><TableHead>{paperName(scenario, b.id)}</TableHead></TableRow></TableHeader>
          <TableBody>
            {objectives.map((objective) => {
              const [ma, mb] = [marksA.get(objective) ?? 0, marksB.get(objective) ?? 0]
              return (
                <TableRow key={objective}>
                  <TableCell className="font-sans whitespace-normal">{objectiveTitle(scenario, objective)}</TableCell>
                  <TableCell className={ma !== mb ? 'text-compromise' : ''}>{ma}</TableCell>
                  <TableCell className={ma !== mb ? 'text-compromise' : ''}>{mb}</TableCell>
                </TableRow>
              )
            })}
            <TableRow><TableCell className="font-sans">{tt.paperRoom.total}</TableCell><TableCell>{a.total_marks}</TableCell><TableCell>{b.total_marks}</TableCell></TableRow>
          </TableBody>
        </Table>
      </div>
    </div>
  )
}

/** The issue summary that stays above the papers: size, overlap against policy, structural flags and the worst single leak. */
export function PrintSummary({ scenario, compilation, forms }: { scenario: Scenario; compilation: Compilation; forms: ExamForm[] }) {
  const t = useT().paperRoom
  const worstOverlap = Math.max(0, ...forms.flatMap((form, n) => forms.slice(n + 1).map((other) => sharedFamilies(form, other))))
  const flags = compilation.fairness.flags.length
  const deployed = scenario.active_deployments
  const items: { label: string; value: string; note?: string; bad?: boolean }[] = [
    { label: t.papers, value: String(forms.length), note: t.reserves(forms.filter((form) => form.is_reserve).length) },
    { label: t.overlap, value: String(worstOverlap), note: t.overlapLimit(scenario.blueprint.max_shared_families), bad: worstOverlap > scenario.blueprint.max_shared_families },
    { label: t.flags, value: String(flags), note: flags ? t.flagsNote : t.noFlags, bad: flags > 0 },
    ...(deployed ? [{ label: t.worstLeak, value: nf.format(deployed.worst_reach_candidate_count), note: t.ofTotal(nf.format(deployed.total_candidate_count)) }] : []),
  ]
  return (
    <dl aria-label={t.summary} className="paper-sheet grid grid-cols-2 divide-x divide-y divide-rule md:grid-cols-4 md:divide-y-0">
      {items.map((item) => (
        <div key={item.label} className="px-4 py-3">
          <dt className="eyebrow">{item.label}</dt>
          <dd className={cn('numeral text-3xl', item.bad ? 'text-compromise' : 'text-ink')}>{item.value}</dd>
          {item.note && <dd className="text-[11px] text-muted-foreground">{item.note}</dd>}
        </div>
      ))}
    </dl>
  )
}
