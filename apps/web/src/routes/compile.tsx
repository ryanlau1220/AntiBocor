import { useQuery } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { FileArchive, Layers3 } from 'lucide-react'
import { useState } from 'react'
import type { Blueprint, BlueprintCheck, BlueprintIssue, ReplayReport } from '@/client'
import { EmptyState, Loading, PageTitle } from '@/components/page'
import { BlueprintEditor } from '@/components/blueprint-editor'
import { InventoryPlanPanel } from '@/components/inventory-plan'
import { ResilienceLab } from '@/components/resilience-lab'
import { PrintRoom, PrintSummary } from '@/components/print-room'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { FlagList, Structure } from '@/components/validation-report'
import { api, ApiError, batchOf, nf, objectiveTitle, useAction, useScenario, type Compilation, type ExamForm, type Scenario, type Shortage } from '@/lib/api'
import { useT } from '@/lib/i18n'
import { cn } from '@/lib/utils'

export const Route = createFileRoute('/compile')({ component: CompilePage })

const modes = ['isolated', 'shared'] as const
const policyFields = [['max_shared_families', 'maxSharedFamilies'], ['max_shared_instances', 'maxSharedInstances'], ['reserve_count', 'reserveCount']] as const
type PolicyKey = (typeof policyFields)[number][0]

function CompilePage() {
  const { data } = useScenario()
  if (!data) return <Loading />
  // Keyed by scenario so unsaved policy edits never carry over to another scenario.
  return <CompileWorkspace key={data.scenario.id} data={data} />
}

function CompileWorkspace({ data }: { data: Scenario }) {
  const t = useT()
  const r = t.compileRoute
  const [options, setOptions] = useState({ mode: 'isolated' as Compilation['mode'], seed: 42, structural_balance: false })
  // Edits to the blueprint policy; unedited fields show the latest blueprint version.
  const [policy, setPolicy] = useState<Partial<Record<PolicyKey, number>>>({})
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
      <PageTitle title={t.pages.compile} actions={<Button size="lg" disabled={compile.isPending || savePolicy.isPending} onClick={() => void run()}><Layers3 /> {compile.isPending ? t.printRoom.solving : c ? t.printRoom.compileAgain : t.printRoom.compile}</Button>} />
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
              {modes.map((mode) => (
                <Button key={mode} size="sm" variant={options.mode === mode ? 'default' : 'outline'} aria-pressed={options.mode === mode} className="h-auto py-1.5 leading-tight whitespace-normal" onClick={() => setOptions({ ...options, mode })}>{r[mode]}</Button>
              ))}
            </div>
            {policyFields.map(([key, label]) => (
              <div key={key} className="mb-3 grid gap-1.5">
                <Label htmlFor={key} className="text-xs">{r[label]}</Label>
                <Input id={key} type="number" min={0} value={policyValue(key)} onChange={(e) => setPolicy({ ...policy, [key]: Number(e.target.value) })} />
              </div>
            ))}
            <div className="mb-3 grid gap-1.5">
              <Label htmlFor="seed" className="text-xs">{r.seed}</Label>
              <Input id="seed" type="number" min={0} value={options.seed} onChange={(e) => setOptions({ ...options, seed: Number(e.target.value) })} />
            </div>
            <label className="mb-3 flex items-start gap-2 text-xs"><input type="checkbox" className="mt-0.5" checked={options.structural_balance} onChange={(e) => setOptions({ ...options, structural_balance: e.target.checked })} /><span>{r.structuralBalance}</span></label>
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
            {c && <a href="#resilience-lab" className="mt-3 inline-flex min-h-9 items-center gap-2 text-sm font-medium text-ink underline decoration-rule underline-offset-4 hover:decoration-ink">{t.resilience.title} <span aria-hidden="true">↓</span></a>}
            {c && (
              <div className="mt-3 space-y-2">
                <p className="font-mono text-[11px] leading-relaxed text-muted-foreground">{r.solver(c.solver_status, c.solver_seconds.toFixed(2), nf.format(c.solver_objective), c.solver_settings.workers, c.solver_version, c.seed)}{c.solver_best_bound != null && ` · ${r.bound(nf.format(c.solver_best_bound))}`}{c.solver_settings.structural_balance && c.solver_balance_cost != null && ` · ${r.balanceCost(nf.format(c.solver_balance_cost))}`}</p>
                <ReplayBadge compilation={c} />
                <Button asChild variant="outline" size="sm" className="w-full"><a href={`/api/compilations/${c.id}/package`}><FileArchive /> {r.download}</a></Button>
              </div>
            )}
          </div>
          <InventoryPlanPanel scenario={data} />
          <div className="rounded-lg border bg-card p-5"><BlueprintEditor key={`${data.scenario.id}-${data.blueprint.version}`} scenario={data} /></div>
          {compile.isError && (
            <div role="alert" className="rounded-lg border border-compromise/40 bg-compromise-soft p-4 text-sm text-compromise">
              <p className="font-semibold">{t.printRoom.nothingPublished}</p>
              {issues.length ? issues.map((issue, n) => <p key={n} className="mt-1">{issue.message}</p>) : <p className="mt-1">{compile.error.message}</p>}
              {shortages.map((s, n) => <p key={n} className="mt-2"><Link to="/studio" search={{ objective: s.objective_id }} className="underline">{r.authorMore(s.needed - s.available, objectiveTitle(data, s.objective_id))}</Link></p>)}
            </div>
          )}
          {c && <Overlap compilation={c} scenario={data} />}
        </aside>
        <section>
          {c?.mode === 'shared' && (
            <div className="mb-5 rounded-lg border border-compromise/40 bg-compromise-soft px-5 py-4">
              <p className="font-display text-lg font-medium text-compromise">{r.shared}</p>
              <p className="text-sm text-ink-soft">{r.sharedBanner}</p>
            </div>
          )}
          {c ? (
            <div className="space-y-4">
              <PrintSummary scenario={data} compilation={c} forms={allForms} />
              <PrintRoom key={c.id} scenario={data} compilation={c} forms={allForms} />
            </div>
          ) : (
            <EmptyState title={r.empty} />
          )}
          {c && <ResilienceLab key={`${data.scenario.id}-${data.state?.compilation_id}-${data.state?.version}`} scenario={data} />}
          {c && <Fairness compilation={c} scenario={data} />}
          {c && <p className="mt-4 text-xs text-muted-foreground">{r.footnote} <a className="underline" href={`/api/compilations/${c.id}/manifest`} target="_blank" rel="noreferrer">{r.manifest}</a> {r.manifestAfter}</p>}
        </section>
      </div>
    </>
  )
}

function ReplayBadge({ compilation }: { compilation: Compilation }) {
  const r = useT().compileRoute
  const replay = useQuery({ queryKey: ['replay', compilation.id], queryFn: () => api<ReplayReport>(`/compilations/${compilation.id}/replay`, {}), staleTime: Infinity, retry: false })
  if (replay.isError) return <p className="text-[11px] text-compromise">{replay.error.message}</p>
  if (!replay.data) return <Badge variant="outline" className="text-muted-foreground">{r.replaying}</Badge>
  if (replay.data.matches) return <Badge variant="outline" className="border-verified/40 bg-verified-soft text-verified">{r.replayMatches}</Badge>
  const differ = replay.data.papers.filter((p) => !p.matches).length
  return (
    <div className="space-y-1">
      <Badge variant="outline" className="border-compromise/40 bg-compromise-soft text-compromise">{r.variance(differ)}</Badge>
      {replay.data.reason && <p className="text-[11px] text-compromise">{replay.data.reason}</p>}
    </div>
  )
}

function Fairness({ compilation, scenario }: { compilation: Compilation; scenario: Scenario }) {
  const r = useT().compileRoute
  const { papers, flags } = compilation.fairness
  const profiles = compilation.forms.map((form) => ({ form, profile: papers.find((p) => p.form_id === form.id) }))
  const objectives = [...new Set(papers.flatMap((p) => p.questions.map((q) => q.objective_id)))]
  const flagged = (objective: string, formId: string) => flags.filter((f) => f.objective_id === objective && f.form_ids.includes(formId)).map((f) => f.check)
  return (
    <div className="mt-6 rounded-lg border bg-card p-5">
      <div className="mb-3 flex items-center gap-2">
        <p className="eyebrow">{r.fairness}</p>
        <Badge variant="outline" className="text-muted-foreground">{r.uncalibrated}</Badge>
      </div>
      <Table className="font-mono text-[11px]">
        <TableHeader>
          <TableRow><TableHead />{profiles.map(({ form }) => <TableHead key={form.id}>{label(form, scenario)}</TableHead>)}</TableRow>
        </TableHeader>
        <TableBody>
          <TableRow>
            <TableHead className="font-sans">{r.marks}</TableHead>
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
        {flags.length ? <FlagList flags={flags} scenario={scenario} /> : <p className="text-xs text-verified">{r.balanced}</p>}
      </div>
    </div>
  )
}

function Overlap({ compilation, scenario }: { compilation: Compilation; scenario: Scenario }) {
  const r = useT().compileRoute
  const families = compilation.forms.map((f) => new Set(f.instances.map((i) => i.family_id)))
  return (
    <div className="rounded-lg border bg-card p-5">
      <p className="eyebrow mb-3">{r.overlapTitle}</p>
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
