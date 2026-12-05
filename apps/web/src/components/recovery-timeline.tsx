import { ApprovalIcon, EvidenceIcon, LeadIcon, PaperIcon, RecoverIcon, ScopeIcon } from '@/components/icons'
import { Folio, StatusStamp } from '@/components/paper'
import { paperName, scopeLabel, type Deployment, type Incident, type Plan, type Scenario } from '@/lib/api'
import { useLocale, type Locale } from '@/lib/i18n'
import { itemLabel } from '@/lib/scope'
import { formatMyt } from '@/lib/time'

const stampByStatus: Record<Incident['status'], { tone: 'neutral' | 'uncertain' | 'compromise' | 'verified'; text: string }> = {
  uploaded: { tone: 'neutral', text: 'Awaiting analysis' },
  investigating: { tone: 'uncertain', text: 'Under investigation' },
  confirmed: { tone: 'compromise', text: 'Scope confirmed' },
  planned: { tone: 'compromise', text: 'Plan proposed' },
  resolved: { tone: 'verified', text: 'Resolved' },
}
const msStatus: Record<Incident['status'], string> = { uploaded: 'Menunggu analisis', investigating: 'Dalam siasatan', confirmed: 'Skop disahkan', planned: 'Pelan dicadangkan', resolved: 'Selesai' }

/** The incident timeline (REC-07), derived only from recorded timestamps: evidence submission, the forensic
 * report (dated when it was analysed), each recorded decision (scope confirmed, scope expanded), the earliest saved plan and each applied
 * plan, dated by the deployment change it caused. No event is fabricated from local time. */
export function IncidentTimeline({ incident, scenario }: { incident: Incident; scenario: Scenario }) {
  const { locale } = useLocale()
  const events = timelineEvents(incident, scenario, locale)
  if (events.length < 2) return null
  return (
    <section aria-label={locale === 'ms' ? 'Garis masa insiden' : 'Incident timeline'} className="paper-sheet">
      <header className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-2 px-5 pt-4 pb-3">
        <h2 className="font-display text-title-3 font-medium text-ink">{locale === 'ms' ? 'Garis masa insiden' : 'Incident timeline'}</h2>
        <StatusStamp tone={stampByStatus[incident.status].tone} icon={incident.status === 'resolved' ? RecoverIcon : incident.status === 'confirmed' ? ScopeIcon : incident.status === 'planned' ? PaperIcon : undefined}>{locale === 'ms' ? msStatus[incident.status] : stampByStatus[incident.status].text}</StatusStamp>
      </header>
      <hr className="rule-hair" />
      <ol className="grid grid-cols-2 gap-6 p-5 lg:auto-cols-fr lg:grid-flow-col lg:grid-cols-none">
        {events.map((event) => (
          <li key={event.key} className="relative flex flex-col gap-1 border-l border-dashed border-ink-soft/40 pl-4">
            <span aria-hidden="true" className="absolute top-1 -left-[7px] size-3 rounded-full border-[1.5px] border-ink-soft bg-sheet" />
            <p className="flex items-center gap-2 text-sm font-semibold text-ink"><event.icon aria-hidden="true" className="size-3.5 text-muted-foreground" />{event.title}</p>
            <Folio>{formatMyt(event.at, locale)}</Folio>
            {event.detail && <p className="text-xs leading-snug text-ink-soft">{event.detail}</p>}
          </li>
        ))}
      </ol>
    </section>
  )
}

type Event = { key: string; at: string; title: string; detail?: string; icon: typeof EvidenceIcon }

function timelineEvents(incident: Incident, scenario: Scenario, locale: Locale): Event[] {
  const ms = locale === 'ms'
  const events: Event[] = []
  const plans = scenario.recovery_plans.filter((p) => p.incident_id === incident.id)
  events.push({ key: 'submitted', at: incident.timing.submitted_at, title: ms ? 'Bukti diserahkan' : 'Evidence submitted', detail: incident.evidence[0].filename, icon: EvidenceIcon })
  if (incident.report && incident.analysed_at) events.push({ key: 'matched', at: incident.analysed_at, title: ms ? 'Kandungan dipadankan' : 'Content matched', detail: ms ? 'Laporan forensik mengenal pasti kandungan yang terdedah.' : 'The forensic report identified the exposed content.', icon: LeadIcon })
  for (const decision of [...(incident.decisions ?? [])].sort((a, b) => a.at.localeCompare(b.at))) {
    if (decision.action === 'confirmed')
      events.push({ key: `confirmed-${decision.at}`, at: decision.at, title: ms ? 'Skop disahkan' : 'Scope confirmed', detail: `${scopeLabel(incident, scenario)}, ${decision.sitting_status === 'sat' ? (ms ? 'peperiksaan telah diduduki' : 'paper already sat') : (ms ? 'peperiksaan belum diduduki' : 'paper not yet sat')}`, icon: ScopeIcon })
    else if (decision.items?.length)
      events.push({ key: `included-${decision.at}`, at: decision.at, title: ms ? 'Skop diperluas' : 'Scope expanded', detail: decision.items.map((item) => itemLabel(scenario, item)).join(', '), icon: ScopeIcon })
  }
  if (plans.length) {
    const earliest = [...plans].sort((a, b) => a.created_at.localeCompare(b.created_at))[0]
    events.push({ key: `planned-${earliest.id}`, at: earliest.created_at, title: ms ? 'Pelan dicadangkan' : 'Plan proposed', detail: ms ? `${plans.length} pelan pemulihan direkodkan, ${earliest.kind}` : `${plans.length} recovery plan${plans.length > 1 ? 's' : ''} recorded, ${earliest.kind}`, icon: PaperIcon })
  }
  for (const plan of plans.filter((p) => p.applied)) {
    const changes = deploymentChanges(scenario, plan)
    if (changes.length) events.push({ key: `applied-${plan.id}`, at: changes[0].at, title: ms ? 'Pelan dilaksanakan' : 'Plan applied', detail: changes.map((change) => paperName(scenario, change.to)).join(', '), icon: ApprovalIcon })
  }
  return events.sort((a, b) => a.at.localeCompare(b.at))
}

/** The deployment changes one applied plan caused, earliest first. */
function deploymentChanges(scenario: Scenario, plan: Plan) {
  const changes: Array<Deployment['history'][number] & { at: string }> = []
  for (const deployment of scenario.deployments)
    for (const change of deployment.history) if (change.plan_id === plan.id) changes.push(change)
  return changes.sort((a, b) => a.at.localeCompare(b.at))
}


