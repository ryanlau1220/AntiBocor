import { useQuery } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { FileArchive, FileText, Layers3, ScrollText } from 'lucide-react'
import { useState } from 'react'
import type { Blueprint, BlueprintCheck, BlueprintIssue, ReplayReport } from '@/client'
import { EmptyState, Loading, PageTitle } from '@/components/page'
import { BlueprintEditor } from '@/components/blueprint-editor'
import { ResilienceLab } from '@/components/resilience-lab'
import { Question } from '@/components/question'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { FlagList, Structure, ValidationReportDialog } from '@/components/validation-report'
import { api, ApiError, batchOf, nf, objectiveTitle, paperName, siteOf, useAction, useScenario, type Compilation, type ExamForm, type Scenario, type Shortage } from '@/lib/api'
import { useT } from '@/lib/i18n'
import { cn } from '@/lib/utils'

export const Route = createFileRoute('/compile')({ component: CompilePage })

const modes = [['isolated', 'Isolated variants'], ['shared', 'Shared-paper baseline']] as const
const policyFields = [['max_shared_families', 'Shared families allowed between papers'], ['max_shared_instances', 'Shared questions allowed between papers'], ['reserve_count', 'Sealed reserves']] as const
type PolicyKey = (typeof policyFields)[number][0]

function CompilePage() {
  const { data } = useScenario()
  if (!data) return <Loading />
  // Keyed by scenario so unsaved policy edits never carry over to another scenario.
  return <CompileWorkspace key={data.scenario.id} data={data} />
}

function CompileWorkspace({ data }: { data: Scenario }) {
  const t = useT()
  const [options, setOptions] = useState({ mode: 'isolated' as Compilation['mode'], seed: 42 })
  // Edits to the blueprint policy; unedited fields show the latest blueprint version.
  const [policy, setPolicy] = useState<Partial<Record<PolicyKey, number>>>({})
  const [compare, setCompare] = useState<[string, string] | null>(null)
  const savePolicy = useAction<Blueprint>()
  const compile = useAction<Compilation>((c) => `${c.forms.length} papers compiled · ${c.solver_status}`)
  const { version: _, ...blueprint } = data.blueprint
  const policyValue = (key: PolicyKey) => policy[key] ?? blueprint[key]
  const edited = policyFields.some(([key]) => policyValue(key) !== blueprint[key])
  const checkedBlueprint = { ...blueprint, ...Object.fromEntries(policyFields.map(([key]) => [key, policyValue(key)])) }
  // Live feasibility of the edited policy, exactly what compile would send; nothing is saved.
  const feasibility = useQuery({
    queryKey: ['blueprint-check', data.scenario.id, data.blueprint.version, checkedBlueprint.max_shared_families, checkedBlueprint.max_shared_instances, checkedBlueprint.reserve_count, options.mode],
    queryFn: () => api<BlueprintCheck>(`/scenarios/${data.scenario.id}/blueprint/check?mode=${options.mode}`, checkedBlueprint),
    enabled: edited,
    retry: false,
    staleTime: 30_000,
  })
  const run = async () => {
    // A changed policy is saved as a new blueprint version before compiling with it.
    if (edited) {
      try {
        await savePolicy.mutateAsync({ path: `/scenarios/${data.scenario.id}/blueprint`, body: checkedBlueprint })
      } catch {
        return
      }
    }
    compile.mutate({ path: '/compile', body: options })
  }
  const c = data.compilation
  const detail = compile.error instanceof ApiError ? (compile.error.detail as { shortages?: Shortage[]; issues?: BlueprintIssue[] } | null) : null
  const shortages = detail?.shortages ?? []
  const issues = detail?.issues ?? []
  // Recovery replacements belong to their own compilations; list the ones in use with the base papers.
  const replacements = (data.active?.forms ?? []).filter((form) => !c?.forms.some((f) => f.id === form.id))
  const allForms = c ? [...c.forms, ...replacements] : []
  return (
    <>
      <PageTitle title={t.pages.compile} />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[320px_minmax(0,1fr)]">
        <aside className="space-y-4">
          <div className="rounded-lg border bg-card p-5">
            <p className="eyebrow mb-4">{t.printRoom.blueprint}</p>
            <div className="mb-4 grid grid-cols-3 gap-2 border-b pb-3 text-center">
              <div><p className="numeral text-2xl text-ink">{blueprint.total_marks}</p><p className="text-[10px] text-muted-foreground">{t.printRoom.marks}</p></div>
              <div><p className="numeral text-2xl text-ink">{blueprint.sections.reduce((s, section) => s + section.slots.reduce((n, slot) => n + (slot.count ?? 0), 0), 0)}</p><p className="text-[10px] text-muted-foreground">{t.printRoom.questions}</p></div>
              <div><p className="numeral text-2xl text-ink">{blueprint.sections.length}</p><p className="text-[10px] text-muted-foreground">{t.printRoom.sections(blueprint.sections.length)}</p></div>
            </div>
            <div className="mb-4 grid grid-cols-2 gap-1.5">
              {modes.map(([mode, label]) => (
                <Button key={mode} size="sm" variant={options.mode === mode ? 'default' : 'outline'} aria-pressed={options.mode === mode} className="h-auto py-1.5 leading-tight whitespace-normal" onClick={() => setOptions({ ...options, mode })}>{label}</Button>
              ))}
            </div>
            {policyFields.map(([key, label]) => (
              <div key={key} className="mb-3 grid gap-1.5">
                <Label htmlFor={key} className="text-xs">{label}</Label>
                <Input id={key} type="number" min={0} value={policyValue(key)} onChange={(e) => setPolicy({ ...policy, [key]: Number(e.target.value) })} />
              </div>
            ))}
            <div className="mb-3 grid gap-1.5">
              <Label htmlFor="seed" className="text-xs">Seed</Label>
              <Input id="seed" type="number" min={0} value={options.seed} onChange={(e) => setOptions({ ...options, seed: Number(e.target.value) })} />
            </div>
            {edited && (
              <div className="mb-3 rounded border px-3 py-2" role="status">
                <p className="eyebrow">{t.printRoom.feasibility}</p>
                {feasibility.isPending ? <p className="text-xs text-muted-foreground">{t.printRoom.checking}</p>
                  : feasibility.isError ? <p className="text-xs text-compromise">{feasibility.error.message}</p>
                  : feasibility.data ? (feasibility.data.feasible
                    ? <p className="text-xs text-verified">{t.printRoom.feasible}</p>
                    : <div className="text-xs text-compromise"><p className="font-semibold">{t.printRoom.infeasible}</p>{feasibility.data.issues.map((issue, n) => <p key={n} className="mt-1">{issue.message}</p>)}</div>)
                  : null}
              </div>
            )}
            <Button className="mt-2 w-full" size="lg" disabled={compile.isPending || savePolicy.isPending} onClick={() => void run()}><Layers3 /> {compile.isPending ? t.printRoom.solving : c ? t.printRoom.compileAgain : t.printRoom.compile}</Button>
            {c && <a href="#resilience-lab" className="mt-3 inline-flex min-h-9 items-center gap-2 text-sm font-medium text-ink underline decoration-rule underline-offset-4 hover:decoration-ink">Explore exposure <span aria-hidden="true">↓</span></a>}
            {c && (
              <div className="mt-3 space-y-2">
                <p className="font-mono text-[11px] leading-relaxed text-muted-foreground">{c.solver_status} in {c.solver_seconds.toFixed(2)} s · objective {nf.format(c.solver_objective)} · {c.solver_settings.workers} worker · OR-Tools {c.solver_version} · seed {c.seed}</p>
                <ReplayBadge compilation={c} />
                <Button asChild variant="outline" size="sm" className="w-full"><a href={`/api/compilations/${c.id}/package`}><FileArchive /> Download distribution package</a></Button>
              </div>
            )}
          </div>
          <div className="rounded-lg border bg-card p-5"><BlueprintEditor key={`${data.scenario.id}-${data.blueprint.version}`} scenario={data} /></div>
          {compile.isError && (
            <div role="alert" className="rounded-lg border border-compromise/40 bg-compromise-soft p-4 text-sm text-compromise">
              <p className="font-semibold">{t.printRoom.nothingPublished}</p>
              {issues.length ? issues.map((issue, n) => <p key={n} className="mt-1">{issue.message}</p>) : <p className="mt-1">{compile.error.message}</p>}
              {shortages.map((s, n) => <p key={n} className="mt-2"><Link to="/studio" search={{ objective: s.objective_id }} className="underline">Author {s.needed - s.available} more {objectiveTitle(data, s.objective_id)} famil{s.needed - s.available > 1 ? 'ies' : 'y'}</Link></p>)}
            </div>
          )}
          {c && allForms.length >= 2 && !compare && <FormCompare scenario={data} forms={allForms} onCompare={setCompare} />}
          {c && <Overlap compilation={c} scenario={data} />}
        </aside>
        <section>
          {c?.mode === 'shared' && (
            <div className="mb-5 rounded-lg border border-compromise/40 bg-compromise-soft px-5 py-4">
              <p className="font-display text-lg font-medium text-compromise">Shared-paper baseline</p>
              <p className="text-sm text-ink-soft">Every batch sits the same paper, so one leak reaches every centre.</p>
            </div>
          )}
          {compare ? (
            <CompareView scenario={data} forms={compare} onClose={() => setCompare(null)} />
          ) : c ? (
            <div className="grid grid-cols-1 gap-5 md:grid-cols-2 2xl:grid-cols-3">
              {c.forms.map((form, index) => <Paper key={form.id} form={form} scenario={data} index={index} />)}
            </div>
          ) : (
            <EmptyState title="No papers compiled yet." />
          )}
          {!compare && replacements.length > 0 && (
            <section className="mt-6">
              <p className="eyebrow mb-3">Replacements in use</p>
              <div className="grid grid-cols-1 gap-5 md:grid-cols-2 2xl:grid-cols-3">
                {replacements.map((form, index) => <Paper key={form.id} form={form} scenario={data} index={index} />)}
              </div>
            </section>
          )}
          {c && <ResilienceLab key={`${data.scenario.id}-${data.state?.compilation_id}-${data.state?.version}`} scenario={data} />}
          {c && <Fairness compilation={c} scenario={data} />}
          {c && <p className="mt-4 text-xs text-muted-foreground">Same blueprint and marks on every paper. Items are uncalibrated: structural checks do not establish psychometric equivalence. <a className="underline" href={`/api/compilations/${c.id}/manifest`} target="_blank" rel="noreferrer">Open the manifest</a> for the input snapshot and artifact hashes.</p>}
        </section>
      </div>
    </>
  )
}

function FormCompare({ scenario, forms, onCompare }: { scenario: Scenario; forms: ExamForm[]; onCompare: (pair: [string, string] | null) => void }) {
  const t = useT()
  const [left, setLeft] = useState(forms[0].id)
  const [right, setRight] = useState(forms[1].id)
  return (
    <div className="rounded-lg border bg-card p-5">
      <p className="eyebrow mb-3">{t.printRoom.compareForms}</p>
      <div className="grid grid-cols-2 gap-2">
        <Label className="text-xs">A</Label><Label className="text-xs">B</Label>
        <select aria-label="Form A" className="h-9 rounded-md border border-input bg-background px-3 text-xs" value={left} onChange={(e) => { setLeft(e.target.value); onCompare([e.target.value, right]) }}>
          {forms.map((f) => <option key={f.id} value={f.id}>{paperName(scenario, f.id)}</option>)}
        </select>
        <select aria-label="Form B" className="h-9 rounded-md border border-input bg-background px-3 text-xs" value={right} onChange={(e) => { setRight(e.target.value); onCompare([left, e.target.value]) }}>
          {forms.map((f) => <option key={f.id} value={f.id}>{paperName(scenario, f.id)}</option>)}
        </select>
      </div>
    </div>
  )
}

function CompareView({ scenario, forms, onClose }: { scenario: Scenario; forms: [string, string]; onClose: () => void }) {
  const t = useT()
  const [a, b] = forms.map((id) => scenario.compilation?.forms.find((f) => f.id === id) ?? (scenario.active?.forms ?? []).find((f) => f.id === id))
  if (!a || !b) return null
  const marksBy = (form: ExamForm) => {
    const map = new Map<string, number>()
    for (const item of form.instances) map.set(item.objective_id, (map.get(item.objective_id) ?? 0) + item.marks)
    return map
  }
  const [marksA, marksB] = [marksBy(a), marksBy(b)]
  const objectives = [...new Set([...marksA.keys(), ...marksB.keys()])]
  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <p className="eyebrow">{t.printRoom.comparisonOf(paperName(scenario, a.id), paperName(scenario, b.id))}</p>
        <Button variant="outline" size="sm" onClick={onClose}>✕ Close comparison</Button>
      </div>
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Paper form={a} scenario={scenario} index={0} />
        <Paper form={b} scenario={scenario} index={1} />
      </div>
      <div className="rounded-lg border bg-card p-5">
        <p className="eyebrow mb-3">{t.printRoom.marksPerObjective}</p>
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
            <TableRow>
              <TableCell className="font-sans">Total</TableCell>
              <TableCell>{a.total_marks}</TableCell>
              <TableCell>{b.total_marks}</TableCell>
            </TableRow>
          </TableBody>
        </Table>
      </div>
    </div>
  )
}

function ReplayBadge({ compilation }: { compilation: Compilation }) {
  const replay = useQuery({ queryKey: ['replay', compilation.id], queryFn: () => api<ReplayReport>(`/compilations/${compilation.id}/replay`, {}), staleTime: Infinity, retry: false })
  if (replay.isError) return <p className="text-[11px] text-compromise">{replay.error.message}</p>
  if (!replay.data) return <Badge variant="outline" className="text-muted-foreground">Replaying…</Badge>
  if (replay.data.matches) return <Badge variant="outline" className="border-verified/40 bg-verified-soft text-verified">Replay matches</Badge>
  const differ = replay.data.papers.filter((p) => !p.matches).length
  return (
    <div className="space-y-1">
      <Badge variant="outline" className="border-compromise/40 bg-compromise-soft text-compromise">Solver variance · {differ === 1 ? '1 paper differs' : `${differ} papers differ`}</Badge>
      {replay.data.reason && <p className="text-[11px] text-compromise">{replay.data.reason}</p>}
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
          <p className={cn('stamp', form.is_reserve ? 'border-control text-ink-soft' : 'border-ink text-ink')}>{form.is_reserve ? 'Reserve' : batch?.name}</p>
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
        {flags.length ? <FlagList flags={flags} scenario={scenario} /> : <p className="text-xs text-verified">No structural imbalance beyond the tolerances.</p>}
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
                return <td key={col.id} className="p-0.5"><span className={cn('grid h-7 place-items-center rounded', shared === null ? 'bg-muted/40' : shared ? 'bg-compromise-soft text-compromise' : 'bg-verified-soft text-verified')}>{shared ?? '·'}</span></td>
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
