import { createFileRoute, Link } from '@tanstack/react-router'
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Check, FileCheck, Fingerprint, LoaderCircle, Network, RotateCcw, ShieldCheck, Sparkles } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { NetworkMap, Containment } from '@/components/network'
import { MatchedPaper } from '@/components/matched-paper'
import { StepTimeline } from '@/components/steps'
import { AssumptionChecklist } from '@/components/assumptions'
import { ReserveOption } from '@/components/reserve-option'
import { api, nf, paperName, totalCandidates, useScenario, type Incident, type Impact, type Plan, type RecoveryOptions, type Scenario } from '@/lib/api'
import { useAgentRun } from '@/lib/agent'
import { scopeOptions } from '@/lib/scope'
import { sampleFile } from '@/lib/samples'
import { missing, unconfirmed, type Assumptions } from '@/lib/assumptions'
import { reservesNeeded } from '@/lib/reserves'
import { cachedReview, reviewRole, type Role, type AgentReview } from '@/lib/incident-agents'
import { useLocale } from '@/lib/i18n'
import { useLocalAi } from '@/lib/local-ai/store'
import { cn } from '@/lib/utils'

export const Route = createFileRoute('/command')({ component: Command })
const stages = ['Prepare', 'Investigate', 'Authorize', 'Recover']
const specialists = [
  { id: 'audit', name: 'Assessment auditor', mission: 'Prioritize assessment integrity and structural comparability.', icon: FileCheck },
  { id: 'forensics', name: 'Forensic investigator', mission: 'Prioritize evidence-backed attribution and uncertainty.', icon: Fingerprint },
  { id: 'impact', name: 'Impact analyst', mission: 'Prioritize candidate exposure and related risks.', icon: Network },
  { id: 'recovery', name: 'Recovery strategist', mission: 'Prioritize eligible reserves and operational constraints.', icon: ShieldCheck },
]
function actionLabel(action:string,ms:boolean) {
  const labels:Record<string,[string,string]>={
    review_flags:['Review structural differences before approval','Semak perbezaan struktur sebelum kelulusan'],
    retain_blueprint:['Retain the approved common blueprint','Kekalkan pelan pentaksiran yang diluluskan'],
    confirm_scope:['Confirm the evidence-backed scope','Sahkan skop berasaskan bukti'],
    inspect_limits:['Review attribution limits','Semak batas atribusi'],
    contain_scope:['Restrict changes to the confirmed exposure','Hadkan perubahan kepada pendedahan disahkan'],
    review_related:['Investigate related uncertain exposure','Siasat pendedahan berkaitan yang belum pasti'],
    review_reserve:['Review eligible independent reserve','Semak kertas simpanan bebas yang layak'],
    confirm_logistics:['Confirm physical availability and delivery','Sahkan ketersediaan fizikal dan penghantaran'],
  }
  return labels[action]?.[ms?1:0] ?? action
}
function Command() {
  const { data } = useScenario()
  if (!data) return <p className="p-8">Loading examination workspace…</p>
  return <Journey key={data.scenario.id} scenario={data} />
}
function Journey({ scenario }: { scenario: Scenario }) {
  const client = useQueryClient()
  const { locale } = useLocale()
  const tr = (en: string, ms: string) => locale === 'ms' ? ms : en
  const ai = useLocalAi()
  const { run, start, reset } = useAgentRun('/api/agents/forensics/run')
  const [matchedId,setMatchedId] = useState<string>()
  const [caseId, setCaseId] = useState(() => scenario.incidents.filter(i => i.compilation_id === scenario.compilation?.id).at(-1)?.id)
  const [preview, setPreview] = useState<Impact>()
  const [options, setOptions] = useState<RecoveryOptions>()
  const [busy, setBusy] = useState('')
  const [error, setError] = useState('')
  const [assumptions, setAssumptions] = useState<Assumptions>(unconfirmed)
  const [reviews, setReviews] = useState<Record<string, AgentReview>>({})
  const [reviewing, setReviewing] = useState('')
  const [reviewError, setReviewError] = useState('')
  const reviewAbort = useRef<AbortController | null>(null)
  useEffect(() => () => reviewAbort.current?.abort(), [])
  const incident = scenario.incidents.find(i => i.id === caseId)
  const plans = scenario.recovery_plans.filter(p => p.incident_id === incident?.id).sort((a, b) => a.created_at.localeCompare(b.created_at))
  const applied = plans.find(p => p.applied)
  const plan = applied ?? plans.at(-1)
  const reserveOption = options?.options.find(o => o.kind === 'reserve')
  const deployments = scenario.deployments.filter(d => d.compilation_id === scenario.compilation?.id)
  const changed = deployments.filter(d => d.original_form_id !== d.active_form_id)
  const onlyAffectedChanged = !!applied && changed.length === applied.assignments.length && applied.assignments.every(a => changed.some(d => d.batch_id === a.batch_id))
  const impact = incident?.impact ?? preview
  const total = totalCandidates(scenario)
  const ready = scenario.compilation?.mode === 'isolated' && scenario.scenario.preset === 'quick'
  const report = incident?.report
  const scope = incident && report?.fusion.lead && !report.fusion.contradictions.length
    ? scopeOptions(incident, scenario).flatMap(g => g.options).find(o => o.scope === report.fusion.lead?.type && o.id === report.fusion.lead?.id)
    : undefined
  const stage = applied ? 3 : incident?.scope ? 2 : caseId ? 1 : 0
  const refresh = async () => {
    const fresh = await api<Scenario>('/scenario')
    client.setQueryData(['scenario'], fresh)
    if (fresh.scenario.id !== scenario.scenario.id) throw new Error('The active scenario changed. Return to the command desk.')
    return fresh
  }
  async function task(name: string, fn: () => Promise<void>) {
    if (busy) return
    setBusy(name); setError('')
    try { await fn() } catch (e) { setError(e instanceof Error ? e.message : String(e)) } finally { setBusy('') }
  }
  async function analyse(id: string) {
    reset()
    await start({ incident_id: id })
    const fresh = await refresh()
    const examined = fresh.incidents.find(i => i.id === id)
    if (!examined?.report) throw new Error('Analysis did not produce a report. Open the forensic workspace to retry.')
    const lead = examined.report.fusion.lead
    if (!lead || examined.report.fusion.contradictions.length) throw new Error('Evidence needs manual review. No scope has been assumed.')
    if (!scopeOptions(examined, fresh).flatMap(g => g.options).some(o => o.scope === lead.type && o.id === lead.id)) throw new Error('The lead requires manual review.')
  }
  async function begin() {
    await task('Preparing isolated papers', async () => {
      if (!ready) await api('/compile', { mode: 'isolated' })
      const current = await refresh()
      if (current.compilation?.mode !== 'isolated') throw new Error('Isolated papers are not in use.')
      setBusy('Investigating submitted evidence')
      const file = await sampleFile('/api/demo-evidence/cropped-question')
      const form = new FormData(); form.append('file', file)
      const created = await api<Incident>('/evidence', form)
      setCaseId(created.id); setPreview(undefined); setReviews({}); setAssumptions(unconfirmed)
      await analyse(created.id)
    })
  }
  async function restart() {
    await task('Restarting demonstration', async () => {
      await api('/reset', {})
      setCaseId(undefined); setMatchedId(undefined); setPreview(undefined); setOptions(undefined); setReviews({}); setAssumptions(unconfirmed); reset()
      await refresh()
    })
  }
  async function authorizeScope() {
    if (!incident || !scope) return
    await task('Checking independent reserves', async () => {
      const confirmed = await api<Incident>(`/incidents/${incident.id}/confirm`, { scope: scope.scope, target_id: scope.id, sitting_status: 'not_yet_sat' })
      setPreview(confirmed.impact ?? undefined); await refresh()
      const eligible = await api<Plan>(`/incidents/${incident.id}/plan`, {})
      const ids = eligible.eligible_reserve_ids ?? []
      const needed = reservesNeeded(eligible)
      if (eligible.status === 'reserve_selection_required' && needed >= 1 && ids.length >= needed) await api<Plan>(`/incidents/${incident.id}/plan`, { reserve_ids: ids.slice(0, needed) })
      await refresh()
    })
  }
  const incidentId = incident?.id
  const scoped = !!incident?.scope
  const awaitingPreview = !!incident && !incident.scope && !incident.impact && !preview && !!scope
  useEffect(() => {
    if (!awaitingPreview || !incidentId || !scope) return
    api<Impact>(`/incidents/${incidentId}/impact-preview`, { scope: scope.scope, target_id: scope.id }).then(setPreview, e => setError(e instanceof Error ? e.message : String(e)))
  }, [awaitingPreview, incidentId, scope?.scope, scope?.id])
  useEffect(() => {
    if (!incidentId || !scoped || applied) { setOptions(undefined); return }
    let active = true
    api<RecoveryOptions>(`/incidents/${incidentId}/options`, {}).then(o => { if (active) setOptions(o) }, e => { if (active) setError(e instanceof Error ? e.message : String(e)) })
    return () => { active = false }
  }, [incidentId, scoped, !!applied])
  const roles: Role[] = specialists.map(s => ({ ...s, facts: s.id === 'audit' ? (scenario.compilation ? [
    { id: 'papers', label: 'Independent examination variants', detail: `${scenario.compilation.forms.length} compiled forms under a shared blueprint.` },
    { id: 'fairness', label: 'Structural assessment review', detail: `${scenario.compilation.fairness.flags.length} advisory flags; difficulty is not empirically calibrated.` },
  ] : []) : s.id === 'forensics' ? (report ? [
    { id: 'lead', label: scope?.title ?? 'Evidence requires review', detail: scope?.detail ?? report.fusion.abstention_reason ?? 'Inspect the forensic report.' },
    { id: 'limits', label: 'Attribution limits', detail: `${report.fusion.contradictions.length} contradictions reported. A content match does not identify a person.` },
  ] : []) : s.id === 'impact' ? (impact ? [
    { id: 'affected', label: `${nf.format(impact.affected_candidate_count)} potentially affected`, detail: `${impact.affected_centres.length} centres depend on the selected exposure.` },
    { id: 'related', label: 'Related exposure remains uncertain', detail: `${nf.format(impact.related_candidate_count)} candidates in related exposure; not counted as confirmed.` },
  ] : []) : plan ? [
    { id: 'reserve', label: plan.status === 'reserve_available' ? 'Independent reserve available' : 'Further intervention required', detail: plan.reason },
    { id: 'logistics', label: 'Human authorization required', detail: 'Confirm separate protection, physical copies and delivery before activation.' },
  ] : [] }))
  const reviewContext = JSON.stringify({scenario:scenario.scenario.preset, blueprint:scenario.compilation?.blueprint, mode:scenario.compilation?.mode, scope:impact?.scope_type, affected:impact?.affected_batch_ids, reserve:plan?.status})
  const signature = JSON.stringify(roles.map(r=>[r.id,r.facts]))
  useEffect(() => {
    let active=true
    setReviews({})
    void Promise.all(roles.filter(r=>r.facts.length).map(async r=>[r.id,await cachedReview(r,reviewContext)] as const)).then(items=>{
      if(active) setReviews(Object.fromEntries(items.filter((x): x is readonly [string,AgentReview]=>x[1]!==null)))
    })
    return ()=>{active=false}
  },[signature,reviewContext])
  async function aiReview() {
    if (reviewing || busy) return
    setReviewError('')
    const controller = new AbortController(); reviewAbort.current = controller
    try {
      for (const role of roles.filter(r => r.facts.length)) {
        setReviewing(role.id)
        const review = await reviewRole(role, reviewContext, controller.signal)
        if (!controller.signal.aborted) setReviews(old => ({ ...old, [role.id]: review }))
      }
    } catch (e) { setReviewError(e instanceof Error ? e.message : String(e)) } finally { setReviewing(''); reviewAbort.current = null }
  }
  const blocked = !!busy || !!reviewing || run.running
  return <div className="space-y-6">
    <section className="overflow-hidden border border-rule bg-sheet">
      <div className="grid gap-6 p-6 lg:grid-cols-[1.35fr_1fr] lg:p-9">
        <div className="space-y-4">
          <p className="eyebrow flex items-center gap-2"><span className="size-2 rounded-full bg-verified"/> Examination resilience · Guided simulation</p>
          <h1 className="font-display text-5xl leading-[0.98] tracking-tight lg:text-6xl">{tr('One local leak.','Satu kebocoran setempat.')}<br/> <em className="text-compromise">{tr('Not a national crisis.','Bukan krisis nasional.')}</em></h1>
          <p className="max-w-xl text-ink-soft">{tr("Follow one synthetic incident from independent paper preparation to examiner-authorized recovery. The system traces exposure; people decide what changes.","Ikuti insiden sintetik daripada penyediaan kertas berasingan hingga pemulihan yang disahkan pemeriksa. Sistem mengesan pendedahan; manusia membuat keputusan.")}</p>
          <div className="flex flex-wrap gap-2"><span className="stamp border-verified text-verified">{tr("Human-owned assessment","Pentaksiran milik pemeriksa")}</span><span className="stamp border-rule text-ink-soft">{tr("Synthetic data only","Data sintetik sahaja")}</span></div>
        </div>
        <div className="relative flex flex-col justify-between border-l-0 border-rule bg-canvas p-5 lg:border-l lg:p-7">
          <p className="eyebrow">{tr("Examination population","Populasi peperiksaan")}</p>
          <div><p className="numeral text-6xl text-ink">{nf.format(total)}</p><p className="text-sm text-ink-soft">{scenario.network.batches.length} distribution batches · {scenario.network.batches.reduce((n,b) => n+b.centres.length,0)} centres</p></div>
          <p className="text-sm text-ink-soft">{caseId ? 'Incident in progress. Reloading resumes from the saved state.' : 'One click prepares isolated papers, loads the sample leak and traces its exposure.'}</p>
        </div>
      </div>
      <ol className="grid grid-cols-2 border-t md:grid-cols-4">{stages.map((s,i)=><li key={s} className={cn('flex items-center gap-3 border-r px-5 py-4 text-sm', i===stage?'bg-ink text-sheet':i<stage?'bg-verified-soft text-verified':'text-ink-soft')}><span className="font-mono text-xs">{i<stage?<Check className="size-4"/>:`0${i+1}`}</span>{locale==='ms'?['Sedia','Siasat','Sahkan','Pulih'][i]:s}</li>)}</ol>
    </section>
    {scenario.scenario.preset !== 'quick' ? <p className="border bg-card p-5">Select the Quick demonstration scenario in the header. Other scenarios remain available in the full workspaces.</p> : <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div><p className="eyebrow">{tr("Distribution atlas","Atlas pengedaran")}</p><h2 className="font-display text-2xl">{applied?'Reserve assigned':impact?'Exposure traced':'Examination readiness'}</h2></div>
        <div className="flex flex-wrap gap-2">
          {!caseId && <Button size="lg" disabled={blocked} onClick={()=>void begin()}>{tr("Start incident simulation","Mulakan simulasi insiden")} <ArrowRight/></Button>}
          {incident && !report && <Button size="lg" disabled={blocked} onClick={()=>void task('Investigating submitted evidence',()=>analyse(incident.id))}>{tr("Resume investigation","Sambung siasatan")} <ArrowRight/></Button>}
          {(caseId || ready) && <Button variant="outline" disabled={blocked} onClick={()=>void restart()}><RotateCcw/> {tr("Restart demonstration","Mulakan semula demonstrasi")}</Button>}
        </div>
      </div>
      <NetworkMap scenario={scenario} impact={applied?null:impact} />
      {busy && <div role="status" className="flex items-center gap-3 border border-uncertain bg-uncertain-soft p-4 text-sm"><LoaderCircle className="size-5 animate-spin"/>{busy}…</div>}
      {error && <div role="alert" className="border border-compromise bg-compromise-soft p-4 text-sm">{error} {caseId && <Link to="/forensics" search={{incident:caseId}} className="underline">Open evidence workspace</Link>}</div>}
      {run.steps.length>0 && <details open={run.running}><summary className="cursor-pointer text-sm text-ink-soft">Live forensic execution</summary><StepTimeline run={run} title="Evidence processing"/></details>}
      {incident && <section className="grid gap-4 lg:grid-cols-2">
        <div className="border bg-sheet p-4"><p className="eyebrow">{tr("Submitted evidence \u00b7 synthetic","Bukti diserahkan · sintetik")}</p><img className="mt-3 max-h-[340px] w-full object-contain" alt="Sample leaked examination question" src={`/api/incidents/${incident.id}/evidence/${incident.evidence[0].sha256}`}/></div>
        {report && <MatchedPaper incident={incident} scenario={scenario} candidates={report.fusion.instances} selectedId={matchedId} onSelect={setMatchedId}/>}
      </section>}
      <section className="space-y-3">
        <div className="flex flex-wrap items-end justify-between gap-3"><div><p className="eyebrow">{tr("Specialist workstream","Aliran kerja pakar")}</p><h2 className="font-display text-2xl">{tr("Evidence-led decision support","Sokongan keputusan berasaskan bukti")}</h2><p className="text-sm text-ink-soft">{tr("Verified service findings appear first. Optional browser AI independently prioritizes the findings for each role.","Dapatan yang disahkan dipaparkan dahulu. AI pelayar menilai bukti dan mencadangkan tindakan bagi setiap peranan.")}</p></div>
          <div className="flex flex-wrap gap-2">
            {ai.status==='ready' || ai.status==='cancelled' ? <Button variant="outline" disabled={blocked||!roles.some(r=>r.facts.length)} onClick={()=>void aiReview()}><Sparkles/> Run specialist AI review</Button> : <Link to="/studio" search={{objective:undefined}} className="text-sm underline">{tr("Prepare browser AI (optional)","Sediakan AI pelayar (pilihan)")}</Link>}
            {reviewing && <Button variant="outline" onClick={()=>reviewAbort.current?.abort()}>{tr("Cancel review","Batal semakan")}</Button>}
          </div>
        </div>
        {reviewError && <p className="text-sm text-uncertain">{reviewError} — verified findings remain available.</p>}
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">{roles.map((role,i)=>{
          const Icon=specialists[i].icon; const review=reviews[role.id]; const facts=role.facts
          const ordered=review?[...facts].sort((a,b)=>Number(b.id===review.focus)-Number(a.id===review.focus)):facts
          return <article key={role.id} className={cn('rise border bg-sheet p-4',facts.length?'border-verified/40':'border-rule')} style={{animationDelay:`${i*70}ms`}}>
            <div className="flex items-center justify-between"><Icon className="size-6 text-verified"/><span className="font-mono text-[10px] uppercase text-ink-soft">{reviewing===role.id?'AI reviewing':review?.source==='cached-ai'?'Cached AI':review?.source==='test-fixture'?'Test fixture':review?'Browser AI':facts.length?'Service findings':'Awaiting evidence'}</span></div>
            <h3 className="mt-3 font-display text-xl">{locale==='ms'?['Juruaudit pentaksiran','Penyiasat forensik','Penganalisis impak','Pakar strategi pemulihan'][i]:role.name}</h3>
            {ordered.length?ordered.map(f=><div key={f.id} className={cn('mt-3 border-t pt-2',review?.focus===f.id&&'border-verified')}><p className="text-sm font-semibold">{f.label}</p><p className="mt-1 text-xs text-ink-soft">{f.detail}</p>{review?.focus===f.id&&<p className="mt-1 text-xs text-verified">{tr('AI-prioritized finding','Dapatan keutamaan AI')}</p>}</div>):<p className="mt-3 text-sm text-ink-soft">{role.mission}</p>}
          {review && <div className="mt-4 border-t border-verified/40 bg-verified-soft p-3"><p className="eyebrow">{tr('Specialist recommendation','Cadangan pakar')}</p><p className="mt-1 text-sm font-semibold">{actionLabel(review.action,locale==='ms')}</p><p className="mt-1 text-xs text-ink-soft">{tr('Supporting evidence','Bukti sokongan')}: {review.supporting.map(id=>facts.find(f=>f.id===id)?.label).filter(Boolean).join(' · ')}</p></div>}
          </article>
        })}</div>
      </section>
      {impact && <section className="grid gap-6 border bg-sheet p-6 lg:grid-cols-2">
        <div><p className="eyebrow">{applied?'Historical incident impact':incident?.scope?'Confirmed scope':'Proposed scope'}</p><h2 className="mt-2 font-display text-3xl">Limit disruption.<br/><em className="text-verified">Preserve continuity.</em></h2><div className="mt-5 grid grid-cols-2 gap-4"><div><p className="numeral text-4xl text-compromise">{nf.format(impact.affected_candidate_count)}</p><p className="text-xs text-ink-soft">{tr("Potentially affected","Berpotensi terjejas")}</p></div><div><p className="numeral text-4xl text-verified">{nf.format(impact.total_candidate_count-impact.affected_candidate_count)}</p><p className="text-xs text-ink-soft">{tr("Outside selected scope","Di luar skop dipilih")}</p></div></div></div>
        <div><Containment impact={impact}/><p className="mt-3 text-xs text-ink-soft">Synthetic dependency comparison, not a real-world resit estimate. Related exposure is separate.</p></div>
      </section>}
      {incident && !incident.scope && preview && scope && <section className="flex flex-wrap items-center justify-between gap-4 border border-uncertain bg-uncertain-soft p-5"><div><p className="eyebrow">{tr("Examiner decision \u00b7 simulated pre-sitting incident","Keputusan pemeriksa · simulasi sebelum peperiksaan")}</p><h2 className="font-display text-2xl">{scope.title}</h2><p className="text-sm text-ink-soft">{scope.detail} · Confirm the evidence-backed scope before planning.</p></div><Button disabled={blocked} onClick={()=>void authorizeScope()}>{tr("Confirm scope & find reserve","Sahkan skop dan cari simpanan")} <ArrowRight/></Button></section>}
      {plan && !applied && incident?.scope && <section className="border border-verified bg-sheet p-6"><p className="eyebrow">{tr("Recovery strategy","Strategi pemulihan")}</p><h2 className="font-display text-3xl text-verified">{plan.status==='reserve_available'?'Activate an independent reserve':'Manual recovery needed'}</h2><p className="mt-2 text-sm text-ink-soft">{plan.reason}</p>
        {plan.status==='reserve_available'&&reserveOption?<><ReserveOption scenario={scenario} plan={plan} option={reserveOption} reason={options?.recommendation_reason??plan.reason}/><p className="mb-2 text-sm font-semibold">{tr("Confirm operational facts for this simulated recovery","Sahkan fakta operasi untuk simulasi pemulihan ini")}</p><AssumptionChecklist required={plan.required_assumptions} value={assumptions} onChange={setAssumptions}/><Button className="mt-5" size="lg" disabled={blocked||missing(plan.required_assumptions,assumptions).length>0} onClick={()=>void task('Applying authorized reserve',async()=>{await api(`/recovery-plans/${plan.id}/apply`,{assumptions});await refresh()})}><ShieldCheck/> Authorize reserve activation</Button></>:plan.status==='reserve_available'?null:<p className="text-sm">{tr("No independent reserve can be activated.","Tiada kertas simpanan bebas yang boleh diaktifkan.")}</p>}
        <p className="mt-4 text-sm"><Link className="underline" to="/recovery" search={{incident:incident.id}}>{tr("Review other recovery options","Semak pilihan pemulihan lain")}</Link></p>
      </section>}
      {applied && <section className="rise border border-verified bg-verified-soft p-7"><p className="eyebrow">{tr("Recovery authorized \u00b7 assignment updated","Pemulihan diluluskan · tugasan dikemas kini")}</p><h2 className="font-display text-4xl text-verified">{tr("Local incident. Targeted response.","Insiden setempat. Tindakan bersasar.")}</h2><p className="mt-2 text-ink-soft">{tr("Digital assignment changed. Physical delivery has not been performed; it remains an operational responsibility.","Tugasan digital telah ditukar. Penghantaran fizikal belum dilakukan; ia kekal tanggungjawab operasi.")}</p><p className="mt-2 text-sm font-semibold">{onlyAffectedChanged?tr(`${deployments.length-changed.length} of ${deployments.length} batches keep their original paper.`,`${deployments.length-changed.length} daripada ${deployments.length} kumpulan mengekalkan kertas asal.`):tr("Assignments differ beyond the planned batches. Review the incident record.","Tugasan berbeza di luar kumpulan yang dirancang. Semak rekod insiden.")}</p><div className="mt-4 flex flex-wrap gap-2"><Button variant="outline" asChild><Link to="/recovery" search={{incident:incident?.id}}>{tr("View incident record","Lihat rekod insiden")} <ArrowRight/></Link></Button></div></section>}
    </>}
    <div className="flex flex-wrap gap-4 border-t pt-4 text-sm text-ink-soft"><span>{tr("Humans author. AI investigates. Code verifies. Humans authorize.","Manusia menggubal. AI menyiasat. Kod mengesahkan. Manusia meluluskan.")}</span><Link to="/" className="underline">{tr("Full Control Room","Bilik Kawalan penuh")}</Link></div>
  </div>
}
