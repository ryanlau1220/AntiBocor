import { createFileRoute, Link } from '@tanstack/react-router'
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { ArrowRight, RotateCcw, ShieldCheck } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Spinner } from '@/components/ui/spinner'
import { StepTimeline } from '@/components/steps'
import { AssumptionChecklist } from '@/components/assumptions'
import { Diagnostic } from '@/components/command/diagnostic'
import { EvidencePair } from '@/components/command/evidence-pair'
import { viewFindings } from '@/components/command/findings'
import { ImpactReveal } from '@/components/command/impact-reveal'
import { IncidentTimeline } from '@/components/command/incident-timeline'
import { NetworkStage } from '@/components/command/network-stage'
import { ReserveOption } from '@/components/command/reserve-option'
import { SpecialistPanel } from '@/components/command/specialist-panel'
import { StagePanel } from '@/components/command/stage-panel'
import { api, totalCandidates, useScenario, type Incident, type Impact, type Plan, type RecoveryOptions, type Scenario } from '@/lib/api'
import { useAgentRun } from '@/lib/agent'
import { scopeOptions } from '@/lib/scope'
import { sampleFile } from '@/lib/samples'
import { missing, unconfirmed, type Assumptions } from '@/lib/assumptions'
import { reservesNeeded } from '@/lib/reserves'
import { appliedRecoveryFacts, auditFacts, forensicsFacts, impactFacts, recoveryFacts } from '@/lib/incident-facts'
import { buildRoles, coordinate, hashInput, reviewInput, reviewRole, reviewSchema, validateReview, type AgentReview } from '@/lib/incident-agents'
import { useT } from '@/lib/i18n'
import { useLocalAi } from '@/lib/local-ai/store'

export const Route = createFileRoute('/command')({ component: Command })
/** An error whose wording this page owns, as opposed to a message from a backend service. */
class Notice extends Error {}
type Busy = 'preparing' | 'investigating' | 'restarting' | 'checking' | 'applying'
function Command() {
  const { data } = useScenario()
  const t = useT().command
  if (!data) return <p className="p-8">{t.loading}…</p>
  return <Journey key={data.scenario.id} scenario={data} />
}
function Journey({ scenario }: { scenario: Scenario }) {
  const client = useQueryClient()
  const t = useT().command
  const ai = useLocalAi()
  const { run, start, reset } = useAgentRun('/api/agents/forensics/run')
  const [matchedId,setMatchedId] = useState<string>()
  const [caseId, setCaseId] = useState(() => scenario.incidents.filter(i => i.compilation_id === scenario.compilation?.id).at(-1)?.id)
  const [preview, setPreview] = useState<Impact>()
  const [options, setOptions] = useState<RecoveryOptions>()
  const [busy, setBusy] = useState<Busy | ''>('')
  const [error, setError] = useState<Error>()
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
  const ready = scenario.compilation?.mode === 'isolated' && scenario.scenario.preset === 'quick'
  const report = incident?.report
  const failure = (e: unknown) => e instanceof Error ? e : new Error(String(e))
  const scope = incident && report?.fusion.lead && !report.fusion.contradictions.length
    ? scopeOptions(incident, scenario).flatMap(g => g.options).find(o => o.scope === report.fusion.lead?.type && o.id === report.fusion.lead?.id)
    : undefined
  const stage = applied ? 3 : incident?.scope ? 2 : caseId ? 1 : 0
  const refresh = async () => {
    const fresh = await api<Scenario>('/scenario')
    client.setQueryData(['scenario'], fresh)
    if (fresh.scenario.id !== scenario.scenario.id) throw new Notice(t.errors.scenarioChanged)
    return fresh
  }
  async function task(name: Busy, fn: () => Promise<void>) {
    if (busy) return
    setBusy(name); setError(undefined)
    try { await fn() } catch (e) { setError(failure(e)) } finally { setBusy('') }
  }
  async function analyse(id: string) {
    reset()
    await start({ incident_id: id })
    const fresh = await refresh()
    const examined = fresh.incidents.find(i => i.id === id)
    if (!examined?.report) throw new Notice(t.errors.noReport)
    const lead = examined.report.fusion.lead
    if (!lead || examined.report.fusion.contradictions.length) throw new Notice(t.errors.manualReview)
    if (!scopeOptions(examined, fresh).flatMap(g => g.options).some(o => o.scope === lead.type && o.id === lead.id)) throw new Notice(t.errors.leadManual)
  }
  async function begin() {
    await task('preparing', async () => {
      if (!ready) await api('/compile', { mode: 'isolated' })
      const current = await refresh()
      if (current.compilation?.mode !== 'isolated') throw new Notice(t.errors.notIsolated)
      setBusy('investigating')
      const file = await sampleFile('/api/demo-evidence/cropped-question')
      const form = new FormData(); form.append('file', file)
      const created = await api<Incident>('/evidence', form)
      setCaseId(created.id); setPreview(undefined); setReviews({}); setAssumptions(unconfirmed)
      await analyse(created.id)
    })
  }
  async function restart() {
    await task('restarting', async () => {
      await api('/reset', {})
      setCaseId(undefined); setMatchedId(undefined); setPreview(undefined); setOptions(undefined); setReviews({}); setAssumptions(unconfirmed); reset()
      await refresh()
    })
  }
  async function prepareRecovery(id: string) {
    const eligible = await api<Plan>(`/incidents/${id}/plan`, {})
    const ids = eligible.eligible_reserve_ids ?? []
    const needed = reservesNeeded(eligible)
    if (eligible.status === 'reserve_selection_required' && needed >= 1 && ids.length >= needed) await api<Plan>(`/incidents/${id}/plan`, { reserve_ids: ids.slice(0, needed) })
    await refresh()
  }
  async function authorizeScope() {
    if (!incident || !scope) return
    await task('checking', async () => {
      const confirmed = await api<Incident>(`/incidents/${incident.id}/confirm`, { scope: scope.scope, target_id: scope.id, sitting_status: 'not_yet_sat' })
      setPreview(confirmed.impact ?? undefined); await refresh()
      await prepareRecovery(incident.id)
    })
  }
  const incidentId = incident?.id
  const scoped = !!incident?.scope
  const awaitingPreview = !!incident && !incident.scope && !incident.impact && !preview && !!scope
  useEffect(() => {
    if (!awaitingPreview || !incidentId || !scope) return
    api<Impact>(`/incidents/${incidentId}/impact-preview`, { scope: scope.scope, target_id: scope.id }).then(setPreview, e => setError(failure(e)))
  }, [awaitingPreview, incidentId, scope?.scope, scope?.id])
  useEffect(() => {
    if (!incidentId || !scoped || applied) { setOptions(undefined); return }
    let active = true
    api<RecoveryOptions>(`/incidents/${incidentId}/options`, {}).then(o => { if (active) setOptions(o) }, e => { if (active) setError(failure(e)) })
    return () => { active = false }
  }, [incidentId, scoped, !!applied])
  const roles = buildRoles({
    audit: auditFacts(scenario.compilation),
    forensics: forensicsFacts(report, scope),
    impact: impactFacts(impact),
    recovery: applied ? appliedRecoveryFacts(applied) : recoveryFacts(options),
  })
  useEffect(() => { Object.assign(window, { incidentAgents: { roles, reviewInput, reviewSchema, validateReview, hashInput } }) })
  const signature = JSON.stringify(roles.map(r => [r.id, r.facts]))
  useEffect(() => {
    let active = true
    setReviews({})
    void coordinate(roles).then(found => { if (active) setReviews(found) })
    return () => { active = false }
  }, [signature])
  async function aiReview() {
    if (reviewing || busy) return
    setReviewError('')
    const controller = new AbortController(); reviewAbort.current = controller
    try {
      for (const role of roles.filter(r => r.facts.length)) {
        setReviewing(role.id)
        const review = await reviewRole(role, controller.signal)
        if (!controller.signal.aborted) setReviews(old => ({ ...old, [role.id]: review }))
      }
    } catch (e) { setReviewError(e instanceof Error ? e.message : String(e)) } finally { setReviewing(''); reviewAbort.current = null }
  }
  const views = viewFindings(t, { compilation: scenario.compilation, report, lead: scope, impact, options, applied })
  const blocked = !!busy || !!reviewing || run.running
  const awaitingDecision = !!incident && !incident.scope && !!preview && !!scope
  const needsRecovery = !!incident?.scope && (!plan || plan.status === 'reserve_selection_required')
  const authorizing = !!plan && !applied && !!incident?.scope && !needsRecovery
  const kept = applied ? { kept: deployments.length - changed.length, total: deployments.length, planned: onlyAffectedChanged } : undefined
  return <div className="space-y-6">
    {scenario.scenario.preset !== 'quick' ? <p className="border bg-card p-5">{t.quickOnly}</p> : <>
      <div className="grid gap-6 xl:grid-cols-[minmax(0,23rem)_minmax(0,1fr)]">
        <aside className="space-y-4">
          <div className="space-y-2">
            <p className="eyebrow">{t.eyebrow}</p>
            <h1 className="font-display text-3xl leading-[1] tracking-tight">{t.headline}<br /><em className="text-compromise">{t.headlineEm}</em></h1>
            {!caseId && <p className="hidden text-sm text-ink-soft md:block">{t.statement}</p>}
            <div className="flex flex-wrap gap-2">{!caseId && <span className="stamp border-verified text-verified">{t.humanOwned}</span>}<span className="stamp border-rule text-ink-soft">{t.synthetic}</span></div>
          </div>
          <IncidentTimeline stage={stage} />
          {!caseId && <StagePanel title={t.panel.idleTitle} line={<>{t.panel.idleLine}<br /><span className="font-mono text-xs">{t.scale(totalCandidates(scenario), scenario.network.batches.length, scenario.network.batches.reduce((n, b) => n + b.centres.length, 0))}</span></>}>
            <Button size="lg" className="w-full" disabled={blocked} onClick={() => void begin()}>{t.actions.start} <ArrowRight /></Button>
          </StagePanel>}
          {incident && !incident.scope && !awaitingDecision && !authorizing && !applied && <StagePanel title={t.panel.tracingTitle} line={report ? t.panel.tracingLine : t.panel.resumeLine}>
            {!report && <Button size="lg" className="w-full" disabled={blocked} onClick={() => void task('investigating', () => analyse(incident.id))}>{t.actions.resume} <ArrowRight /></Button>}
          </StagePanel>}
          {awaitingDecision && <StagePanel tone="uncertain" eyebrow={t.panel.decisionEyebrow} title={t.scopeTitles[scope.scope]} line={<>{scope.detail} · {t.panel.decisionLine}</>}>
            <Button size="lg" className="w-full" disabled={blocked} onClick={() => void authorizeScope()}>{t.actions.confirm} <ArrowRight /></Button>
          </StagePanel>}
          {incident && needsRecovery && <StagePanel title={t.panel.tracingTitle} line={t.panel.resumeLine}>
            <Button size="lg" className="w-full" disabled={blocked} onClick={() => void task('checking', () => prepareRecovery(incident.id))}>{t.actions.resume} <ArrowRight /></Button>
          </StagePanel>}
          {authorizing && <StagePanel eyebrow={t.panel.recoveryEyebrow} title={plan.status === 'reserve_available' ? t.panel.activate : t.panel.manual}>
            {plan.status === 'reserve_available' && reserveOption ? <>
              <p className="text-sm font-semibold">{t.panel.confirmFacts}</p>
              <AssumptionChecklist required={plan.required_assumptions} value={assumptions} onChange={setAssumptions} />
              <Button size="lg" className="w-full" disabled={blocked || missing(plan.required_assumptions, assumptions).length > 0} onClick={() => void task('applying', async () => { await api(`/recovery-plans/${plan.id}/apply`, { assumptions }); await refresh() })}><ShieldCheck /> {t.actions.authorize}</Button>
            </> : plan.status !== 'reserve_available' && <p className="text-sm">{t.panel.noReserve}</p>}
            <p className="text-sm"><Link className="underline" to="/recovery" search={{ incident: incident.id }}>{t.actions.otherOptions}</Link></p>
          </StagePanel>}
          {applied && <StagePanel tone="verified" eyebrow={t.panel.doneEyebrow} title={t.panel.doneTitle} line={t.panel.doneLine}>
            <Button variant="outline" asChild><Link to="/recovery" search={{ incident: incident?.id }}>{t.actions.viewRecord} <ArrowRight /></Link></Button>
          </StagePanel>}
          {busy && <div role="status" className="flex items-center gap-3 border border-uncertain bg-uncertain-soft p-3 text-sm"><Spinner className="size-5" />{t.busy[busy]}…</div>}
          {error && <div role="alert" className="border border-compromise bg-compromise-soft p-3 text-sm">{error instanceof Notice ? error.message : <Diagnostic>{error.message}</Diagnostic>} {caseId && <Link to="/forensics" search={{ incident: caseId }} className="underline">{t.actions.openEvidence}</Link>}</div>}
          {(caseId || ready) && <Button variant="outline" disabled={blocked} onClick={() => void restart()}><RotateCcw /> {t.actions.restart}</Button>}
        </aside>
        <NetworkStage scenario={scenario} impact={impact} applied={!!applied} changed={changed.length} total={deployments.length} />
      </div>
      {run.steps.length > 0 && <details open={run.running}><summary className="cursor-pointer text-sm text-ink-soft">{t.live}</summary><StepTimeline run={run} title={t.processing} /></details>}
      {incident && <EvidencePair incident={incident} scenario={scenario} selectedId={matchedId} onSelect={setMatchedId} />}
      <SpecialistPanel roles={roles} reviews={reviews} views={views} reviewing={reviewing} aiReady={ai.status === 'ready' || ai.status === 'cancelled'} blocked={blocked} reviewError={reviewError} onReview={() => void aiReview()} onCancel={() => reviewAbort.current?.abort()} />
      {authorizing && <section className="border bg-sheet p-6">{reserveOption ? <ReserveOption scenario={scenario} plan={plan} option={reserveOption} reason={options?.recommendation_reason ?? plan.reason} /> : <Diagnostic>{plan.reason}</Diagnostic>}</section>}
      {impact && <ImpactReveal impact={impact} stage={stage} kept={kept} />}
    </>}
    <div className="flex flex-wrap gap-4 border-t pt-4 text-sm text-ink-soft"><span>{t.footer}</span><Link to="/" className="underline">{t.controlRoom}</Link></div>
  </div>
}
