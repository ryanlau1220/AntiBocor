import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import type { InstanceCandidate, SourceMatch } from '@/client'
import { EvidenceViewer } from '@/components/evidence-viewer'
import { api, paperName, questionLabel, type Incident, type Scenario } from '@/lib/api'
import { useT } from '@/lib/i18n'

/** Only the recorded candidate's PDF and the words actually supported by evidence are shown. */
export function MatchedPaper({ incident, scenario, candidates, selectedId, onSelect }: { incident: Incident; scenario: Scenario; candidates: InstanceCandidate[]; selectedId?: string; onSelect: (instanceId: string) => void }) {
  const u = useT().evidenceUx
  const supported = candidates.filter((candidate) => candidate.level !== 'none' && candidate.form_ids.length > 0)
  const candidate = supported.find((item) => item.instance_id === selectedId) ?? supported[0]
  const [selectedForm, setSelectedForm] = useState<string>()
  const form = candidate?.form_ids.includes(selectedForm ?? '') ? selectedForm! : candidate?.form_ids[0]
  const params = new URLSearchParams({ instance_id: candidate?.instance_id ?? '', form_id: form ?? '' })
  const match = useQuery({
    queryKey: ['source-match', incident.id, incident.analysed_at, candidate?.instance_id, form],
    queryFn: () => api<SourceMatch>(`/incidents/${encodeURIComponent(incident.id)}/source-match?${params}`),
    enabled: !!candidate && !!form,
    retry: false,
  })
  if (!candidate || !form) return null
  return <section aria-label={u.matchedTitle} className="overflow-hidden border bg-card">
    <div className="space-y-3 border-b p-4"><h3 className="font-display text-xl">{u.matchedTitle}</h3>
      {supported.length > 1 && <label className="grid gap-1 text-xs">{u.candidateQuestion}<select className="h-9 min-w-0 border border-input bg-background px-2 text-sm" value={candidate.instance_id} onChange={(event) => { onSelect(event.target.value); setSelectedForm(undefined) }}>{supported.map((item) => <option key={item.instance_id} value={item.instance_id}>{questionLabel(scenario, item.instance_id)}</option>)}</select></label>}
      {candidate.form_ids.length > 1 && <label className="grid gap-1 text-xs">{u.paper}<select className="h-9 min-w-0 border border-input bg-background px-2 text-sm" value={form} onChange={(event) => setSelectedForm(event.target.value)}>{candidate.form_ids.map((id) => <option key={id} value={id}>{paperName(scenario, id)}</option>)}</select></label>}
      <p className="text-xs text-ink-soft">{questionLabel(scenario, candidate.instance_id)} · {paperName(scenario, form)}</p>
    </div>
    {match.isPending ? <p role="status" className="p-4 text-sm text-ink-soft">{u.locating}</p> : match.isError ? <p role="alert" className="p-4 text-sm text-compromise">{match.error.message}</p> : match.data && !match.data.located ? <p className="p-4 text-sm text-ink-soft">{u.notLocated}</p> : match.data && match.data.page !== null && match.data.page_width && match.data.page_height ? <>
      <EvidenceViewer key={`${candidate.instance_id}:${form}:${match.data.page}`} src={`/api/incidents/${encodeURIComponent(incident.id)}/source/${encodeURIComponent(form)}/pages/${match.data.page}`} alt={u.matchedAlt(paperName(scenario, form), match.data.page + 1)} badge={u.pageBadge(match.data.page + 1, match.data.page_count)}
        overlays={match.data.words.map((word, i) => { const [x0, y0, x1, y1] = word.box; const width = match.data!.page_width!, height = match.data!.page_height!; return <span key={i} aria-hidden="true" className="absolute border border-verified bg-verified/20" style={{ left: `${x0 / width * 100}%`, top: `${y0 / height * 100}%`, width: `${(x1 - x0) / width * 100}%`, height: `${(y1 - y0) / height * 100}%` }} /> })} />
      <p className="border-t p-3 text-xs text-ink-soft">{u.highlightNote}<span className="sr-only"> {u.highlighted(match.data.words.length)}</span></p>
    </> : null}
  </section>
}
