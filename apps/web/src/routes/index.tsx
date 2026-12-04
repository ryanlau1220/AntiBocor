import { createFileRoute, Link } from '@tanstack/react-router'
import { ArrowRight, FileSearch, Layers3 } from 'lucide-react'
import { Containment, NetworkMap } from '@/components/network'
import { Loading, PageTitle } from '@/components/page'
import { Button } from '@/components/ui/button'
import { batchOf, candidates, nf, scopeLabel, shortId, timeAgo, totalCandidates, useAction, useScenario, type ExamForm, type Incident, type Scenario } from '@/lib/api'

export const Route = createFileRoute('/')({ component: ControlRoom })

const statusText: Record<Incident['status'], string> = { uploaded: 'Evidence received', investigating: 'Under investigation', confirmed: 'Scope confirmed', planned: 'Recovery planned', resolved: 'Resolved' }

function ControlRoom() {
  const { data } = useScenario()
  const compileIsolated = useAction('Isolated papers compiled')
  const compileShared = useAction('Shared-paper baseline compiled')
  if (!data) return <Loading />
  const busy = compileIsolated.isPending || compileShared.isPending
  const showBaseline = <Button variant="outline" size="sm" disabled={busy} onClick={() => compileShared.mutate({ path: '/compile', body: { mode: 'shared' } })}>{compileShared.isPending ? 'Compiling…' : 'Show shared-paper baseline'}</Button>
  const latest = [...data.incidents].reverse().find((i) => i.impact && i.compilation_id === data.compilation?.id)
  const sharedFamilies = data.compilation ? pairwiseShared(data.compilation.forms.map((f) => f.instances.map((i) => i.family_id))) : null
  const total = totalCandidates(data)
  const worst = Math.max(0, ...(data.compilation?.forms ?? []).filter((f) => !f.is_reserve).map((f) => reach(data, f)))
  return (
    <>
      <PageTitle eyebrow="Control room · synthetic national paper" title={<>One vault breached should not<br className="hidden md:block" /> mean a nation resits.</>}>
        Each storage site holds a different, independently checked paper variant. When evidence surfaces, AntiBocor traces it to the papers, batches and centres that depend on it, and recovers only those.
      </PageTitle>
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
        <section aria-label="Distribution network">
          <NetworkMap scenario={data} impact={latest?.impact} />
        </section>
        <aside className="space-y-4">
          {latest?.impact ? (
            <div className="paper-sheet p-5">
              <p className="eyebrow mb-1">Latest confirmed incident</p>
              <p className="mb-4 font-display text-lg text-ink">{scopeLabel(latest, data)} · {statusText[latest.status]}</p>
              <Containment impact={latest.impact} />
              <Button asChild variant="outline" size="sm" className="mt-4"><Link to="/recovery" search={{ incident: latest.id }}>Open recovery <ArrowRight /></Link></Button>
            </div>
          ) : data.compilation?.mode === 'shared' ? (
            <div className="paper-sheet p-5">
              <p className="eyebrow mb-3">Shared-paper baseline</p>
              <div className="grid grid-cols-2 gap-3 text-center">
                <Metric value={1} label={`paper for ${data.network.batches.length} batches`} />
                <Metric value={nf.format(total)} label="candidates" />
              </div>
              <p className="mt-4 text-sm text-ink-soft">One leak of this paper reaches all {nf.format(total)} candidates.</p>
              <div className="mt-4 flex flex-wrap gap-2">
                <Button size="sm" disabled={busy} onClick={() => compileIsolated.mutate({ path: '/compile', body: { mode: 'isolated' } })}><Layers3 /> {compileIsolated.isPending ? 'Compiling…' : 'Compile independent variants'}</Button>
                <Button asChild variant="outline" size="sm"><Link to="/forensics" search={{ incident: undefined }}><FileSearch /> Investigate evidence</Link></Button>
              </div>
            </div>
          ) : data.compilation ? (
            <div className="paper-sheet p-5">
              <p className="eyebrow mb-3">Isolation</p>
              <div className="grid grid-cols-3 gap-3 text-center">
                <Metric value={data.compilation.forms.length} label="papers" />
                <Metric value={sharedFamilies ?? 0} label="shared families" />
                <Metric value={nf.format(total)} label="candidates" />
              </div>
              <p className="mt-4 text-sm text-ink-soft">A leaked paper reaches at most {nf.format(worst)} of {nf.format(total)} candidates.</p>
              <div className="mt-4 flex flex-wrap gap-2">
                <Button asChild size="sm"><Link to="/forensics" search={{ incident: undefined }}><FileSearch /> Investigate evidence</Link></Button>
                {showBaseline}
              </div>
            </div>
          ) : (
            <div className="paper-sheet guilloche p-5">
              <p className="eyebrow mb-2">Start here</p>
              <p className="font-display text-xl text-ink">Compile one isolated paper per vault, plus two sealed reserves.</p>
              <div className="mt-4 flex flex-wrap gap-2">
                <Button disabled={busy} onClick={() => compileIsolated.mutate({ path: '/compile', body: {} })}><Layers3 /> {compileIsolated.isPending ? 'Compiling…' : 'Compile papers'}</Button>
                {showBaseline}
              </div>
            </div>
          )}
          <div className="rounded-lg border bg-card p-5">
            <p className="eyebrow mb-3">Case log</p>
            {data.incidents.length ? (
              <ol className="space-y-3">
                {[...data.incidents].reverse().slice(0, 6).map((incident) => (
                  <li key={incident.id} className="flex items-start justify-between gap-3 text-sm">
                    <div className="min-w-0">
                      <Link to={incident.scope ? '/recovery' : '/forensics'} search={{ incident: incident.id }} className="font-medium text-ink hover:underline">{shortId(incident.id)} · {incident.evidence.filename}</Link>
                      <p className="text-xs text-muted-foreground">{statusText[incident.status]} · {timeAgo(incident.created_at)}</p>
                    </div>
                    {incident.impact && <span className="font-mono text-xs text-oxblood">{nf.format(incident.impact.affected_candidate_count)}</span>}
                  </li>
                ))}
              </ol>
            ) : <p className="text-sm text-muted-foreground">No evidence reported.</p>}
          </div>
        </aside>
      </div>
    </>
  )
}

function Metric({ value, label }: { value: number | string; label: string }) {
  return <div><p className="numeral text-3xl text-ink">{value}</p><p className="text-[11px] text-muted-foreground">{label}</p></div>
}

/** Candidates of every batch whose primary paper shares a question family with `form`. */
function reach(scenario: Scenario, form: ExamForm) {
  const families = new Set(form.instances.map((i) => i.family_id))
  return (scenario.compilation?.forms ?? [])
    .filter((f) => !f.is_reserve && f.instances.some((i) => families.has(i.family_id)))
    .reduce((sum, f) => { const batch = batchOf(scenario, f.batch_id); return sum + (batch ? candidates(batch) : 0) }, 0)
}

function pairwiseShared(papers: string[][]) {
  let shared = 0
  papers.forEach((a, i) => papers.slice(i + 1).forEach((b) => { shared += a.filter((f) => b.includes(f)).length }))
  return shared
}
