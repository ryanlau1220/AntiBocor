import { createFileRoute } from '@tanstack/react-router'
import { useQueryClient } from '@tanstack/react-query'
import { BookOpenText, FileUp, Sparkles } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { A2uiSurface } from '@/components/a2ui-surface'
import { DraftEditor, DraftStatus } from '@/components/draft-editor'
import { Loading, PageTitle } from '@/components/page'
import { StepTimeline } from '@/components/steps'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useAgentRun } from '@/lib/agent'
import { latestFamilies, useAction, useScenario, type QuestionFamily, type Scenario, type SourceSummary } from '@/lib/api'
import { cn } from '@/lib/utils'

export const Route = createFileRoute('/studio')({
  component: Studio,
  validateSearch: (search: Record<string, unknown>) => ({ objective: typeof search.objective === 'string' ? search.objective : undefined }),
})

function Studio() {
  const { data } = useScenario()
  const { objective: requested } = Route.useSearch()
  const [selected, setSelected] = useState<string | undefined>(requested)
  const [sourceId, setSourceId] = useState<string>()
  const [selectedId, setSelectedId] = useState<string>()
  // One review surface: the newest ACTIVITY_SNAPSHOT from either the authoring or the review run.
  const [surface, setSurface] = useState<unknown[] | null>(null)
  const { run, start } = useAgentRun('/api/agents/studio/run')
  const { run: review, start: startReview } = useAgentRun('/api/agents/studio/review')
  const client = useQueryClient()
  useEffect(() => { if (requested) setSelected(requested) }, [requested])
  useEffect(() => {
    if (!run.result) return
    if (typeof run.result.draft_id === 'string') setSelectedId(run.result.draft_id)
    void client.invalidateQueries({ queryKey: ['scenario'] })
  }, [run.result, client])
  useEffect(() => { if (run.activity) setSurface(run.activity) }, [run.activity])
  useEffect(() => { if (review.activity) setSurface(review.activity) }, [review.activity])
  const draft = data?.drafts.find((d) => d.id === selectedId)
  const reviewed = draft && `${draft.id}:${draft.revisions.length}:${draft.status}`
  const reviewedId = draft?.id
  useEffect(() => { if (reviewed && reviewedId) void startReview({ draft_id: reviewedId }) }, [reviewed, reviewedId, startReview])
  if (!data) return <Loading />
  const families = latestFamilies(data)
  const papers = (data.network.batches.length + (data.compilation?.forms.filter((f) => f.is_reserve).length ?? 2))
  const focus = selected ?? data.objectives[0].id
  const source = data.sources.some((s) => s.id === sourceId) ? sourceId! : data.sources[0].id
  const history = [...data.drafts].reverse()
  function select(id: string | undefined) {
    if (id === selectedId) return
    setSurface(null)
    setSelectedId(id)
  }
  return (
    <>
      <PageTitle eyebrow="1 · AI assessment studio" title="Author enough independent families to isolate every paper.">
        Isolation needs a different question family for every paper: {papers} papers × {data.objectives.length} objectives. A local model drafts a family in a typed expression language, grounded in the curriculum. Code checks it. An examiner approves it.
      </PageTitle>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {data.objectives.map((objective) => {
          const count = families.filter((f) => f.objective_id === objective.id && f.approval_status === 'approved').length
          const spare = count - papers
          return (
            <button key={objective.id} type="button" onClick={() => setSelected(objective.id)} className={cn('rounded-lg border bg-card p-4 text-left transition-all hover:-translate-y-0.5 hover:shadow-md', focus === objective.id && 'border-intaglio ring-2 ring-intaglio/20')}>
              <p className="eyebrow">{objective.curriculum_ref}</p>
              <p className="mt-1 font-display text-lg leading-tight text-ink">{objective.title.en}</p>
              <p className="text-xs text-muted-foreground italic">{objective.title.ms}</p>
              <div className="mt-3 flex gap-1" aria-label={`${count} families for ${papers} papers`}>
                {Array.from({ length: Math.max(count, papers) }, (_, i) => <span key={i} className={cn('h-2 flex-1 rounded-full', i < Math.min(count, papers) ? 'bg-intaglio' : i < count ? 'bg-verdigris' : 'bg-oxblood/30')} />)}
              </div>
              <p className="mt-2 text-xs text-ink-soft">{count} families · {spare >= 0 ? `${spare} spare for recovery` : `${-spare} short of full isolation`}</p>
            </button>
          )
        })}
      </div>
      <div className="mt-8 grid gap-6 xl:grid-cols-[minmax(0,1.15fr)_minmax(0,1fr)]">
        <section className="space-y-4">
          <div className="paper-sheet guilloche flex flex-wrap items-center justify-between gap-4 p-5">
            <div>
              <p className="eyebrow">Draft with the local model</p>
              <p className="font-display text-xl text-ink">{data.objectives.find((o) => o.id === focus)?.title.en}</p>
              <p className="text-xs text-muted-foreground">Local Ollama model · at most three attempts · two to four minutes on this laptop's CPU</p>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <Select value={source} onValueChange={setSourceId} disabled={run.running}>
                <SelectTrigger aria-label="Curriculum source" className="max-w-64 bg-card"><SelectValue /></SelectTrigger>
                <SelectContent>{data.sources.map((s) => <SelectItem key={s.id} value={s.id}>{s.title}</SelectItem>)}</SelectContent>
              </Select>
              <Button size="lg" disabled={run.running} onClick={() => { setSelectedId(undefined); setSurface(null); void start({ objective_id: focus, source_id: source }) }}><Sparkles /> {run.running ? 'Drafting…' : 'Draft a new family'}</Button>
            </div>
          </div>
          <StepTimeline run={run} title="Authoring run" />
          <A2uiSurface messages={surface} />
          {review.error && <Alert variant="destructive"><AlertDescription>{review.error}</AlertDescription></Alert>}
          {draft && <DraftEditor draft={draft} />}
          <SourcePanel scenario={data} />
        </section>
        <section className="space-y-4">
          <Inventory families={families.filter((f) => f.objective_id === focus)} />
          {history.length > 0 && (
            <div className="rounded-lg border bg-card p-5">
              <p className="eyebrow mb-3">Authoring history</p>
              <ul className="divide-y">
                {history.slice(0, 8).map((d) => {
                  const current = d.revisions[d.revisions.length - 1]
                  return (
                    <li key={d.id}>
                      <button type="button" aria-current={d.id === selectedId} onClick={() => select(d.id)}
                        className={cn('flex w-full items-center justify-between gap-3 rounded-md px-2 py-2 text-left text-sm transition-colors hover:bg-muted/60', d.id === selectedId && 'bg-muted')}>
                        <span className="min-w-0 truncate text-ink">{current.family?.stem.en ?? current.validation.checks.find((c) => !c.passed)?.detail ?? d.family_id}</span>
                        <span className="flex shrink-0 items-center gap-2"><span className="font-mono text-[11px] text-muted-foreground">v{current.version}</span><DraftStatus status={d.status} /></span>
                      </button>
                    </li>
                  )
                })}
              </ul>
            </div>
          )}
        </section>
      </div>
    </>
  )
}

function Inventory({ families }: { families: QuestionFamily[] }) {
  return (
    <div className="rounded-lg border bg-card">
      <div className="flex items-center justify-between border-b px-5 py-3"><p className="eyebrow">Approved inventory</p><span className="font-mono text-[11px] text-muted-foreground">{families.length} families</span></div>
      <ul className="divide-y">
        {families.map((family) => (
          <li key={family.family_id} className="px-5 py-3">
            <div className="flex items-center justify-between gap-3">
              <span className="font-mono text-[11px] text-intaglio">{family.family_id} v{family.version}</span>
              <span className="font-mono text-[10.5px] text-muted-foreground">{family.relation}</span>
            </div>
            <p className="mt-1 text-sm leading-snug text-ink">{highlight(family.stem.en)}</p>
            <p className="text-xs leading-snug text-muted-foreground italic">{highlight(family.stem.ms)}</p>
            {family.family_id.startsWith('ai.') && <Badge variant="outline" className="mt-1.5 border-ochre/50 font-mono text-[10px] text-ochre uppercase">AI drafted · examiner approved</Badge>}
          </li>
        ))}
      </ul>
    </div>
  )
}

function highlight(template: string) {
  return template.split(/(\{[a-z][a-z0-9_]*\})/g).map((part, i) => (part.startsWith('{') ? <mark key={i} className="rounded bg-ochre-soft px-0.5 font-mono text-[0.85em] text-ochre">{part.slice(1, -1)}</mark> : part))
}

function SourcePanel({ scenario }: { scenario: Scenario }) {
  const [file, setFile] = useState<File | null>(null)
  const [attribution, setAttribution] = useState('')
  const importSource = useAction<SourceSummary>((s) => `Imported ${s.title} (${extent(s)})`)
  function submit(event: FormEvent) {
    event.preventDefault()
    if (!file) return
    const form = new FormData()
    form.append('file', file)
    form.append('attribution', attribution.trim())
    importSource.mutate({ path: '/sources/import', body: form })
  }
  return (
    <details className="rounded-lg border bg-card p-5">
      <summary className="flex cursor-pointer items-center gap-2 text-sm font-semibold text-ink"><BookOpenText className="size-4" /> Curriculum sources ({scenario.sources.length})</summary>
      <ul className="mt-3 space-y-2">
        {scenario.sources.map((source) => (
          <li key={source.id} className="text-sm">
            <span className="text-ink">{source.title}</span> <span className="text-xs text-muted-foreground">· {extent(source)}</span>
            <p className="text-xs text-muted-foreground">{source.attribution}</p>
          </li>
        ))}
      </ul>
      <form onSubmit={submit} className="mt-4 flex flex-wrap items-center gap-3">
        <input aria-label="Source file" type="file" accept=".txt,.pdf,text/plain,application/pdf" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="text-xs" />
        <Input aria-label="Attribution" placeholder="Attribution" required minLength={2} maxLength={200} value={attribution} onChange={(e) => setAttribution(e.target.value)} className="h-8 max-w-72 text-xs" />
        <Button type="submit" variant="outline" size="sm" disabled={!file || attribution.trim().length < 2 || importSource.isPending}><FileUp /> Import text or PDF</Button>
      </form>
      <p className="mt-2 text-xs text-muted-foreground">Import only material you are permitted to use. Imported documents stay in the local database.</p>
    </details>
  )
}

function extent(source: SourceSummary) {
  return source.standards > 0 ? `${source.standards} learning standards` : `${source.chunks} sections`
}
