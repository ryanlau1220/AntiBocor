import { useQuery } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { FileText, Layers3, ScrollText } from 'lucide-react'
import { useState } from 'react'
import type { ReplayReport } from '@/client'
import { Loading, PageTitle } from '@/components/page'
import { Question } from '@/components/question'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { FlagList, Structure, ValidationReportDialog } from '@/components/validation-report'
import { api, ApiError, batchOf, nf, objectiveTitle, paperName, siteOf, useAction, useScenario, type Compilation, type ExamForm, type Scenario, type Shortage } from '@/lib/api'
import { cn } from '@/lib/utils'

export const Route = createFileRoute('/compile')({ component: CompilePage })

const modes = [['isolated', 'Isolated variants'], ['shared', 'Shared-paper baseline']] as const

function CompilePage() {
  const { data } = useScenario()
  const [options, setOptions] = useState({ mode: 'isolated' as Compilation['mode'], max_shared_families: 0, max_shared_instances: 0, reserve_count: 2, seed: 42 })
  const compile = useAction<Compilation>((c) => `${c.forms.length} papers compiled · ${c.solver_status}`)
  if (!data) return <Loading />
  const c = data.compilation
  const shortages = compile.error instanceof ApiError ? ((compile.error.detail as { shortages?: Shortage[] })?.shortages ?? []) : []
  // Recovery replacements belong to their own compilations; list the ones in use with the base papers.
  const replacements = (data.active?.forms ?? []).filter((form) => !c?.forms.some((f) => f.id === form.id))
  return (
    <>
      <PageTitle eyebrow="2 · Secure exam compiler" title="One isolated paper per vault, from one shared blueprint.">
        OR-Tools CP-SAT selects validated instances for every paper at once: same objectives and marks on each, no shared question, and no shared family unless you allow it. Impossible requests publish nothing.
      </PageTitle>
      <div className="grid gap-6 xl:grid-cols-[300px_minmax(0,1fr)]">
        <aside className="space-y-4">
          <div className="rounded-lg border bg-card p-5">
            <p className="eyebrow mb-4">Constraints</p>
            <div className="mb-4 grid grid-cols-2 gap-1.5">
              {modes.map(([mode, label]) => (
                <Button key={mode} size="sm" variant={options.mode === mode ? 'default' : 'outline'} aria-pressed={options.mode === mode} className="h-auto py-1.5 leading-tight whitespace-normal" onClick={() => setOptions({ ...options, mode })}>{label}</Button>
              ))}
            </div>
            {([['max_shared_families', 'Shared families allowed between papers'], ['max_shared_instances', 'Shared questions allowed between papers'], ['reserve_count', 'Sealed reserves'], ['seed', 'Seed']] as const).map(([key, label]) => (
              <div key={key} className="mb-3 grid gap-1.5">
                <Label htmlFor={key} className="text-xs">{label}</Label>
                <Input id={key} type="number" min={0} value={options[key]} onChange={(e) => setOptions({ ...options, [key]: Number(e.target.value) })} />
              </div>
            ))}
            <Button className="mt-2 w-full" size="lg" disabled={compile.isPending} onClick={() => compile.mutate({ path: '/compile', body: options })}><Layers3 /> {compile.isPending ? 'Solving…' : c ? 'Compile again' : 'Compile papers'}</Button>
            {c && (
              <div className="mt-3 space-y-2">
                <p className="font-mono text-[11px] leading-relaxed text-muted-foreground">{c.solver_status} in {c.solver_seconds.toFixed(2)} s · objective {nf.format(c.solver_objective)} · {c.solver_settings.workers} worker · OR-Tools {c.solver_version} · seed {c.seed}</p>
                <ReplayBadge compilation={c} />
              </div>
            )}
          </div>
          {compile.isError && (
            <div role="alert" className="rounded-lg border border-oxblood/40 bg-oxblood-soft p-4 text-sm text-oxblood">
              <p className="font-semibold">Nothing was published.</p>
              <p className="mt-1">{compile.error.message}</p>
              {shortages.map((s) => <p key={s.objective_id} className="mt-2"><Link to="/studio" search={{ objective: s.objective_id }} className="underline">Author {s.needed - s.available} more {objectiveTitle(data, s.objective_id)} famil{s.needed - s.available > 1 ? 'ies' : 'y'}</Link></p>)}
            </div>
          )}
          {c && <Overlap compilation={c} scenario={data} />}
        </aside>
        <section>
          {c?.mode === 'shared' && (
            <div className="mb-5 rounded-lg border border-oxblood/40 bg-oxblood-soft px-5 py-4">
              <p className="font-display text-lg font-medium text-oxblood">Shared-paper baseline</p>
              <p className="text-sm text-ink-soft">Every batch sits the same paper, so one leak reaches every centre.</p>
            </div>
          )}
          {c ? (
            <div className="grid gap-5 md:grid-cols-2 2xl:grid-cols-3">
              {c.forms.map((form, index) => <Paper key={form.id} form={form} scenario={data} index={index} />)}
            </div>
          ) : (
            <div className="paper-sheet guilloche grid h-80 place-items-center p-8 text-center"><p className="font-display text-2xl text-ink-soft">No papers compiled yet.</p></div>
          )}
          {replacements.length > 0 && (
            <section className="mt-6">
              <p className="eyebrow mb-3">Replacements in use</p>
              <div className="grid gap-5 md:grid-cols-2 2xl:grid-cols-3">
                {replacements.map((form, index) => <Paper key={form.id} form={form} scenario={data} index={index} />)}
              </div>
            </section>
          )}
          {c && <Fairness compilation={c} scenario={data} />}
          {c && <p className="mt-4 text-xs text-muted-foreground">Same blueprint and marks on every paper. Items are uncalibrated: structural checks do not establish psychometric equivalence. <a className="underline" href={`/api/compilations/${c.id}/manifest`} target="_blank" rel="noreferrer">Open the manifest</a> for the input snapshot and artifact hashes.</p>}
        </section>
      </div>
    </>
  )
}

function ReplayBadge({ compilation }: { compilation: Compilation }) {
  const replay = useQuery({ queryKey: ['replay', compilation.id], queryFn: () => api<ReplayReport>(`/compilations/${compilation.id}/replay`, {}), staleTime: Infinity, retry: false })
  if (replay.isError) return <p className="text-[11px] text-oxblood">{replay.error.message}</p>
  if (!replay.data) return <Badge variant="outline" className="text-muted-foreground">Replaying…</Badge>
  if (replay.data.matches) return <Badge variant="outline" className="border-verdigris/40 bg-verdigris-soft text-verdigris">Replay matches</Badge>
  const differ = replay.data.papers.filter((p) => !p.matches).length
  return (
    <div className="space-y-1">
      <Badge variant="outline" className="border-oxblood/40 bg-oxblood-soft text-oxblood">Solver variance · {differ === 1 ? '1 paper differs' : `${differ} papers differ`}</Badge>
      {replay.data.reason && <p className="text-[11px] text-oxblood">{replay.data.reason}</p>}
    </div>
  )
}

function Paper({ form, scenario, index }: { form: ExamForm; scenario: Scenario; index: number }) {
  const batch = batchOf(scenario, form.batch_id)
  const site = siteOf(scenario, form.storage_site_id)
  const artifact = scenario.artifacts.find((a) => a.form_id === form.id && a.kind === 'paper') as { sha256?: string } | undefined
  const sitting = scenario.active_sittings[form.id]
  const date = sitting && new Date(sitting.starts_at).toLocaleString('en-MY', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kuala_Lumpur' })
  return (
    <article className="paper-sheet rise flex flex-col p-5" style={{ animationDelay: `${index * 70}ms` }}>
      <div className="flex items-start justify-between gap-2 border-b pb-3">
        <div>
          <p className={cn('stamp', form.is_reserve ? 'border-ochre text-ochre' : 'border-intaglio text-intaglio')}>{form.is_reserve ? 'Reserve' : batch?.name}</p>
          <p className="mt-2 font-mono text-[11px] text-muted-foreground">{paperName(scenario, form.id)} · {site?.name}</p>
          {sitting && <p className="mt-1 text-[11px] text-muted-foreground">{sitting.paper_code} · {date} MYT</p>}
        </div>
        <div className="text-right"><p className="numeral text-2xl text-ink">{form.total_marks}</p><p className="text-[10px] text-muted-foreground">marks</p></div>
      </div>
      <ol className="mt-3 flex-1 space-y-3">{form.instances.map((item, n) => <li key={item.id}><Question item={item} number={n + 1} compact /></li>)}</ol>
      <div className="mt-4 flex flex-wrap items-center gap-2 border-t pt-3">
        <Button asChild variant="outline" size="sm"><a href={`/api/forms/${form.id}/paper`} target="_blank" rel="noreferrer"><FileText /> Paper PDF</a></Button>
        <Button asChild variant="ghost" size="sm"><a href={`/api/forms/${form.id}/marking-scheme`} target="_blank" rel="noreferrer"><ScrollText /> Marking scheme</a></Button>
        <ValidationReportDialog formId={form.id} scenario={scenario} />
        {batch && <span className="ml-auto font-mono text-[10.5px] text-muted-foreground">{nf.format(batch.centres.reduce((s, c) => s + c.candidate_count, 0))} candidates</span>}
      </div>
      {artifact?.sha256 && <p className="mt-2 truncate font-mono text-[10px] text-muted-foreground">sha256 {artifact.sha256}</p>}
    </article>
  )
}

function Fairness({ compilation, scenario }: { compilation: Compilation; scenario: Scenario }) {
  const { papers, flags } = compilation.fairness
  const profiles = compilation.forms.map((form) => ({ form, profile: papers.find((p) => p.form_id === form.id) }))
  const objectives = [...new Set(papers.flatMap((p) => p.questions.map((q) => q.objective_id)))]
  const flagged = (objective: string, formId: string) => flags.filter((f) => f.objective_id === objective && f.form_ids.includes(formId)).map((f) => f.check)
  return (
    <div className="mt-6 rounded-lg border bg-card p-5">
      <div className="mb-3 flex items-center gap-2">
        <p className="eyebrow">Structural fairness</p>
        <Badge variant="outline" className="text-muted-foreground">Uncalibrated</Badge>
      </div>
      <Table className="font-mono text-[11px]">
        <TableHeader>
          <TableRow><TableHead />{profiles.map(({ form }) => <TableHead key={form.id}>{label(form, scenario)}</TableHead>)}</TableRow>
        </TableHeader>
        <TableBody>
          <TableRow>
            <TableHead className="font-sans">Marks</TableHead>
            {profiles.map(({ form, profile }) => <TableCell key={form.id}>{profile?.total_marks}</TableCell>)}
          </TableRow>
          {objectives.map((objective) => (
            <TableRow key={objective}>
              <TableHead className="font-sans whitespace-normal">{objectiveTitle(scenario, objective)}</TableHead>
              {profiles.map(({ form, profile }) => (
                <TableCell key={form.id} className="whitespace-normal">
                  <Structure questions={profile?.questions.filter((q) => q.objective_id === objective) ?? []} flagged={flagged(objective, form.id)} />
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      <div className="mt-3">
        {flags.length ? <FlagList flags={flags} scenario={scenario} /> : <p className="text-xs text-verdigris">No structural imbalance beyond the tolerances.</p>}
      </div>
    </div>
  )
}

function Overlap({ compilation, scenario }: { compilation: Compilation; scenario: Scenario }) {
  const families = compilation.forms.map((f) => new Set(f.instances.map((i) => i.family_id)))
  return (
    <div className="rounded-lg border bg-card p-5">
      <p className="eyebrow mb-3">Shared families between papers</p>
      <table className="w-full table-fixed text-center font-mono text-[11px]">
        <thead><tr><th className="w-14" />{compilation.forms.map((f) => <th key={f.id} className="pb-1 font-normal text-muted-foreground">{label(f, scenario)}</th>)}</tr></thead>
        <tbody>
          {compilation.forms.map((row, r) => (
            <tr key={row.id}>
              <th className="pr-1 text-left font-normal text-muted-foreground">{label(row, scenario)}</th>
              {compilation.forms.map((col, c) => {
                const shared = r === c ? null : [...families[r]].filter((f) => families[c].has(f)).length
                return <td key={col.id} className="p-0.5"><span className={cn('grid h-7 place-items-center rounded', shared === null ? 'bg-muted/40' : shared ? 'bg-oxblood-soft text-oxblood' : 'bg-verdigris-soft text-verdigris')}>{shared ?? '·'}</span></td>
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function label(form: ExamForm, scenario: Scenario) {
  return form.is_reserve ? `R${form.id.split('-').pop()}` : (batchOf(scenario, form.batch_id)?.name.slice(0, 3).toUpperCase() ?? '?')
}
