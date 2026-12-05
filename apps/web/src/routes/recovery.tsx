import { useQueryClient } from '@tanstack/react-query'
import { createFileRoute, Link } from '@tanstack/react-router'
import { ArrowRight, ClipboardCheck, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'
import { AssumptionChecklist } from '@/components/assumptions'
import { CumulativeExposurePanel } from '@/components/cumulative-exposure'
import { DependencyGraph } from '@/components/dependency-graph'
import { RecoveryComparison } from '@/components/recovery-options'
import { ShortageCapacity } from '@/components/shortage-capacity'
import { AssignmentChanges } from '@/components/recovery-preview'
import { IncidentTimeline } from '@/components/recovery-timeline'
import { TimingStamp } from '@/components/incident-evidence'
import { Containment, NetworkMap } from '@/components/network'
import { EmptyState, Loading, PageTitle } from '@/components/page'
import { ApprovalIcon, PaperIcon, RecoverIcon, RefusalIcon, ReplacementIcon, ReserveIcon, ResitIcon, ScopeIcon, UncertainIcon, stageIcons } from '@/components/icons'
import { DocumentSheet, Meta, Rule, StatusStamp } from '@/components/paper'
import { SampleButton } from '@/components/sample-button'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { api, batchOf, nf, paperName, reasonText, scopeLabel, siteOf, useScenario, type Incident, type Plan, type Related, type Scenario } from '@/lib/api'
import { missing, unconfirmed, type Assumptions } from '@/lib/assumptions'
import { mytSitting } from '@/lib/recovery'
import { formatMyt, sampleResit } from '@/lib/time'
import { reservesNeeded, toggleReserve } from '@/lib/reserves'
import { itemLabel } from '@/lib/scope'
import { useLocale, useT } from '@/lib/i18n'
import { cn } from '@/lib/utils'

export const Route = createFileRoute('/recovery')({
  component: Recovery,
  validateSearch: (search: Record<string, unknown>) => ({ incident: typeof search.incident === 'string' ? search.incident : undefined }),
})

function Recovery() {
  const t = useT()
  const { data } = useScenario()
  const { incident: requested } = Route.useSearch()
  const [selected, setSelected] = useState<string | undefined>(requested)
  if (!data) return <Loading />
  const confirmed = data.incidents.filter((i) => i.scope)
  const incident = confirmed.find((i) => i.id === (selected ?? requested)) ?? [...confirmed].reverse()[0]
  return (
    <>
      <PageTitle icon={stageIcons.recover} title={t.pages.recovery} />
      {!incident ? (
        <EmptyState icon={stageIcons.recover} title={t.recoveryUx.none} action={<Button asChild><Link to="/forensics" search={{ incident: undefined }}>{t.recoveryUx.goForensics}</Link></Button>} />
      ) : (
        <>
          {confirmed.length > 1 && (
            <div className="mb-5 flex flex-wrap gap-2">{confirmed.map((i) => <Button key={i.id} size="sm" variant={i.id === incident.id ? 'default' : 'outline'} onClick={() => setSelected(i.id)}><Meta>{i.evidence[0].filename}{i.status}</Meta></Button>)}</div>
          )}
          <IncidentRecovery key={`${incident.id}-${incident.status}-${incident.included?.length ?? 0}`} incident={incident} scenario={data} />
        </>
      )}
    </>
  )
}

function IncidentRecovery({ incident, scenario }: { incident: Incident; scenario: Scenario }) {
  const r = useT().recoveryUx
  const ms = useLocale().locale === 'ms'
  const impact = incident.impact!
  const plans = scenario.recovery_plans.filter((p) => p.incident_id === incident.id)
  const applied = plans.find((p) => p.applied)
  const sat = incident.sitting_status === 'sat'
  return (
    <div className="space-y-6">
      <IncidentTimeline incident={incident} scenario={scenario} />
      <Button asChild size="sm" variant="outline"><a href={`/api/incidents/${incident.id}/report`} download><ClipboardCheck aria-hidden="true" /> {r.download}</a></Button>
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_380px]">
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <span className="stamp border-compromise text-compromise">{scopeLabel(incident, scenario)}</span>
            {incident.included?.map((item) => <span key={`${item.type}:${item.id}`} className="stamp flex items-center gap-1 border-compromise/60 text-compromise"><ScopeIcon aria-hidden="true" className="size-3" />{itemLabel(scenario, item)}</span>)}
            <TimingStamp incident={incident} />
            <span className="text-sm text-ink-soft"><Meta>{sat ? r.sat : r.notSat}{incident.timing.first_seen_at ? r.firstSeen(formatMyt(incident.timing.first_seen_at)) : r.firstSeenUnknown}</Meta></span>
          </div>
          <NetworkMap scenario={scenario} impact={applied ? null : impact} />
        </div>
        <DocumentSheet title={ms ? 'Siapa bergantung pada kandungan terdedah' : 'Who depends on the exposed content'} folio={`${nf.format(impact.affected_candidate_count)} ${ms ? 'daripada' : 'of'} ${nf.format(impact.total_candidate_count)}`} className="p-0">
          <div className="px-5 pb-5 pt-1">
            <Containment impact={impact} />
            <table className="mt-4 w-full text-sm">
              <caption className="sr-only">{ms ? 'Pusat terjejas' : 'Affected centres'}</caption>
              <thead><tr className="text-left text-xs text-muted-foreground"><th className="pb-1 font-normal">{ms ? 'Pusat' : 'Centre'}</th><th className="pb-1 font-normal">{ms ? 'Kumpulan' : 'Batch'}</th><th className="pb-1 text-right font-normal">{ms ? 'Calon' : 'Candidates'}</th></tr></thead>
              <tbody>
                {impact.affected_centres.map((c) => <tr key={c.centre_id} className="border-t"><td className="py-2">{c.name}</td><td className="text-ink-soft">{batchOf(scenario, c.batch_id)?.name}</td><td className="text-right font-mono">{nf.format(c.candidate_count)}</td></tr>)}
                {!impact.affected_centres.length && <tr><td colSpan={3} className="py-2 text-muted-foreground">{ms ? 'Tiada pusat menduduki kertas dengan kandungan ini.' : 'No centre sits a paper with this content.'}</td></tr>}
              </tbody>
            </table>
            {impact.compromised_reserve_ids.length > 0 && <p className="mt-3 text-xs text-compromise">{impact.compromised_reserve_ids.length} {ms ? 'kertas simpanan turut mengandungi kandungan terdedah dan tidak lagi layak.' : 'reserve paper(s) also carry exposed content and are no longer eligible.'}</p>}
          </div>
        </DocumentSheet>
      </div>
      {impact.related.length > 0 && <RelatedExposure incident={incident} scenario={scenario} editable={!applied} />}
      <CumulativeExposurePanel scenario={scenario} />
      <details className="paper-sheet p-5">
        <summary className="min-h-10 cursor-pointer text-sm font-semibold text-ink">{ms ? 'Graf kebergantungan daripada manifes' : 'Dependency graph from the manifest'}</summary>
        <div className="mt-3"><DependencyGraph scenario={scenario} impact={impact} /></div>
      </details>
      {applied ? <Resolution plan={applied} scenario={scenario} /> : sat ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <ResitScope incident={incident} />
          <ReplacementOption incident={incident} scenario={scenario} variant="resit" />
        </div>
      ) : (
        <>
          <RecoveryComparison incident={incident} />
          <div className="grid items-start gap-6 lg:grid-cols-2 xl:grid-cols-3">
            <ReserveOption incident={incident} scenario={scenario} />
            <ReplacementOption incident={incident} scenario={scenario} variant="replacement" />
            <ReplacementOption incident={incident} scenario={scenario} variant="reschedule" />
          </div>
        </>
      )}
    </div>
  )
}

function RelatedExposure({ incident, scenario, editable }: { incident: Incident; scenario: Scenario; editable: boolean }) {
  const ms = useLocale().locale === 'ms'
  const refresh = useRefresh()
  const [busy, setBusy] = useState(false)
  async function include(item: Related) {
    setBusy(true)
    try {
      await api(`/incidents/${incident.id}/include`, { items: [{ type: item.type, id: item.id }] })
      toast.success(ms ? `${itemLabel(scenario, item)} dimasukkan dalam skop disahkan` : `${itemLabel(scenario, item)} included in the confirmed scope`)
      await refresh()
    } catch (error) {
      toast.error(error instanceof Error ? error.message : String(error))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="rounded-lg border border-dashed border-uncertain bg-uncertain-soft/40 p-5">
      <p className="eyebrow mb-2 flex items-center gap-2 text-uncertain"><UncertainIcon aria-hidden="true" className="size-3.5" /> {ms ? 'Pendedahan berkaitan yang belum pasti' : 'Uncertain related exposure'}</p>
      <table className="w-full text-sm">
        <thead><tr className="text-left text-xs text-muted-foreground"><th className="pb-1 font-normal">{ms ? 'Sebab' : 'Reason'}</th><th className="pb-1 font-normal">Item</th><th className="pb-1 font-normal">{ms ? 'Kertas' : 'Papers'}</th><th className="pb-1 text-right font-normal">{ms ? 'Calon' : 'Candidates'}</th>{editable && <th className="pb-1"><span className="sr-only">{ms ? 'Keputusan' : 'Decision'}</span></th>}</tr></thead>
        <tbody>
          {incident.impact!.related.map((item) => (
            <tr key={`${item.type}:${item.id}`} className="border-t border-uncertain/30">
              <td className="py-2 pr-3 text-ink">{ms ? ({ same_evidence: 'Kandungan dalam bukti yang sama', same_family: 'Keluarga soalan yang sama', same_structure: 'Struktur aritmetik yang sama', same_storage_site: 'Lokasi simpanan yang sama' } as Record<Related['reason'], string>)[item.reason] : reasonText[item.reason]}</td>
              <td className="py-2 pr-3 text-ink-soft">{itemLabel(scenario, item)}</td>
              <td className="py-2 pr-3 text-ink-soft">{item.form_ids.map((id) => paperName(scenario, id)).join(', ')}</td>
              <td className="py-2 pr-3 text-right font-mono text-xs text-uncertain">+{nf.format(item.candidate_count)} {ms ? 'calon, tidak dikira' : 'candidates, not counted'}</td>
              {editable && <td className="py-2 text-right"><Button size="sm" variant="outline" className="bg-card" disabled={busy} onClick={() => void include(item)}><ScopeIcon aria-hidden="true" /> {ms ? 'Masukkan dalam skop disahkan' : 'Include in confirmed scope'}</Button></td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

const sharedText: Record<Related['reason'], string> = {
  same_evidence: 'content shown in the evidence', same_family: 'a question family (other numbers)', same_structure: 'an arithmetic structure', same_storage_site: 'a storage site',
}

function useRefresh() {
  const client = useQueryClient()
  return () => client.invalidateQueries({ queryKey: ['scenario'] })
}

function ReserveOption({ incident, scenario }: { incident: Incident; scenario: Scenario }) {
  const ms = useLocale().locale === 'ms'
  const refresh = useRefresh()
  const [check, setCheck] = useState<Plan | null>(null)
  const [affirmed, setAffirmed] = useState<string[]>([])
  const [chosen, setChosen] = useState<Plan | null>(null)
  const [assumptions, setAssumptions] = useState<Assumptions>(unconfirmed)
  const [busy, setBusy] = useState(false)
  async function run<T>(fn: () => Promise<T>) {
    setBusy(true)
    try { return await fn() } catch (error) { toast.error(error instanceof Error ? error.message : String(error)) } finally { setBusy(false) }
  }
  const needed = check ? reservesNeeded(check) : 0
  const choose = (id: string) => {
    const next = toggleReserve(affirmed, id, needed)
    setAffirmed(next)
    setChosen(null)
    setAssumptions(unconfirmed)
    if (next.length === needed) void run(async () => setChosen(await api<Plan>(`/incidents/${incident.id}/plan`, { reserve_ids: next })))
  }
  return (
    <div className="rounded-lg border bg-card p-5">
      <p className="font-display text-xl text-ink">{ms ? 'Aktifkan kertas simpanan bermeterai' : 'Activate a sealed reserve'}</p>
      <p className="mt-1 text-sm text-ink-soft">{ms ? 'Kertas simpanan yang telah dicetak dihantar ke pusat terjejas. Calon lain menduduki kertas masing-masing mengikut jadual.' : 'The preprinted reserve is sent to the affected centres. Everyone else sits their own paper on schedule.'}</p>
      {!check ? (
        <Button className="mt-4" variant="outline" disabled={busy} onClick={() => void run(async () => setCheck(await api<Plan>(`/incidents/${incident.id}/plan`, {})))}>{ms ? 'Semak kertas simpanan yang layak' : 'Check eligible reserves'}</Button>
      ) : check.status === 'reserve_selection_required' ? (
        <div className="mt-4 space-y-2">
          {needed > 1 && <p className="text-sm text-ink-soft">{ms ? `Pendedahan melibatkan ${needed} kertas. Pilih ${needed} kertas simpanan, satu bagi setiap kertas.` : `The exposure reaches ${needed} papers. Choose ${needed} reserves, one for each.`}</p>}
          {(check.eligible_reserve_ids ?? []).map((id) => {
            const form = scenario.active?.forms.find((f) => f.id === id)
            const shared = check?.related.find((r) => r.reserve_ids.includes(id))
            const picked = affirmed.includes(id)
            return (
              <label key={id} className={cn('flex cursor-pointer items-start gap-3 rounded-md border p-3', picked && 'border-uncertain bg-uncertain-soft/50')}>
                <input type={needed === 1 ? 'radio' : 'checkbox'} name="reserve" checked={picked} disabled={busy || (!picked && needed > 1 && affirmed.length >= needed)} onChange={() => choose(id)} className="mt-1 accent-uncertain" />
                <span className="text-sm"><span className="font-semibold">{paperName(scenario, id)}</span>, {ms ? 'disimpan di' : 'held at'} {siteOf(scenario, form?.storage_site_id ?? '')?.name}<br /><span className="text-xs text-muted-foreground">{ms ? 'Tiada soalan atau keluarga yang sama dengan kandungan terdedah.' : 'Shares no question or family with the exposure.'}</span>
                  {shared && <><br /><span className="flex items-center gap-1 text-xs text-uncertain"><UncertainIcon aria-hidden="true" className="size-3.5" /> Shares {sharedText[shared.reason]} with the exposure (uncertain)</span></>}</span>
              </label>
            )
          })}
          {chosen && chosen.status !== 'reserve_available' && <p className="rounded-md bg-compromise-soft p-3 text-sm text-compromise"><RefusalIcon aria-hidden="true" className="mr-1 inline size-4" />{chosen.reason}</p>}
          {chosen?.status === 'reserve_available' && <AssignmentChanges plan={chosen} scenario={scenario} />}
          {chosen?.status === 'reserve_available' && <AssumptionChecklist required={chosen.required_assumptions} value={assumptions} onChange={setAssumptions} />}
          <Button disabled={chosen?.status !== 'reserve_available' || missing(chosen.required_assumptions, assumptions).length > 0 || busy} onClick={() => void run(async () => {
            await api(`/recovery-plans/${chosen!.id}/apply`, { assumptions })
            toast.success(ms ? 'Kertas simpanan diaktifkan untuk pusat terjejas' : 'Reserve activated for the affected centres')
            await refresh()
          })}><ReserveIcon aria-hidden="true" /> {ms ? 'Aktifkan kertas simpanan' : 'Activate reserve'}</Button>
        </div>
      ) : (
        <p className="mt-4 rounded-md bg-compromise-soft p-3 text-sm text-compromise"><RefusalIcon aria-hidden="true" className="mr-1 inline size-4" />{check.reason}</p>
      )}
    </div>
  )
}

function ResitScope({ incident }: { incident: Incident }) {
  const ms = useLocale().locale === 'ms'
  const impact = incident.impact!
  return (
    <div className="rounded-lg border bg-card p-5">
      <p className="eyebrow mb-1">{ms ? 'Telah diduduki' : 'Already sat'}</p>
      <p className="font-display text-xl text-ink">{ms ? 'Skop peperiksaan semula yang disyorkan' : 'Recommended resit scope'}</p>
      <p className="mt-1 text-sm text-ink-soft">{ms ? `Kertas simpanan tidak dapat menghapuskan pendedahan bagi peperiksaan yang telah berlangsung. Pihak berkuasa menentukan peperiksaan semula untuk ${impact.affected_centres.length} pusat dan ${nf.format(impact.affected_candidate_count)} calon yang bergantung pada kandungan terdedah; ${nf.format(impact.total_candidate_count - impact.affected_candidate_count)} calon tidak dikaitkan dengan pendedahan yang disahkan. Pendedahan berkaitan masih mungkin belum pasti.` : `A reserve cannot undo exposure for a sitting that has happened. The authority decides on a resit for the ${impact.affected_centres.length} centre(s) and ${nf.format(impact.affected_candidate_count)} candidates that depend on the exposed content; ${nf.format(impact.total_candidate_count - impact.affected_candidate_count)} candidates are not linked to the confirmed exposure; related exposure may still be uncertain.`}</p>
    </div>
  )
}

const variants = {
  replacement: { title: 'Compile a replacement paper', field: null, preview: 'Compile preview', apply: 'Apply replacement', done: 'Replacement paper assigned' },
  resit: { title: 'Compile a resit paper', field: 'Resit', preview: 'Compile preview', apply: 'Apply resit paper', done: 'Replacement paper assigned' },
  reschedule: { title: 'Reschedule with a fresh paper', field: 'New sitting', preview: 'Preview rescheduled paper', apply: 'Apply reschedule', done: 'Reschedule applied' },
} as const
const variantsMs: Record<keyof typeof variants, { title: string; field: string | null; preview: string; apply: string; done: string }> = {
  replacement: { title: 'Susun kertas gantian', field: null, preview: 'Pratonton susunan', apply: 'Gunakan kertas gantian', done: 'Kertas gantian ditetapkan' },
  resit: { title: 'Susun kertas peperiksaan semula', field: 'Peperiksaan semula', preview: 'Pratonton susunan', apply: 'Gunakan kertas peperiksaan semula', done: 'Kertas peperiksaan semula ditetapkan' },
  reschedule: { title: 'Jadual semula dengan kertas baharu', field: 'Sesi baharu', preview: 'Pratonton kertas yang dijadual semula', apply: 'Gunakan jadual baharu', done: 'Jadual baharu digunakan' },
}

function ReplacementOption({ incident, scenario, variant }: { incident: Incident; scenario: Scenario; variant: keyof typeof variants }) {
  const t = useT()
  const ms = useLocale().locale === 'ms'
  const text = ms ? variantsMs[variant] : variants[variant]
  const sitting = text.field !== null
  const refresh = useRefresh()
  const [plan, setPlan] = useState<Plan | null>(null)
  const [assumptions, setAssumptions] = useState<Assumptions>(unconfirmed)
  const [resitCode, setResitCode] = useState(scenario.compilation?.blueprint.sitting.paper_code ?? '')
  const [resitStart, setResitStart] = useState('')
  const [resitEnd, setResitEnd] = useState('')
  const [busy, setBusy] = useState(false)
  async function run(fn: () => Promise<void>) {
    setBusy(true)
    try { await fn() } catch (error) { toast.error(error instanceof Error ? error.message : String(error)) } finally { setBusy(false) }
  }
  const replacement = plan?.replacement_compilation?.forms[0]
  return (
    <div className="rounded-lg border bg-card p-5">
      <p className="font-display text-xl text-ink">{text.title}</p>
      {!plan && <>
        {sitting && <div className="mt-4 grid gap-3">
          <div><SampleButton label={t.sample.sitting} icon={ResitIcon} disabled={!scenario.compilation} onClick={() => { const resit = sampleResit(scenario.compilation!.blueprint.sitting.ends_at); setResitStart(resit.start); setResitEnd(resit.end) }} /></div>
          <label className="grid gap-2 text-sm">{text.field} {ms ? 'kod kertas' : 'paper code'}<Input value={resitCode} onChange={(e) => setResitCode(e.target.value)} /></label>
          <label className="grid gap-2 text-sm">{text.field} {ms ? 'mula (waktu Malaysia)' : 'start (Malaysia time)'}<Input type="datetime-local" value={resitStart} onChange={(e) => setResitStart(e.target.value)} /></label>
          <label className="grid gap-2 text-sm">{text.field} {ms ? 'tamat (waktu Malaysia)' : 'end (Malaysia time)'}<Input type="datetime-local" value={resitEnd} onChange={(e) => setResitEnd(e.target.value)} /></label>
        </div>}
        <Button className="mt-4" variant="outline" disabled={busy || (sitting && (!resitCode.trim() || !resitStart || !resitEnd))} onClick={() => void run(async () => setPlan(await api<Plan>(`/incidents/${incident.id}/recompile`, sitting ? { sitting: mytSitting(resitCode, resitStart, resitEnd) } : {})))}>{text.preview}</Button>
      </>}
      {plan?.status === 'recompilation_available' && replacement && (
        <div className="mt-4 space-y-3">
          <AssignmentChanges plan={plan} scenario={scenario} />
          <AssumptionChecklist required={plan.required_assumptions} value={assumptions} onChange={setAssumptions} />
          <Button disabled={missing(plan.required_assumptions, assumptions).length > 0 || busy} onClick={() => void run(async () => { await api(`/recovery-plans/${plan.id}/apply`, { assumptions }); toast.success(text.done); await refresh() })}><ApprovalIcon aria-hidden="true" /> {text.apply}</Button>
        </div>
      )}
      {plan && plan.status !== 'recompilation_available' && (
        <div className="mt-4 space-y-2 rounded-md bg-compromise-soft p-3 text-sm text-compromise">
          <p><TriangleAlert aria-hidden="true" className="mr-1 inline size-4" />{plan.shortages?.length ? (ms ? 'Keluarga bebas tidak mencukupi. Campur tangan pihak berkuasa diperlukan sehingga lebih banyak keluarga diluluskan.' : 'Not enough independent families remain. Authority intervention is required until more are approved.') : plan.reason}</p>
          {plan.shortages?.length ? <ShortageCapacity incident={incident} scenario={scenario} shortages={plan.shortages} /> : null}
          {plan.shortages?.length ? <Button size="sm" variant="ghost" className="text-compromise" onClick={() => setPlan(null)}>{ms ? 'Cuba lagi selepas kelulusan' : 'Try again after approval'}</Button> : null}
        </div>
      )}
    </div>
  )
}

const resolved: Record<Plan['kind'], string> = {
  reserve: 'Sealed reserve activated.', resit: 'Resit paper assigned.', replacement: 'Replacement paper assigned.', reschedule: 'Sitting rescheduled; replacement paper assigned.',
}

function Resolution({ plan, scenario }: { plan: Plan; scenario: Scenario }) {
  const r = useT().recoveryUx
  const ms = useLocale().locale === 'ms'
  const resolvedMs: Record<Plan['kind'], string> = { reserve: 'Kertas simpanan bermeterai diaktifkan.', resit: 'Kertas peperiksaan semula ditetapkan.', replacement: 'Kertas gantian ditetapkan.', reschedule: 'Sesi dijadual semula dan kertas gantian ditetapkan.' }
  return (
    <div className="space-y-5">
      <div className="rounded-lg border-2 border-verified/50 bg-verified-soft/40 p-5">
        <p className="eyebrow mb-1 text-verified"><RecoverIcon className="mr-1 inline size-4 align-[-3px]" aria-hidden="true" />{ms ? 'Selesai' : 'Resolved'}: {plan.kind}</p>
        <p className="font-display text-2xl text-ink">{ms ? resolvedMs[plan.kind] : resolved[plan.kind]}</p>
        <p className="mt-2 text-sm text-ink-soft">{ms ? 'Kertas terdahulu dan sejarahnya disimpan. Kertas akan datang mengecualikan pendedahan ini. Pencetakan dan penghantaran kekal tanggungjawab pihak berkuasa.' : "The superseded paper and its history are kept. Future papers exclude this exposure. Printing and delivery remain the authority's responsibility."}</p>
        <Button asChild size="sm" variant="outline" className="mt-4"><Link to="/">{r.seeAtlas} <ArrowRight aria-hidden="true" /></Link></Button>
      </div>
      <ActiveAssignment plan={plan} scenario={scenario} />
    </div>
  )
}

/** REC-03: the original paper versus the paper now active, per affected batch, with the change from the deployment history. */
function ActiveAssignment({ plan, scenario }: { plan: Plan; scenario: Scenario }) {
  const r = useT().recoveryUx
  const ms = useLocale().locale === 'ms'
  return (
    <DocumentSheet title={ms ? 'Penugasan aktif yang dikemas kini' : 'Revised active assignment'} folio={ms ? `${plan.assignments.length} kumpulan terjejas` : `${plan.assignments.length} affected batch${plan.assignments.length > 1 ? 'es' : ''}`}>
      <ol className="grid gap-5 px-5 py-5 md:grid-cols-2">
        {plan.assignments.map((a) => {
          const next = a.reserve_form_id ?? a.replacement_form_id!
          const change = scenario.deployments.find((d) => d.batch_id === a.batch_id)?.history.find((h) => h.plan_id === plan.id && h.to === next)
          return (
            <li key={a.batch_id} className="paper-sheet p-4 text-sm">
              <div className="flex items-center justify-between gap-3">
                <p className="font-display text-lg font-medium text-ink">{batchOf(scenario, a.batch_id)?.name}</p>
                <StatusStamp tone="verified" icon={RecoverIcon}>{ms ? 'Aktif' : 'Active'}</StatusStamp>
              </div>
              <p className="mt-2 font-mono text-xs">
                <span className="text-compromise line-through">{paperName(scenario, a.superseded_form_id)}</span>
                <ReplacementIcon className="mx-1 inline size-3.5" aria-label={ms ? 'digantikan oleh' : 'superseded by'} />
                <span className="text-verified">{paperName(scenario, next)}</span>
              </p>
              {change && <p className="mt-1 font-mono text-xs text-muted-foreground">{r.applied(formatMyt(change.at))}</p>}
              <div className="mt-3 flex gap-2">
                <Button asChild size="sm" variant="outline"><a href={`/api/forms/${next}/paper`} target="_blank" rel="noreferrer"><PaperIcon aria-hidden="true" /> {ms ? 'Kertas baharu' : 'New paper'}</a></Button>
                <Button asChild size="sm" variant="ghost"><a href={`/api/forms/${next}/marking-scheme`} target="_blank" rel="noreferrer">{ms ? 'Skema pemarkahan' : 'Marking scheme'}</a></Button>
              </div>
            </li>
          )
        })}
      </ol>
      <div className="px-5 pb-5">
        <Rule />
        <p className="mt-3 text-xs text-muted-foreground">{ms ? 'Kertas asal dan sejarahnya disimpan sebagai rekod. Setiap susunan akan datang mengecualikan pendedahan yang disahkan.' : 'Original papers are kept with their history for the record. Every future compilation excludes the confirmed exposure.'}</p>
      </div>
    </DocumentSheet>
  )
}
