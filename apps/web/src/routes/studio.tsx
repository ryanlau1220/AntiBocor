import { stageIcons } from '@/components/icons'
import { createFileRoute } from '@tanstack/react-router'
import { Spinner } from '@/components/ui/spinner'
import { useQueryClient } from '@tanstack/react-query'
import { Sparkles } from 'lucide-react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { A2uiSurface } from '@/components/a2ui-surface'
import { LocalAiPanel } from '@/components/local-ai'
import { DraftEditor, editOf, formOf } from '@/components/draft-editor'
import { objectiveCount, FamilyLibrary, ObjectiveCard, SourcePanel } from '@/components/studio-left'
import { ApprovalActions, RevisionHistory, SourceCitations, ValidationEvidence } from '@/components/studio-evidence'
import { DraftPreview } from '@/components/studio-preview'

import { Loading, PageTitle } from '@/components/page'
import { RecoveryReturn } from '@/components/recovery-return'
import { SplitPane } from '@/components/split-pane'
import { SourceMapping } from '@/components/source-mapping'
import { StepTimeline } from '@/components/steps'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { applyEvent, useAgentRun, type AgentRun } from '@/lib/agent'
import { browserAuthoringServices, runBrowserAuthoring } from '@/lib/browser-authoring'
import { useScenario, type Draft, type FamilyEdit } from '@/lib/api'
import { useLocale, useT } from '@/lib/i18n'
import { studioCopy } from '@/lib/studio-copy'
import { useLocalAi } from '@/lib/local-ai/store'

export const Route = createFileRoute('/studio')({
  component: Studio,
  validateSearch: (search: Record<string, unknown>): { objective: string | undefined; incident?: string; format?: 'numeric' | 'multiple_choice' } => ({ format: search.format === 'numeric' || search.format === 'multiple_choice' ? search.format : undefined, objective: typeof search.objective === 'string' ? search.objective : undefined, incident: typeof search.incident === 'string' ? search.incident : undefined }),
})

function Studio() {
  const t = useT()
  const { locale } = useLocale()
  const s = studioCopy[locale]
  const { data } = useScenario()
  const { objective: requested, incident, format: requestedFormat } = Route.useSearch()
  const [selected, setSelected] = useState<string | undefined>(requested)
  const [sourceId, setSourceId] = useState<string>()
  const [format, setFormat] = useState<'numeric' | 'multiple_choice'>(requestedFormat ?? 'numeric')
  const [brief, setBrief] = useState('')
  const [runtime, setRuntime] = useState<'ollama' | 'browser'>('ollama')
  const [browserRun, setBrowserRun] = useState<{ running: boolean; stage: string; error: string | null }>({ running: false, stage: '', error: null })
  const [browserTrace, setBrowserTrace] = useState<AgentRun>({ steps: [], running: false, error: null, activity: null, result: null })
  const browserAbort = useRef<AbortController | null>(null)
  const ai = useLocalAi()
  const [selectedId, setSelectedId] = useState<string>()
  const [pendingEdit, setPendingEdit] = useState<{ key: string; edit: FamilyEdit | null; changed: boolean }>()
  const onEdit = useCallback((key: string, edit: FamilyEdit | null, changed: boolean) => setPendingEdit({ key, edit, changed }), [])
  // One review surface: the newest ACTIVITY_SNAPSHOT from either the authoring or the review run.
  const [surface, setSurface] = useState<unknown[] | null>(null)
  const { run, start, cancel } = useAgentRun('/api/agents/studio/run')
  const { run: review, start: startReview } = useAgentRun('/api/agents/studio/review')
  const client = useQueryClient()
  useEffect(() => () => { browserAbort.current?.abort() }, [])
  useEffect(() => { if (requested) setSelected(requested) }, [requested])
  useEffect(() => {
    if (!run.result) return
    if (typeof run.result.draft_id === 'string') setSelectedId(run.result.draft_id)
    void client.invalidateQueries({ queryKey: ['scenario'] })
  }, [run.result, client])
  useEffect(() => { if (run.activity) setSurface(run.activity) }, [run.activity])
  useEffect(() => { if (browserTrace.activity) setSurface(browserTrace.activity) }, [browserTrace.activity])
  useEffect(() => { if (review.activity) setSurface(review.activity) }, [review.activity])
  const draft = data?.drafts.find((d) => d.id === selectedId)
  const revision = draft?.revisions[draft.revisions.length - 1]
  const editKey = draft && revision ? `${draft.id}:${revision.version}` : undefined
  const currentEdit = pendingEdit && pendingEdit.key === editKey ? pendingEdit.edit : revision?.family ? editOf(formOf(revision.family)) : null
  const hasUnsavedEdits = Boolean(pendingEdit && pendingEdit.key === editKey && pendingEdit.changed)
  const reviewed = draft && `${draft.id}:${draft.revisions.length}:${draft.status}`
  const reviewedId = draft?.id
  useEffect(() => { if (reviewed && reviewedId) void startReview({ draft_id: reviewedId }) }, [reviewed, reviewedId, startReview])
  if (!data) return <Loading />
  const focus = selected ?? data.objectives[0].id
  const source = data.sources.some((s) => s.id === sourceId) ? sourceId! : data.sources[0].id
  const running = run.running || browserRun.running
  async function draftInBrowser() {
    if (browserAbort.current) return
    const controller = new AbortController()
    browserAbort.current = controller
    setBrowserRun({ running: true, stage: t.ai.authoring.preparing, error: null })
    setBrowserTrace({ steps: [], running: true, error: null, activity: null, result: null })
    try {
      const result = await runBrowserAuthoring({ objective_id: focus, source_id: source, format, ...(brief.trim() ? { brief: brief.trim() } : {}) }, controller.signal, (step) => {
        setBrowserRun({ running: true, stage: step.stage === 'intent' ? t.ai.authoring.interpreting : step.stage === 'wording' ? t.ai.authoring.wording : t.ai.authoring.saved, error: null })
      }, browserAuthoringServices((event) => setBrowserTrace((current) => applyEvent(current, event, Date.now()))))
      setSelectedId(result.draft_id ?? undefined)
      await client.invalidateQueries({ queryKey: ['scenario'] })
      setBrowserRun({ running: false, stage: t.ai.authoring.saved, error: null })
    } catch (error) {
      setBrowserRun({ running: false, stage: '', error: controller.signal.aborted ? t.ai.authoring.cancelled : error instanceof Error ? error.message : t.ai.authoring.failed })
    } finally {
      browserAbort.current = null
      setBrowserTrace((current) => ({ ...current, running: false }))
    }
  }
  function select(id: string | undefined) {
    if (id === selectedId) return
    setSurface(null)
    setSelectedId(id)
  }
  const hasEvidence = Boolean(draft) || data.drafts.length > 0
  return (
    <>
      <PageTitle icon={stageIcons.author} title={t.pages.studio} />
      <p className="-mt-4 mb-6 max-w-3xl text-sm text-ink-soft">{s.ownership}</p>
      <RecoveryReturn incident={incident} />
      <div aria-label={s.objectives} className="grid grid-cols-2 gap-x-4 gap-y-3 xl:grid-cols-4 xl:gap-x-6">
        {data.objectives.map((objective) => (
          <ObjectiveCard key={objective.id} objective={objective} selected={focus === objective.id} count={objectiveCount(data, objective.id)} onSelect={() => setSelected(objective.id)} />
        ))}
      </div>
      <div className="mt-6">
        <SplitPane label={t.split.studio} columns={hasEvidence ? 'minmax(0,0.95fr) minmax(0,1.25fr) minmax(0,0.9fr)' : 'minmax(0,1fr) minmax(0,1.3fr)'} panes={[
          { id: 'sources', title: s.curriculum, content: (
            <section className="space-y-4" aria-label={s.curriculumSources}>
              <FamilyLibrary objectiveId={focus} />
              <SourcePanel scenario={data} />
              <SourceMapping sourceId={source} objectiveId={focus} />
            </section>
          ) },
          { id: 'draft', title: s.desk, content: (
            <section className="space-y-4" aria-label={s.desk}>
              <details className="paper-sheet">
              <summary className="cursor-pointer px-5 py-4 font-display text-title-3 text-ink">{s.draftModel}</summary>
              <div className="space-y-4 p-4 pt-0">
              <LocalAiPanel />
              <div className="paper-sheet p-5">
                <div className="flex flex-wrap items-baseline justify-between gap-2 border-b pb-3">
                  <p className="font-display text-xl text-ink">{data.objectives.find((o) => o.id === focus)?.title[locale]}</p>
                </div>
                <div className="mt-4 grid gap-4 sm:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
                  <div className="grid min-w-0 gap-2 sm:col-span-2"><Label htmlFor="studio-runtime">{t.ai.authoring.model}</Label><Select value={runtime} onValueChange={(value) => setRuntime(value as 'ollama' | 'browser')} disabled={running}>
                    <SelectTrigger id="studio-runtime" aria-label={t.ai.authoring.model}><SelectValue /></SelectTrigger>
                    <SelectContent><SelectItem value="ollama">{t.ai.authoring.server}</SelectItem><SelectItem value="browser">{t.ai.authoring.browser}</SelectItem></SelectContent>
                  </Select></div>
                  <div className="grid min-w-0 gap-2"><Label htmlFor="studio-source">{s.source}</Label><Select value={source} onValueChange={setSourceId} disabled={running}>
                    <SelectTrigger id="studio-source" aria-label={s.source} className="min-w-0 w-full bg-card [&>span]:min-w-0 [&>span]:truncate"><SelectValue /></SelectTrigger>
                    <SelectContent>{data.sources.map((s) => <SelectItem key={s.id} value={s.id}>{s.title}</SelectItem>)}</SelectContent>
                  </Select></div>
                  <div className="grid min-w-0 gap-2"><Label htmlFor="studio-format">{s.format}</Label><Select value={format} onValueChange={(value) => setFormat(value as 'numeric' | 'multiple_choice')} disabled={running}>
                    <SelectTrigger id="studio-format" aria-label={s.format} className="min-w-0 w-full bg-card [&>span]:min-w-0 [&>span]:truncate"><SelectValue /></SelectTrigger>
                    <SelectContent><SelectItem value="numeric">{s.numeric}</SelectItem><SelectItem value="multiple_choice">{s.multiple}</SelectItem></SelectContent>
                  </Select></div>
                  <div className="grid gap-2 sm:col-span-2"><Label htmlFor="studio-brief">{s.brief} <span className="font-normal text-ink-soft">({s.optional})</span></Label><Textarea id="studio-brief" maxLength={200} value={brief} onChange={(event) => setBrief(event.target.value)} disabled={running} placeholder={s.briefPlaceholder} className="min-h-16 resize-y bg-card" /></div>
                </div>
                <div className="mt-4 flex flex-wrap items-center gap-3"><Button size="lg" disabled={running || (runtime === 'browser' && ai.status !== 'ready' && ai.status !== 'cancelled')} onClick={() => { setSelectedId(undefined); setSurface(null); const text = brief.trim(); if (runtime === 'browser') void draftInBrowser(); else void start({ objective_id: focus, source_id: source, format, ...(text ? { brief: text } : {}) }) }}>{running ? <Spinner /> : <Sparkles aria-hidden="true" />} {running ? s.drafting : s.draft}</Button>
                {running && <Button type="button" variant="outline" size="lg" onClick={() => { if (runtime === 'browser') { browserAbort.current?.abort(); setBrowserRun((current) => ({ ...current, stage: t.ai.authoring.cancelling })) } else cancel() }}>{s.cancel}</Button>}</div>
                {runtime === 'browser' && browserRun.stage && <p role="status" className="mt-3 text-sm text-ink-soft">{browserRun.stage}</p>}
                {runtime === 'browser' && browserRun.error && <Alert variant="destructive" className="mt-3"><AlertDescription>{browserRun.error}</AlertDescription></Alert>}
              </div>
              </div>
              </details>
              <StepTimeline run={runtime === 'browser' ? browserTrace : run} title={s.run} />
              <A2uiSurface messages={surface} />
              {review.error && <Alert variant="destructive"><AlertDescription>{review.error}</AlertDescription></Alert>}
              {draft && <DraftEditor draft={draft} onEdit={onEdit} />}
              {draft && revision?.family && <DraftPreview key={editKey} draft={draft} edit={currentEdit} />}
            </section>
          ) },
          ...(hasEvidence ? [
          { id: 'evidence', title: s.evidence, content: (
            <section className="space-y-4" aria-label={s.validation}>
              {draft ? (
                <>
                  <ValidationEvidence draft={draft} revision={draft.revisions[draft.revisions.length - 1]} />
                  <SourceCitations chunks={draft.retrieved} lexicalOnly={draft.embedding_model === 'lexical-only'} />
                  <RevisionHistory draft={draft} selected />
                  <ApprovalActions draft={draft} unsaved={hasUnsavedEdits} />
                </>
              ) : <DraftList drafts={data.drafts} selectedId={selectedId} onSelect={select} />}
            </section>
          ) }
          ] : []),
        ]} />
      </div>
    </>
  )
}

function DraftList({ drafts, selectedId, onSelect }: { drafts: Draft[]; selectedId: string | undefined; onSelect: (id: string | undefined) => void }) {
  const s = studioCopy[useLocale().locale]
  const history = [...drafts].reverse()
  if (history.length === 0) return null
  return (
    <section aria-labelledby="studio-drafts" className="paper-sheet">
      <h2 id="studio-drafts" className="px-5 pt-4 pb-3 font-display text-title-3 font-medium text-ink">{s.history}</h2>
      <hr className="rule-hair" />
      <ul className="divide-y">
        {history.slice(0, 8).map((d) => {
          const current = d.revisions[d.revisions.length - 1]
          return (
            <li key={d.id}>
              <button type="button" aria-current={d.id === selectedId} onClick={() => onSelect(d.id)}
                className="flex w-full items-center justify-between gap-3 rounded-md px-5 py-2 text-left text-sm transition-colors hover:bg-muted/60">
                <span className="min-w-0 truncate text-ink">{current.family?.stem.en ?? current.validation.checks.find((c) => !c.passed)?.detail ?? d.brief}</span>
                <span className="font-mono text-xs text-muted-foreground">v{current.version}</span>
              </button>
            </li>
          )
        })}
      </ul>
    </section>
  )
}
