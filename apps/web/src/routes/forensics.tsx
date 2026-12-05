import { useQueryClient } from '@tanstack/react-query'
import { Meta } from '@/components/paper'
import { createFileRoute, Link, useNavigate } from '@tanstack/react-router'
import { ArrowRight, Ellipsis } from 'lucide-react'
import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { toast } from 'sonner'
import { IncidentEvidence, reportIsCurrent } from '@/components/incident-evidence'
import { CodeIcon, EvidenceIcon, LeadIcon, ReadIcon, scopeIcons, stageIcons } from '@/components/icons'
import { EvidenceSamples } from '@/components/sample-button'
import { EmptyState, Loading, PageTitle } from '@/components/page'
import { MatchedPaper } from '@/components/matched-paper'
import { StepTimeline } from '@/components/steps'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { useAgentRun } from '@/lib/agent'
import { api, nf, paperName, questionLabel, scopeLabel, siteOf, useScenario, type Impact, type Incident, type InstanceCandidate, type Scenario, type Scope } from '@/lib/api'
import { capital, evidenceText, leadSpans, leadText, questionText, scopeOptions } from '@/lib/scope'
import { useLocale, useT } from '@/lib/i18n'
import { hasUnsavedEvidence, useUnsavedEvidence } from '@/lib/unsaved-evidence'
import { cn } from '@/lib/utils'

export const Route = createFileRoute('/forensics')({
  component: Forensics,
  validateSearch: (search: Record<string, unknown>) => ({ incident: typeof search.incident === 'string' ? search.incident : undefined }),
})


function malaysiaNow() {
  return new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Kuala_Lumpur', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }).format(new Date()).replace(' ', 'T')
}

function Forensics() {
  const t = useT()
  const u = t.forensicsUx
  const { data } = useScenario()
  const { incident: requested } = Route.useSearch()
  const [selected, setSelected] = useState<string | undefined>(requested)
  const [file, setFile] = useState<File | null>(null)
  const [firstSeen, setFirstSeen] = useState('')
  const [postedAt, setPostedAt] = useState('')
  const [uploading, setUploading] = useState(false)
  const { run, start, cancel } = useAgentRun('/api/agents/forensics/run')
  const client = useQueryClient()
  const unsavedEvidence = useUnsavedEvidence()
  useEffect(() => { if (requested) setSelected(requested) }, [requested])
  useEffect(() => { if (!run.running && run.result) void client.invalidateQueries({ queryKey: ['scenario'] }) }, [run.running, run.result, client])
  if (!data) return <Loading />

  async function analyse(evidence: File) {
    if (hasUnsavedEvidence()) return void toast.error(t.evidenceUx.finishFirst)
    setUploading(true)
    try {
      const form = new FormData()
      form.append('file', evidence)
      if (firstSeen) form.append('first_seen_at', `${firstSeen}+08:00`)
      if (postedAt) form.append('reported_posted_at', `${postedAt}+08:00`)
      const incident = await api<Incident>('/evidence', form)
      setSelected(incident.id)
      await client.invalidateQueries({ queryKey: ['scenario'] })
      await start({ incident_id: incident.id })
      await client.invalidateQueries({ queryKey: ['scenario'] })
    } catch (error) {
      toast.error(error instanceof Error ? error.message : String(error))
    } finally {
      setUploading(false)
    }
  }
  function submit(event: FormEvent) {
    event.preventDefault()
    if (file) void analyse(file)
  }
  const incident = data.incidents.find((i) => i.id === selected) ?? [...data.incidents].reverse()[0]
  const busy = uploading || run.running
  return (
    <>
      <PageTitle icon={stageIcons.detect} title={t.pages.forensics} />
      {!data.compilation ? (
        <EmptyState icon={stageIcons.compile} title={u.compileFirst} action={<Button asChild><Link to="/compile">{u.goCompiler}</Link></Button>} />
      ) : (
        <div className="grid grid-cols-[minmax(0,1fr)] gap-6 xl:grid-cols-[360px_minmax(0,1fr)]">
          <aside className="space-y-6">
            <form onSubmit={submit} className="rounded-lg border bg-card p-5">
              <p className="eyebrow mb-3">{u.submit}</p>
              <label className="flex cursor-pointer flex-col items-center gap-2 rounded-md border-2 border-dashed border-input bg-canvas/60 px-4 py-6 text-center hover:border-ink">
                <EvidenceIcon aria-hidden="true" className="size-6 text-ink" />
                <span className="text-sm text-ink">{file ? file.name : u.dropzone}</span>
                <input type="file" aria-label={t.evidenceUx.file} className="sr-only" accept="image/png,image/jpeg,application/pdf,text/plain" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
              </label>
              <div className="mt-3 flex flex-wrap justify-center gap-2"><EvidenceSamples onFile={setFile} disabled={busy || unsavedEvidence} /></div>
              <div className="mt-4 grid gap-2">
                <Label htmlFor="first-seen" className="text-xs">{t.evidenceUx.firstSeen}</Label>
                <Input id="first-seen" type="datetime-local" value={firstSeen} max={malaysiaNow()} onChange={(e) => setFirstSeen(e.target.value)} />
              </div>
              <div className="mt-4 grid gap-2">
                <Label htmlFor="reported-posted" className="text-xs">{t.evidenceUx.postedAt}</Label>
                <Input id="reported-posted" type="datetime-local" value={postedAt} max={malaysiaNow()} onChange={(e) => setPostedAt(e.target.value)} />
              </div>
              <Button type="submit" className="mt-4 w-full" disabled={!file || busy || unsavedEvidence}><stageIcons.detect aria-hidden="true" /> {busy ? u.analysing : u.analyse}</Button>
            </form>
            {run.running && <Button type="button" variant="outline" onClick={cancel}>{u.cancel}</Button>}
            <StepTimeline run={run} title={u.run} />
            <div className="rounded-lg border bg-card p-5">
              <p className="eyebrow mb-2">{u.reports}</p>
              <ul className="space-y-1">
                {[...data.incidents].reverse().map((i) => (
                  <li key={i.id}><button type="button" disabled={unsavedEvidence && incident?.id !== i.id} onClick={() => setSelected(i.id)} className={cn('flex min-h-10 w-full items-center justify-between rounded px-2 py-2 text-left text-sm hover:bg-muted disabled:opacity-50', incident?.id === i.id && 'bg-muted')}><span className="truncate">{i.evidence[0].filename}</span><span className="font-mono text-xs text-muted-foreground">{i.status}</span></button></li>
                ))}
                {!data.incidents.length && <li className="text-sm text-muted-foreground">{u.noEvidence}</li>}
              </ul>
            </div>
          </aside>
          {incident ? <IncidentView key={incident.id} incident={incident} scenario={data} busy={busy} onRerun={async () => { await start({ incident_id: incident.id }); await client.invalidateQueries({ queryKey: ['scenario'] }) }} /> : <EmptyState title={u.begin} />}
        </div>
      )}
    </>
  )
}

function IncidentView({ incident, scenario, busy, onRerun }: { incident: Incident; scenario: Scenario; busy: boolean; onRerun: () => Promise<void> }) {
  const u = useT().forensicsUx
  const { locale } = useLocale()
  const current = reportIsCurrent(incident)
  const analysedVersion = typeof incident.analysed_view_version === 'number' ? incident.analysed_view_version : incident.view_version
  const sameCompilation = scenario.state?.compilation_id === incident.compilation_id
  const papersCurrent = sameCompilation && scenario.state?.version === analysedVersion
  const reviewable = current && (papersCurrent || !!incident.scope)
  const instances = incident.report?.fusion.instances ?? []
  const supported = instances.filter((candidate) => candidate.level !== 'none' && candidate.form_ids.length > 0)
  // One selected finding drives the evidence outlines, the matched original paper and the highlighted row.
  const [picked, setPicked] = useState<string>()
  const focus = supported.find((candidate) => candidate.instance_id === picked) ?? supported[0]
  const highlight = picked && focus ? focus.spans : incident.report ? leadSpans(incident.report.fusion) : []
  return (
    <section className="space-y-6">
      <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[minmax(0,0.9fr)_minmax(0,1.1fr)]">
        <IncidentEvidence incident={incident} busy={busy} onRerun={onRerun} highlight={reviewable ? highlight : []} />
        <div className="space-y-6">
          {incident.report && !papersCurrent && <div role="status" className="rounded-lg border border-uncertain bg-uncertain-soft p-4 text-sm text-ink">{incident.scope ? u.earlier : sameCompilation ? u.papersChanged : u.earlierCompilation}</div>}
          {incident.report && reviewable ? <Findings incident={incident} scenario={scenario} focusId={focus?.instance_id} onFocus={setPicked} /> : !incident.report || !current ? <div className="rounded-lg border bg-card p-5 text-sm text-muted-foreground">{incident.report ? u.changed : locale === 'ms' ? 'Analisis laporan ini belum selesai.' : 'Analysis has not completed for this report.'}</div> : null}
        </div>
      </div>
      {incident.report && current && papersCurrent && !incident.scope && <ConfirmScope incident={incident} scenario={scenario} />}
      {incident.scope && <div className="flex items-center justify-between rounded-lg border bg-card p-5 text-sm"><span>{u.scopeConfirmed(scopeLabel(incident, scenario))}</span><Button asChild size="sm"><Link to="/recovery" search={{ incident: incident.id }}>{u.planRecovery} <ArrowRight aria-hidden="true" /></Link></Button></div>}
    </section>
  )
}

const chipTone = { agrees: 'bg-ink text-white', partial: 'bg-uncertain-soft text-uncertain', weak: 'bg-muted text-muted-foreground' }

/** One chip per channel; agreeing channels are filled. */
function Chips({ candidate }: { candidate: InstanceCandidate }) {
  const { locale } = useLocale()
  const { channels: c, agreeing } = candidate
  const tone = (name: InstanceCandidate['agreeing'][number], otherwise: keyof typeof chipTone = 'weak') => (agreeing.includes(name) ? 'agrees' : otherwise)
  const chips: [string, keyof typeof chipTone, string?][] = []
  if (c.code) chips.push([locale === 'ms' ? 'Kod' : 'Code', 'agrees'])
  chips.push([`${locale === 'ms' ? 'Perkataan' : 'Wording'} ${Math.round(c.wording)}`, tone('wording'), locale === 'ms' ? `Padanan meliputi ${Math.round(c.coverage * 100)}% teks soalan bercetak` : `The aligned wording covers ${Math.round(c.coverage * 100)}% of the printed stem`])
  if (c.numbers.expected) chips.push([`${locale === 'ms' ? 'Nombor' : 'Numbers'} ${c.numbers.found}/${c.numbers.expected}`, tone('numbers', 'partial'), agreeing.includes('numbers') ? undefined : locale === 'ms' ? 'Bukan semua nombor bercetak dibaca' : 'Not every printed number was read'])
  if (c.equation === 'exact') chips.push([locale === 'ms' ? 'Persamaan' : 'Equation', 'agrees'])
  if (c.semantic_rank !== null) chips.push([`${locale === 'ms' ? 'Semantik' : 'Semantic'} #${c.semantic_rank}`, tone('semantic')])
  return (
    <div className="mt-2 flex flex-wrap gap-2">
      {chips.map(([label, kind, title]) => <span key={label} title={title} className={cn('rounded px-2 py-1 font-mono text-xs', chipTone[kind])}>{label}</span>)}
    </div>
  )
}

function Findings({ incident, scenario, focusId, onFocus }: { incident: Incident; scenario: Scenario; focusId?: string; onFocus: (instanceId: string) => void }) {
  const u = useT().evidenceUx
  const f = useT().forensicsUx
  const { locale } = useLocale()
  const ms = locale === 'ms'
  const report = incident.report!
  const fusion = report.fusion
  const decoded = fusion.papers.filter((p) => p.code)
  const top = fusion.instances.slice(0, 3)
  return (
    <>
      <div className="rounded-lg border bg-card p-5">
        <p className="eyebrow mb-2 flex items-center gap-2"><ReadIcon aria-hidden="true" className="size-3.5" /> {ms ? 'Pengekstrakan' : 'Extraction'}</p>
        <p className="line-clamp-4 font-mono text-xs whitespace-pre-wrap text-ink-soft">{report.extraction.text || f.noText}</p>
        {decoded.length ? decoded.map((p) => (
          <p key={p.form_id} className="mt-3 flex items-center gap-2 rounded-md bg-ink/10 px-3 py-2 text-sm text-ink"><CodeIcon aria-hidden="true" className="size-4" /> {ms ? 'Kod bercetak mengenal pasti' : 'Printed code identifies the'} {paperName(scenario, p.form_id)}, {ms ? 'disimpan di' : 'held at'} {siteOf(scenario, p.storage_site_id)?.name}</p>
        )) : <p className="mt-3 text-xs text-muted-foreground">{ms ? 'Tiada kod bercetak dibaca; pengecaman bergantung pada kandungan soalan.' : 'No printed code decoded; identification relies on the question content.'}</p>}
      </div>
      <div className="rounded-lg border bg-card p-5">
        <div className={cn('rounded-md px-3 py-3', fusion.lead ? 'bg-uncertain-soft text-ink' : 'bg-muted text-ink-soft')}>
          <p className="flex items-center gap-2 text-sm font-semibold"><LeadIcon aria-hidden="true" className="size-4 shrink-0" />{fusion.lead ? `${ms ? 'Petunjuk' : 'Lead'}: ${leadText(fusion.lead, fusion, scenario)}` : `${ms ? 'Tiada keputusan' : 'Abstained'}: ${fusion.abstention_reason}`}</p>
          {fusion.lead_reason && <p className="mt-0.5 text-xs">{fusion.lead_reason}</p>}
          {fusion.other_leads.length > 0 && <p className="mt-1 text-xs font-medium">{ms ? 'Turut menunjukkan' : 'Also shows'}: {fusion.other_leads.map((item) => leadText(item, fusion, scenario)).join('; ')}</p>}
        </div>
        <div className="mt-3"><MatchedPaper incident={incident} scenario={scenario} candidates={fusion.instances} selectedId={focusId} onSelect={onFocus} /></div>
        <ul className="mt-3 space-y-2">
          {top.map((c) => (
            <li key={c.instance_id} className={cn('rounded-md border p-3', c.level === 'instance' && 'border-ink/40 bg-ink/5', c.level === 'family' && 'border-uncertain/50 bg-uncertain-soft/40', c.instance_id === focusId && 'outline-2 outline-offset-1 outline-ink')}>
              <div className="flex items-baseline justify-between gap-2">
                {c.level !== 'none' && c.form_ids.length > 0
                  ? <button type="button" aria-pressed={c.instance_id === focusId} title={c.instance_id === focusId ? u.chosenFinding : u.selectFinding} onClick={() => onFocus(c.instance_id)} className="inline-flex min-h-10 items-center text-left text-sm text-ink underline-offset-4 hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ink">{capital(questionText(c, scenario))}</button>
                  : <span className="text-sm text-ink">{capital(questionText(c, scenario))}</span>}
              </div>
              <Chips candidate={c} />
              {c.spans.length > 0 && (
                <blockquote className="mt-1.5 border-l-2 border-ink/30 pl-2 font-mono text-xs text-ink-soft">
                  {c.spans.slice(0, 4).map((i) => <p key={i} className="truncate">{report.extraction.lines[i]?.text}</p>)}
                  {c.spans.length > 4 && <Ellipsis aria-hidden="true" className="size-3.5" />}
                </blockquote>
              )}
              {c.contradictions.map((x) => <p key={x} className="mt-1 text-xs text-compromise">{x}</p>)}
            </li>
          ))}
          {!top.length && <li className="text-sm text-muted-foreground">{f.noMatch}</li>}
        </ul>
        {fusion.papers.length > 0 && (
          <div className="mt-3 grid gap-3 text-xs sm:grid-cols-2">
            <div>
              <p className="eyebrow mb-1">{f.papers}</p>
              <ul className="space-y-0.5">{fusion.papers.slice(0, 3).map((p) => <li key={p.form_id} className="flex justify-between gap-2"><span className="text-ink">{paperName(scenario, p.form_id)}</span><span className="font-mono text-muted-foreground">{evidenceText(p.questions.length, p.families.length, p.code)}</span></li>)}</ul>
            </div>
            <div>
              <p className="eyebrow mb-1">{f.sites}</p>
              <ul className="space-y-0.5">{fusion.storage_sites.slice(0, 3).map((s) => <li key={s.storage_site_id} className="flex justify-between gap-2"><span className="text-ink">{siteOf(scenario, s.storage_site_id)?.name ?? s.storage_site_id}</span><span className="font-mono text-muted-foreground">{evidenceText(s.questions, s.families, s.code)}</span></li>)}</ul>
            </div>
          </div>
        )}
        <p className="mt-3 text-xs text-muted-foreground">{fusion.score_note}</p>
        {report.semantic.status !== 'completed' && <p className="mt-1 text-xs text-muted-foreground"><Meta>{report.semantic.status === 'skipped' ? (ms ? 'Padanan semantik tidak digunakan' : 'Semantic matching not used') : (ms ? 'Padanan semantik tidak tersedia' : 'Semantic matching unavailable')}{report.semantic.reason}</Meta></p>}
      </div>
      {report.historical && <div className="rounded-lg border bg-card p-5">
        <p className="eyebrow mb-2">{ms ? 'Kertas terdahulu' : 'Historical papers'}</p>
        <p className="text-xs text-muted-foreground">{report.historical.complete ? ms ? `${report.historical.searched_forms} kertas terdahulu dicari.` : `${report.historical.searched_forms} historical papers searched.` : ms ? 'Carian terdahulu tidak lengkap: arkib melebihi had carian.' : 'Historical search incomplete: the archive exceeds the search limit.'} {ms ? 'Padanan yang mungkin tidak mengesahkan pendedahan semasa atau asal kebocoran.' : 'Possible matches do not confirm current exposure or the leak’s origin.'}</p>
        {report.historical.matches.length > 0 && <ul className="mt-3 space-y-2">{report.historical.matches.map((match) => <li key={match.form_id} className="rounded-md border p-3 text-xs">
          <p className="text-muted-foreground">{evidenceText(match.instance_ids.length, match.family_ids.length, match.code)}</p>
          <a href={`/api/forms/${encodeURIComponent(match.form_id)}/paper`} target="_blank" rel="noreferrer" className="text-ink underline">{ms ? 'Buka kertas terdahulu' : 'Open historical paper'}</a>
          {match.current_content_matches.length > 0 && <p className="mt-1 text-uncertain">{ms ? 'Kandungan kertas terdahulu ini juga terdapat dalam kertas semasa. Semak skop yang sepadan di bawah; pendedahan belum disahkan.' : 'Content on this historical paper also appears in current papers. Review the matching current scopes below; they are not confirmed exposed.'}</p>}
          {match.contradictions.map((text) => <p key={text} className="mt-1 text-compromise">{text}</p>)}
        </li>)}</ul>}
        {report.historical.complete && report.historical.searched_forms > 0 && report.historical.matches.length === 0 && <p className="mt-2 text-xs text-muted-foreground">{ms ? 'Tiada padanan terdahulu yang disokong bukti mencapai ambang.' : 'No evidence-backed historical matches met the thresholds.'}</p>}
      </div>}
    </>
  )
}

function ConfirmScope({ incident, scenario }: { incident: Incident; scenario: Scenario }) {
  const u = useT().forensicsUx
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
      toast.success(u.confirmedToast)
      void navigate({ to: '/recovery', search: { incident: incident.id } })
    } catch (error) {
      toast.error(error instanceof Error ? error.message : String(error))
    }
  }
  if (!options.length) return <div className="rounded-lg border bg-card p-5 text-sm text-muted-foreground">{u.nothingToConfirm}</div>
  return (
    <div className="rounded-lg border-2 border-ink/80 bg-card p-5">
      <div className="mb-2"><p className="eyebrow">{u.decision}</p><p className="font-display text-xl text-ink">{u.whatCompromised}</p></div>
      <label className="mb-4 flex min-h-10 items-center gap-3 text-sm"><input type="checkbox" checked={sat} onChange={(e) => setSat(e.target.checked)} /> {u.alreadySat}</label>
      <div className="space-y-4">
        {groups.map((group) => (
          <div key={group.key}>
            {groups.length > 1 && <p className="mb-2 text-sm font-medium text-ink">{group.title}</p>}
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
              {group.options.map((option) => {
                const preview = previews[option.key]
                return (
                  <button key={option.key} type="button" onClick={() => void confirm(option.scope, option.id)} className="group flex flex-col rounded-md border bg-canvas/60 p-4 text-left transition-colors hover:border-compromise hover:bg-compromise-soft/50">
                    <p className="flex items-center gap-2 text-sm font-semibold text-ink">{(() => { const Icon = scopeIcons[option.scope]; return <Icon aria-hidden="true" className="size-4 shrink-0" /> })()}{option.title}</p>
                    <p className="font-mono text-xs text-muted-foreground">{option.detail}</p>
                    <p className="mt-auto pt-2 text-sm">{typeof preview === 'object' ? <><span className="numeral text-lg text-compromise">{nf.format(preview.affected_candidate_count)}</span> <span className="text-xs text-muted-foreground">{u.candidatesBatches(preview.affected_batch_ids.length)}</span>{preview.related.length > 0 && <span className="block text-xs text-uncertain">{u.uncertainRelated(preview.related.length)}</span>}</> : <span className="text-xs text-muted-foreground">{preview ?? u.tracing}</span>}</p>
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
