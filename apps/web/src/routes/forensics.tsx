import { useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Link, useNavigate } from '@tanstack/react-router'
import { ArrowRight, Check, Clock3, FileSearch, QrCode, ScanText, Upload } from 'lucide-react'
import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { toast } from 'sonner'
import { Loading, PageTitle } from '@/components/page'
import { StepTimeline } from '@/components/steps'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { useAgentRun } from '@/lib/agent'
import { api, nf, paperName, shortId, siteOf, useScenario, type Impact, type Incident, type InstanceCandidate, type Scenario, type Scope } from '@/lib/api'
import { capital, evidenceText, leadSpans, leadText, questionText, scopeOptions } from '@/lib/scope'
import { cn } from '@/lib/utils'

export const Route = createFileRoute('/forensics')({
  component: Forensics,
  validateSearch: (search: Record<string, unknown>) => ({ incident: typeof search.incident === 'string' ? search.incident : undefined }),
})

const samples = [
  { kind: 'page-photo', label: 'Phone photo of a page' },
  { kind: 'cropped-question', label: 'Cropped question, code cut off' },
  { kind: 'occluded-question', label: 'Thumb over the numbers' },
  { kind: 'whatsapp-forward', label: 'WhatsApp forward' },
  { kind: 'threads-two-papers', label: 'Threads post, two papers' },
  { kind: 'retyped-message', label: 'Question retyped in a chat' },
  { kind: 'unrelated', label: 'Unrelated viral image' },
] as const

function localNow() {
  const d = new Date(Date.now() - new Date().getTimezoneOffset() * 60000)
  return d.toISOString().slice(0, 16)
}

function Forensics() {
  const { data } = useScenario()
  const { incident: requested } = Route.useSearch()
  const [selected, setSelected] = useState<string | undefined>(requested)
  const [file, setFile] = useState<File | null>(null)
  const [firstSeen, setFirstSeen] = useState(localNow)
  const [uploading, setUploading] = useState(false)
  const { run, start } = useAgentRun('/api/agents/forensics/run')
  const client = useQueryClient()
  useEffect(() => { if (requested) setSelected(requested) }, [requested])
  useEffect(() => { if (!run.running && run.result) void client.invalidateQueries({ queryKey: ['scenario'] }) }, [run.running, run.result, client])
  if (!data) return <Loading />

  async function analyse(evidence: File) {
    setUploading(true)
    try {
      const form = new FormData()
      form.append('file', evidence)
      form.append('first_seen_at', firstSeen)
      const incident = await api<Incident>('/evidence', form)
      setSelected(incident.id)
      await client.invalidateQueries({ queryKey: ['scenario'] })
      await start({ incident_id: incident.id })
    } catch (error) {
      toast.error(error instanceof Error ? error.message : String(error))
    } finally {
      setUploading(false)
    }
  }
  async function useSample(kind: string) {
    const response = await fetch(`/api/demo-evidence/${kind}`)
    if (!response.ok) return toast.error('Compile papers before generating sample evidence')
    const blob = await response.blob()
    const name = response.headers.get('X-Filename') ?? `${kind}.jpg`
    await analyse(new File([blob], name, { type: blob.type }))
  }
  function submit(event: FormEvent) {
    event.preventDefault()
    if (file) void analyse(file)
  }
  const incident = data.incidents.find((i) => i.id === selected) ?? [...data.incidents].reverse()[0]
  const busy = uploading || run.running
  return (
    <>
      <PageTitle eyebrow="3 · AI leak forensics" title="Trace leaked evidence to the papers that carry it.">
        A readable question can narrow the candidates even when the printed code is cropped away; similar or shared content may remain ambiguous. OCR, printed codes, wording, numbers, equations and multilingual semantic retrieval run locally, and their agreement ranks the leads. A lead is for an examiner, never an accusation.
      </PageTitle>
      {!data.compilation ? (
        <div className="paper-sheet p-8 text-center"><p className="font-display text-xl">Compile papers first.</p><Button asChild className="mt-3"><Link to="/compile">Go to the compiler</Link></Button></div>
      ) : (
        <div className="grid gap-6 xl:grid-cols-[360px_minmax(0,1fr)]">
          <aside className="space-y-4">
            <form onSubmit={submit} className="rounded-lg border bg-card p-5">
              <p className="eyebrow mb-3">Submit evidence</p>
              <label className="flex cursor-pointer flex-col items-center gap-2 rounded-md border-2 border-dashed border-input bg-paper/60 px-4 py-6 text-center hover:border-intaglio">
                <Upload className="size-5 text-intaglio" />
                <span className="text-sm text-ink">{file ? file.name : 'Photo, screenshot, PDF or text'}</span>
                <input type="file" aria-label="Evidence file" className="sr-only" accept="image/png,image/jpeg,application/pdf,text/plain" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
              </label>
              <div className="mt-3 grid gap-1.5">
                <Label htmlFor="first-seen" className="text-xs">First seen</Label>
                <input id="first-seen" type="datetime-local" value={firstSeen} max={localNow()} onChange={(e) => setFirstSeen(e.target.value)} className="h-9 rounded-md border bg-background px-3 text-sm" />
              </div>
              <Button type="submit" className="mt-4 w-full" disabled={!file || busy}><FileSearch /> {busy ? 'Analysing…' : 'Analyse evidence'}</Button>
              <div className="mt-4 border-t pt-3">
                <p className="mb-2 text-xs text-muted-foreground">Or generate synthetic evidence from the compiled papers:</p>
                <div className="grid gap-1.5">{samples.map((s) => <Button key={s.kind} type="button" variant="outline" size="sm" className="justify-start" disabled={busy} onClick={() => void useSample(s.kind)}>{s.label}</Button>)}</div>
              </div>
            </form>
            <StepTimeline run={run} title="Forensic run" />
            <div className="rounded-lg border bg-card p-5">
              <p className="eyebrow mb-2">Reports</p>
              <ul className="space-y-1">
                {[...data.incidents].reverse().map((i) => (
                  <li key={i.id}><button type="button" onClick={() => setSelected(i.id)} className={cn('flex w-full items-center justify-between rounded px-2 py-1.5 text-left text-sm hover:bg-muted', incident?.id === i.id && 'bg-muted')}><span className="truncate">{shortId(i.id)} · {i.evidence.filename}</span><span className="font-mono text-[10px] text-muted-foreground">{i.status}</span></button></li>
                ))}
                {!data.incidents.length && <li className="text-sm text-muted-foreground">No evidence yet.</li>}
              </ul>
            </div>
          </aside>
          {incident ? <IncidentView key={incident.id} incident={incident} scenario={data} /> : <div className="paper-sheet guilloche grid h-80 place-items-center"><p className="font-display text-2xl text-ink-soft">Submit evidence to begin.</p></div>}
        </div>
      )}
    </>
  )
}

const position = { before_sitting: ['Seen before the sitting', 'bg-oxblood-soft text-oxblood'], during_sitting: ['Seen during the sitting', 'bg-ochre-soft text-ochre'], after_sitting: ['Seen after the sitting ended', 'bg-verdigris-soft text-verdigris'], undetermined: ['Multiple sitting windows · verify timing', 'bg-ochre-soft text-ochre'] } as const

function IncidentView({ incident, scenario }: { incident: Incident; scenario: Scenario }) {
  const report = incident.report
  const [timingText, timingTone] = position[incident.timing.position]
  const isImage = incident.evidence.mime_type.startsWith('image/')
  const passes = report?.extraction.passes ?? []
  const used = passes.find((p) => p.chosen)
  const chosen = used?.transform ? used : undefined
  const [showOriginal, setShowOriginal] = useState(false)
  const derived = isImage && chosen && !showOriginal
  // Supporting lines are boxes on the pass used for matching, so they overlay only that image.
  const lines = report && used && isImage && (derived || !chosen) ? leadSpans(report.fusion).map((i) => report.extraction.lines[i]).filter((line) => line?.box && line.page === used.page) : []
  return (
    <section className="space-y-4">
      <div className="grid gap-4 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
        <div className="paper-sheet overflow-hidden">
          {isImage ? (
            <div className="grid place-items-center bg-muted">
              <div className="relative max-w-full">
                {derived ? <img src={`/api/incidents/${incident.id}/derived/${chosen.name}?page=${chosen.page}`} alt="Derived copy used for OCR" className="block max-h-[420px] max-w-full" />
                  : <img src={`/api/incidents/${incident.id}/evidence`} alt={`Evidence ${incident.evidence.filename}`} className="block max-h-[420px] max-w-full" />}
                {used && lines.map((line, i) => {
                  const [x0, y0, x1, y1] = line.box!
                  return <span key={i} aria-hidden className="pointer-events-none absolute rounded-sm border-2 border-ochre bg-ochre/15" style={{ left: `${(x0 / used.width) * 100}%`, top: `${(y0 / used.height) * 100}%`, width: `${((x1 - x0) / used.width) * 100}%`, height: `${((y1 - y0) / used.height) * 100}%` }} />
                })}
              </div>
            </div>
          ) : <pre className="max-h-[420px] overflow-auto p-4 font-mono text-xs whitespace-pre-wrap text-ink">{report?.extraction.text ?? 'Analysis pending'}</pre>}
          {passes.length > 0 && (
            <ul className="divide-y border-t text-xs">
              {passes.map((p) => (
                <li key={`${p.page}-${p.name}`} className={cn('flex items-baseline gap-3 px-3 py-1.5', p.chosen && 'bg-intaglio/5')}>
                  <span className="w-24 shrink-0 font-mono text-ink">{p.name}{passes.some((q) => q.page > 0) ? ` · p${p.page + 1}` : ''}</span>
                  <span className="min-w-0 flex-1 text-muted-foreground">{p.steps.join(' · ') || 'As received'}</span>
                  <span className="shrink-0 font-mono text-muted-foreground">{p.lines.length} lines · {p.mean_score.toFixed(2)}</span>
                  <span className="w-4 shrink-0">{p.chosen && <Check className="size-3.5 text-verdigris" aria-label="Used for matching" />}</span>
                </li>
              ))}
            </ul>
          )}
          <div className="flex flex-wrap items-center justify-between gap-2 border-t p-3 text-xs">
            <span className="font-mono text-muted-foreground">{incident.evidence.filename} · sha256 {incident.evidence.sha256.slice(0, 12)}…</span>
            <span className="flex items-center gap-2">
              {isImage && chosen && <Button type="button" variant="outline" size="sm" className="h-6 px-2 text-xs" onClick={() => setShowOriginal((v) => !v)}>{showOriginal ? 'Show corrected copy' : 'Show original'}</Button>}
              <span className={cn('flex items-center gap-1 rounded px-2 py-0.5', timingTone)}><Clock3 className="size-3" /> {timingText}</span>
            </span>
          </div>
        </div>
        <div className="space-y-4">
          {report ? <Findings incident={incident} scenario={scenario} /> : <div className="rounded-lg border bg-card p-5 text-sm text-muted-foreground">Analysis has not completed for this report.</div>}
        </div>
      </div>
      {report && !incident.scope && <ConfirmScope incident={incident} scenario={scenario} />}
      {incident.scope && <div className="flex items-center justify-between rounded-lg border bg-card p-4 text-sm"><span>Scope confirmed: <strong>{incident.scope.type.replace('_', ' ')} {shortId(incident.scope.id)}</strong></span><Button asChild size="sm"><Link to="/recovery" search={{ incident: incident.id }}>Plan recovery <ArrowRight /></Link></Button></div>}
    </section>
  )
}

const chipTone = { agrees: 'bg-intaglio text-white', partial: 'bg-ochre-soft text-ochre', weak: 'bg-muted text-muted-foreground' }

/** One chip per channel; agreeing channels are filled. */
function Chips({ candidate }: { candidate: InstanceCandidate }) {
  const { channels: c, agreeing } = candidate
  const tone = (name: InstanceCandidate['agreeing'][number], otherwise: keyof typeof chipTone = 'weak') => (agreeing.includes(name) ? 'agrees' : otherwise)
  const chips: [string, keyof typeof chipTone, string?][] = []
  if (c.code) chips.push(['Code', 'agrees'])
  chips.push([`Wording ${Math.round(c.wording)}`, tone('wording'), `The aligned wording covers ${Math.round(c.coverage * 100)}% of the printed stem`])
  if (c.numbers.expected) chips.push([`Numbers ${c.numbers.found}/${c.numbers.expected}`, tone('numbers', 'partial'), agreeing.includes('numbers') ? undefined : 'Not every printed number was read'])
  if (c.equation === 'exact') chips.push(['Equation', 'agrees'])
  if (c.semantic_rank !== null) chips.push([`Semantic #${c.semantic_rank}`, tone('semantic'), c.semantic_cosine !== null ? `Cosine similarity ${c.semantic_cosine}` : undefined])
  return (
    <div className="mt-1.5 flex flex-wrap gap-1">
      {chips.map(([label, kind, title]) => <span key={label} title={title} className={cn('rounded px-1.5 py-0.5 font-mono text-[10.5px]', chipTone[kind])}>{label}</span>)}
    </div>
  )
}

function Findings({ incident, scenario }: { incident: Incident; scenario: Scenario }) {
  const report = incident.report!
  const fusion = report.fusion
  const decoded = fusion.papers.filter((p) => p.code)
  const top = fusion.instances.slice(0, 3)
  return (
    <>
      <div className="rounded-lg border bg-card p-5">
        <p className="eyebrow mb-2 flex items-center gap-1.5"><ScanText className="size-3.5" /> Extraction · {report.extraction.method}{report.extraction.confidence !== null ? ` · recogniser score ${report.extraction.confidence}` : ''}</p>
        <p className="line-clamp-4 font-mono text-xs whitespace-pre-wrap text-ink-soft">{report.extraction.text || 'No text recognised'}</p>
        {decoded.length ? decoded.map((p) => (
          <p key={p.form_id} className="mt-3 flex items-center gap-2 rounded-md bg-intaglio/10 px-3 py-2 text-sm text-intaglio"><QrCode className="size-4" /> Printed code identifies the {paperName(scenario, p.form_id)}, held at {siteOf(scenario, p.storage_site_id)?.name}</p>
        )) : <p className="mt-3 text-xs text-muted-foreground">No printed code decoded; identification relies on the question content.</p>}
      </div>
      <div className="rounded-lg border bg-card p-5">
        <div className={cn('rounded-md px-3 py-2.5', fusion.lead ? 'bg-ochre-soft text-ink' : 'bg-muted text-ink-soft')}>
          <p className="text-sm font-semibold">{fusion.lead ? `Lead: ${leadText(fusion.lead, fusion, scenario)}` : `Abstained: ${fusion.abstention_reason}`}</p>
          {fusion.lead_reason && <p className="mt-0.5 text-xs">{fusion.lead_reason}</p>}
          {fusion.other_leads.length > 0 && <p className="mt-1 text-xs font-medium">Also shows: {fusion.other_leads.map((item) => leadText(item, fusion, scenario)).join('; ')}</p>}
        </div>
        <ul className="mt-3 space-y-2">
          {top.map((c) => (
            <li key={c.instance_id} className={cn('rounded-md border p-2.5', c.level === 'instance' && 'border-intaglio/40 bg-intaglio/5', c.level === 'family' && 'border-ochre/50 bg-ochre-soft/40')}>
              <div className="flex items-baseline justify-between gap-2">
                <span className="text-sm text-ink">{capital(questionText(c, scenario))}</span>
                <span className="font-mono text-[10.5px] text-muted-foreground">{c.family_id}</span>
              </div>
              <Chips candidate={c} />
              {c.spans.length > 0 && (
                <blockquote className="mt-1.5 border-l-2 border-intaglio/30 pl-2 font-mono text-[11px] text-ink-soft">
                  {c.spans.slice(0, 4).map((i) => <p key={i} className="truncate">{report.extraction.lines[i]?.text}</p>)}
                  {c.spans.length > 4 && <p>…</p>}
                </blockquote>
              )}
              {c.contradictions.map((x) => <p key={x} className="mt-1 text-[11px] text-oxblood">{x}</p>)}
            </li>
          ))}
          {!top.length && <li className="text-sm text-muted-foreground">No printed question matched.</li>}
        </ul>
        {fusion.papers.length > 0 && (
          <div className="mt-3 grid gap-3 text-xs sm:grid-cols-2">
            <div>
              <p className="eyebrow mb-1">Papers</p>
              <ul className="space-y-0.5">{fusion.papers.slice(0, 3).map((p) => <li key={p.form_id} className="flex justify-between gap-2"><span className="text-ink">{paperName(scenario, p.form_id)}</span><span className="font-mono text-muted-foreground">{evidenceText(p.questions.length, p.families.length, p.code)}</span></li>)}</ul>
            </div>
            <div>
              <p className="eyebrow mb-1">Storage sites</p>
              <ul className="space-y-0.5">{fusion.storage_sites.slice(0, 3).map((s) => <li key={s.storage_site_id} className="flex justify-between gap-2"><span className="text-ink">{siteOf(scenario, s.storage_site_id)?.name ?? s.storage_site_id}</span><span className="font-mono text-muted-foreground">{evidenceText(s.questions, s.families, s.code)}</span></li>)}</ul>
            </div>
          </div>
        )}
        <p className="mt-3 text-[10.5px] text-muted-foreground">{fusion.score_note}</p>
        <p className="mt-1 text-[11px] text-muted-foreground">Semantic channel ({report.semantic.model ?? 'local'}): {report.semantic.status}{report.semantic.candidates[0] ? ` · top ${shortId(report.semantic.candidates[0].instance_id)} cosine ${report.semantic.candidates[0].cosine_similarity}` : report.semantic.reason ? ` · ${report.semantic.reason}` : ''}</p>
      </div>
      {report.historical && <div className="rounded-lg border bg-card p-5">
        <p className="eyebrow mb-2">Historical papers</p>
        <p className="text-xs text-muted-foreground">{report.historical.complete ? `${report.historical.searched_forms} historical papers searched.` : 'Historical search incomplete: the archive exceeds the search limit.'} These are possible matches, not current exposure or proof of where the leak originated. Historical matching does not use semantic ranking.</p>
        {report.historical.matches.length > 0 && <ul className="mt-3 space-y-2">{report.historical.matches.map((match) => <li key={match.form_id} className="rounded-md border p-3 text-xs">
          <p className="font-mono break-all">{match.form_id}</p>
          <p className="mt-1 text-muted-foreground">Compilation {match.compilation_id} · {evidenceText(match.instance_ids.length, match.family_ids.length, match.code)}</p>
          <a href={`/api/forms/${encodeURIComponent(match.form_id)}/paper`} target="_blank" rel="noreferrer" className="text-intaglio underline">Open historical paper</a>
          {match.current_content_matches.length > 0 && <p className="mt-1 text-ochre">Content on this historical paper also appears in current papers. Review the matching current scopes below; they are not confirmed exposed.</p>}
          {match.contradictions.map((text) => <p key={text} className="mt-1 text-oxblood">{text}</p>)}
        </li>)}</ul>}
        {report.historical.complete && report.historical.searched_forms > 0 && report.historical.matches.length === 0 && <p className="mt-2 text-xs text-muted-foreground">No evidence-backed historical matches met the thresholds.</p>}
      </div>}
    </>
  )
}

function ConfirmScope({ incident, scenario }: { incident: Incident; scenario: Scenario }) {
  const navigate = useNavigate()
  const client = useQueryClient()
  const [sat, setSat] = useState(false)
  const [previews, setPreviews] = useState<Record<string, Impact | string>>({})
  const groups = useMemo(() => scopeOptions(incident, scenario), [incident, scenario])
  const options = useMemo(() => groups.flatMap((group) => group.options), [groups])
  useEffect(() => {
    let cancelled = false
    for (const option of options) {
      api<Impact>(`/incidents/${incident.id}/impact-preview`, { scope: option.scope, target_id: option.id })
        .then((impact) => { if (!cancelled) setPreviews((p) => ({ ...p, [option.key]: impact })) })
        .catch((error) => { if (!cancelled) setPreviews((p) => ({ ...p, [option.key]: error.message })) })
    }
    return () => { cancelled = true }
  }, [options, incident.id])
  async function confirm(scope: Scope, id: string) {
    try {
      await api(`/incidents/${incident.id}/confirm`, { scope, target_id: id, sitting_status: sat ? 'sat' : 'not_yet_sat' })
      await client.invalidateQueries({ queryKey: ['scenario'] })
      toast.success('Scope confirmed by the examiner')
      void navigate({ to: '/recovery', search: { incident: incident.id } })
    } catch (error) {
      toast.error(error instanceof Error ? error.message : String(error))
    }
  }
  if (!options.length) return <div className="rounded-lg border bg-card p-5 text-sm text-muted-foreground">The evidence does not trace to any paper in use. Nothing to confirm.</div>
  return (
    <div className="rounded-lg border-2 border-ink/80 bg-card p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div><p className="eyebrow">Examiner decision · simulated</p><p className="font-display text-xl text-ink">What exactly was compromised?</p></div>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={sat} onChange={(e) => setSat(e.target.checked)} className="accent-oxblood" /> This paper has already been sat</label>
      </div>
      <div className="space-y-4">
        {groups.map((group) => (
          <div key={group.key}>
            {groups.length > 1 && <p className="mb-2 text-sm font-medium text-ink">{group.title}</p>}
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              {group.options.map((option) => {
                const preview = previews[option.key]
                return (
                  <button key={option.key} type="button" onClick={() => void confirm(option.scope, option.id)} className="group rounded-md border bg-paper/60 p-3 text-left transition-colors hover:border-oxblood hover:bg-oxblood-soft/50">
                    <p className="text-sm font-semibold text-ink">{option.title}</p>
                    <p className="font-mono text-[11px] text-muted-foreground">{option.detail}</p>
                    <p className="mt-2 text-sm">{typeof preview === 'object' ? <><span className="numeral text-lg text-oxblood">{nf.format(preview.affected_candidate_count)}</span> <span className="text-xs text-muted-foreground">candidates · {preview.affected_batch_ids.length} batch{preview.affected_batch_ids.length === 1 ? '' : 'es'}</span>{preview.related.length > 0 && <span className="block text-xs text-ochre">+{preview.related.length} uncertain related</span>}</> : <span className="text-xs text-muted-foreground">{preview ?? 'Tracing…'}</span>}</p>
                    <p className="mt-1 text-[11px] text-oxblood opacity-0 transition-opacity group-hover:opacity-100">Confirm this scope →</p>
                  </button>
                )
              })}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
