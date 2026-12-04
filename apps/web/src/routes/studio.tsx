import { createFileRoute } from '@tanstack/react-router'
import { useQueryClient } from '@tanstack/react-query'
import { Sparkles } from 'lucide-react'
import { useEffect, useState } from 'react'
import { A2uiSurface } from '@/components/a2ui-surface'
import { DraftEditor } from '@/components/draft-editor'
import { objectiveCount, FamilyLibrary, ObjectiveCard, SourcePanel } from '@/components/studio-left'
import { ApprovalActions, RevisionHistory, SourceCitations, ValidationEvidence } from '@/components/studio-evidence'
import { DraftPreview } from '@/components/studio-preview'
import { Loading, PageTitle } from '@/components/page'
import { RecoveryReturn } from '@/components/recovery-return'
import { SplitPane } from '@/components/split-pane'
import { StepTimeline } from '@/components/steps'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useAgentRun } from '@/lib/agent'
import { useScenario, type Draft, type FamilyEdit } from '@/lib/api'
import { useT } from '@/lib/i18n'

export const Route = createFileRoute('/studio')({
  component: Studio,
  validateSearch: (search: Record<string, unknown>): { objective: string | undefined; incident?: string } => ({ objective: typeof search.objective === 'string' ? search.objective : undefined, incident: typeof search.incident === 'string' ? search.incident : undefined }),
})

function Studio() {
  const t = useT()
  const { data } = useScenario()
  const { objective: requested, incident } = Route.useSearch()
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
  const papers = (data.network.batches.length + (data.compilation?.forms.filter((f) => f.is_reserve).length ?? 2))
  const focus = selected ?? data.objectives[0].id
  const source = data.sources.some((s) => s.id === sourceId) ? sourceId! : data.sources[0].id
  function select(id: string | undefined) {
    if (id === selectedId) return
    setSurface(null)
    setSelectedId(id)
  }
  return (
    <>
      <PageTitle title={t.pages.studio} />
      <RecoveryReturn incident={incident} />
      <div aria-label="Objective capacity" className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        {data.objectives.map((objective) => (
          <ObjectiveCard key={objective.id} objective={objective} selected={focus === objective.id} count={objectiveCount(data, objective.id)} papers={papers} onSelect={() => setSelected(objective.id)} />
        ))}
      </div>
      <div className="mt-8">
        <SplitPane label={t.split.studio} columns="minmax(0,0.95fr) minmax(0,1.25fr) minmax(0,0.9fr)" panes={[
          { id: 'sources', title: 'Curriculum', content: (
            <section className="space-y-4" aria-label="Curriculum and sources">
              <SourcePanel scenario={data} />
              <FamilyLibrary objectiveId={focus} scenario={data} />
            </section>
          ) },
          { id: 'draft', title: 'Authoring desk', content: (
            <section className="space-y-4" aria-label="Authoring desk">
              <div className="paper-sheet flex flex-wrap items-center justify-between gap-4 p-5">
                <div>
                  <p className="eyebrow">Draft with the local model</p>
                  <p className="font-display text-xl text-ink">{data.objectives.find((o) => o.id === focus)?.title.en}</p>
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
              {draft && editOf(draft) && <DraftPreview draft={draft} edit={editOf(draft)!} />}
            </section>
          ) },
          { id: 'evidence', title: 'Evidence', content: (
            <section className="space-y-4" aria-label="Validation evidence">
              {draft ? (
                <>
                  <ValidationEvidence draft={draft} revision={draft.revisions[draft.revisions.length - 1]} />
                  <SourceCitations chunks={draft.retrieved} />
                  <RevisionHistory draft={draft} selected />
                  <ApprovalActions draft={draft} />
                </>
              ) : <DraftList drafts={data.drafts} selectedId={selectedId} onSelect={select} />}
            </section>
          ) },
        ]} />
      </div>
    </>
  )
}

/** The current draft's editable fields, in the shape the preview endpoint expects. */
function editOf(draft: Draft): FamilyEdit | undefined {
  const revision = draft.revisions[draft.revisions.length - 1]
  const family = revision.family
  if (!family) return undefined
  return {
    stem_ms: family.stem.ms, stem_en: family.stem.en, relation: family.relation,
    parameters: family.parameters.map((p) => ({ name: p.name, min: p.min, max: p.max, step: p.step ?? 1 })),
    derived: (family.derived ?? []).map((d) => ({ name: d.name, expression: d.expression })),
  }
}

function DraftList({ drafts, selectedId, onSelect }: { drafts: Draft[]; selectedId: string | undefined; onSelect: (id: string | undefined) => void }) {
  const history = [...drafts].reverse()
  if (history.length === 0) return null
  return (
    <section aria-labelledby="studio-drafts" className="paper-sheet">
      <h2 id="studio-drafts" className="px-5 pt-4 pb-3 font-display text-title-3 font-medium text-ink">Authoring history</h2>
      <hr className="rule-hair" />
      <ul className="divide-y">
        {history.slice(0, 8).map((d) => {
          const current = d.revisions[d.revisions.length - 1]
          return (
            <li key={d.id}>
              <button type="button" aria-current={d.id === selectedId} onClick={() => onSelect(d.id)}
                className="flex w-full items-center justify-between gap-3 rounded-md px-5 py-2 text-left text-sm transition-colors hover:bg-muted/60">
                <span className="min-w-0 truncate text-ink">{current.family?.stem.en ?? current.validation.checks.find((c) => !c.passed)?.detail ?? d.family_id}</span>
                <span className="font-mono text-[11px] text-muted-foreground">v{current.version}</span>
              </button>
            </li>
          )
        })}
      </ul>
    </section>
  )
}
