import { useQueryClient } from '@tanstack/react-query'
import { Check, FilePlus2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import type { EvidenceAdded, EvidenceFile, Incident } from '@/client'
import { EvidenceViewer } from '@/components/evidence-viewer'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { api } from '@/lib/api'
import { leadSpans } from '@/lib/scope'
import { useT } from '@/lib/i18n'
import { cn } from '@/lib/utils'

/** A report is usable only for exactly the evidence and corrections it analysed. */
export function reportIsCurrent(incident: Incident) {
  if (!incident.report || incident.evidence.some((file) => file.analysis_status === 'pending')) return false
  const basis = incident.report.basis ?? []
  const completed = incident.evidence.filter((file) => file.analysis_status === 'completed')
  return basis.length === completed.length && completed.every((file, i) => basis[i]?.sha256 === file.sha256 && basis[i]?.revision === (file.revisions.at(-1)?.number ?? null))
}

function dateTime(value: string | null) {
  return value ? new Intl.DateTimeFormat('en-MY', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Asia/Kuala_Lumpur' }).format(new Date(value)) + ' MYT' : 'Unknown'
}

export function IncidentEvidence({ incident, busy, onRerun }: { incident: Incident; busy: boolean; onRerun: () => Promise<void> }) {
  const t = useT()
  const client = useQueryClient()
  const [selected, setSelected] = useState(incident.evidence[0].sha256)
  const [page, setPage] = useState(0)
  const [showOriginal, setShowOriginal] = useState(false)
  const [adding, setAdding] = useState(false)
  const [file, setFile] = useState<File | null>(null)
  const [firstSeen, setFirstSeen] = useState('')
  const [postedAt, setPostedAt] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [uploading, setUploading] = useState(false)
  const [revisionOpen, setRevisionOpen] = useState(false)
  const [pageError, setPageError] = useState(false)
  const evidence = incident.evidence.find((entry) => entry.sha256 === selected) ?? incident.evidence[0]
  const fileIndex = incident.evidence.findIndex((entry) => entry.sha256 === evidence.sha256)
  const open = incident.status === 'uploaded' || incident.status === 'investigating'
  const isImage = evidence.mime_type.startsWith('image/')
  const isPdf = evidence.mime_type === 'application/pdf'
  const passes = (evidence.extraction?.passes ?? []).filter((pass) => pass.page === page)
  const used = passes.find((pass) => pass.chosen)
  const chosen = used?.transform ? used : undefined
  const derived = !!chosen && !showOriginal
  const original = `/api/incidents/${encodeURIComponent(incident.id)}/evidence/${evidence.sha256}`
  const src = derived ? `${original}/derived/${chosen.name}?page=${page}` : isPdf ? `${original}/pages/${page}` : original
  const report = incident.report
  const lines = report && reportIsCurrent(incident) && used && (derived || !chosen)
    ? leadSpans(report.fusion).map((i) => report.extraction.lines[i]).filter((line) => line?.box && (line.file ?? 0) === fileIndex && line.page === page) : []

  async function addEvidence(event: FormEvent) {
    event.preventDefault()
    if (!file) return
    setError(null); setUploading(true)
    try {
      const body = new FormData(); body.append('file', file)
      if (firstSeen) body.append('first_seen_at', `${firstSeen}+08:00`)
      if (postedAt) body.append('reported_posted_at', `${postedAt}+08:00`)
      const result = await api<EvidenceAdded>(`/incidents/${encodeURIComponent(incident.id)}/evidence`, body)
      setSelected(result.sha256); setPage(0); setShowOriginal(false); setPageError(false); setFile(null); setAdding(false)
      await client.invalidateQueries({ queryKey: ['scenario'] })
    } catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)) }
    finally { setUploading(false) }
  }
  function select(sha: string) { setSelected(sha); setPage(0); setShowOriginal(false); setPageError(false); setRevisionOpen(false) }
  function changePage(next: number) { setPage(next); setShowOriginal(false); setPageError(false) }
  return <div className="space-y-4">
    <section aria-label="Evidence files" className="paper-sheet overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b p-4"><h2 className="font-display text-title-3 text-ink">Evidence files</h2>
        {open && <Button type="button" variant="outline" size="sm" aria-expanded={adding} onClick={() => { setAdding(!adding); setError(null) }}><FilePlus2 /> {adding ? 'Close' : 'Add evidence'}</Button>}
      </div>
      <div className="flex flex-wrap gap-1 border-b p-2" role="group" aria-label="Select evidence file">
        {incident.evidence.map((entry) => <button key={entry.sha256} type="button" aria-pressed={entry.sha256 === evidence.sha256} onClick={() => select(entry.sha256)} className={cn('max-w-full truncate border px-3 py-2 text-left text-xs hover:bg-muted', entry.sha256 === evidence.sha256 ? 'border-ink bg-muted font-semibold' : 'border-transparent')}>{entry.filename} · {entry.analysis_status}</button>)}
      </div>
      {adding && <form onSubmit={addEvidence} className="space-y-3 border-b bg-canvas/60 p-4">
        <div className="grid gap-1"><Label htmlFor="additional-evidence">Evidence file</Label><input id="additional-evidence" type="file" required accept="image/png,image/jpeg,application/pdf,text/plain" onChange={(event) => setFile(event.target.files?.[0] ?? null)} className="max-w-full text-sm" /></div>
        <div className="grid gap-1"><Label htmlFor="additional-seen">First seen · Malaysia time</Label><input id="additional-seen" type="datetime-local" value={firstSeen} onChange={(event) => setFirstSeen(event.target.value)} className="h-9 rounded-sm border bg-background px-3 text-sm" /></div>
        <div className="grid gap-1"><Label htmlFor="additional-posted">Reported post time · Malaysia time</Label><input id="additional-posted" type="datetime-local" value={postedAt} onChange={(event) => setPostedAt(event.target.value)} className="h-9 rounded-sm border bg-background px-3 text-sm" /></div>
        <Button type="submit" size="sm" disabled={!file || uploading || busy}>{uploading ? 'Adding…' : 'Add to incident'}</Button>
      </form>}
      {error && <p role="alert" className="p-3 text-sm text-compromise">{error}</p>}
      {(isImage || isPdf) ? <>
        <EvidenceViewer key={`${evidence.sha256}:${page}`} src={src} alt={`Evidence ${evidence.filename}${derived ? ' · corrected copy' : ''}`} badge={derived ? t.evidence.corrected : t.evidence.original} onImageError={() => setPageError(true)}
          overlays={used && lines.map((line, i) => { const [x0, y0, x1, y1] = line.box!; return <span key={i} aria-hidden className="absolute rounded-sm border-2 border-uncertain bg-uncertain/15" style={{ left: `${(x0 / used.width) * 100}%`, top: `${(y0 / used.height) * 100}%`, width: `${((x1 - x0) / used.width) * 100}%`, height: `${((y1 - y0) / used.height) * 100}%` }} /> })} />
        {pageError && <p role="alert" className="p-3 text-sm text-compromise">This page could not be displayed.</p>}
        {isPdf && <div className="flex items-center gap-2 border-t p-3"><Button type="button" variant="outline" size="sm" disabled={page === 0} onClick={() => changePage(page - 1)}>Previous page</Button><span className="text-xs">Page {page + 1}</span><Button type="button" variant="outline" size="sm" disabled={page >= 2 || pageError} onClick={() => changePage(page + 1)}>Next page</Button></div>}
      </> : <pre className="max-h-[420px] overflow-auto p-4 font-mono text-xs whitespace-pre-wrap text-ink">{evidence.extraction?.text ?? 'Analysis pending'}</pre>}
      {passes.length > 0 && <ul className="divide-y border-t text-xs">{passes.map((pass) => <li key={`${pass.page}-${pass.name}`} className={cn('flex items-baseline gap-3 px-3 py-1.5', pass.chosen && 'bg-ink/5')}><span className="w-24 shrink-0 font-mono text-ink">{pass.name}{isPdf ? ` · p${page + 1}` : ''}</span><span className="min-w-0 flex-1 text-muted-foreground">{pass.steps.join(' · ') || 'As received'}</span><span className="shrink-0 font-mono text-muted-foreground">{pass.lines.length} lines · {pass.mean_score.toFixed(2)}</span>{pass.chosen && <Check className="size-3.5 text-verified" aria-label="Used for matching" />}</li>)}</ul>}
      <div className="space-y-2 border-t p-3 text-xs">
        <p className="font-mono break-all text-muted-foreground">{evidence.filename} · sha256 {evidence.sha256.slice(0, 12)}…</p>
        <p>First seen: {dateTime(evidence.timing.first_seen_at)} · Reported post: {dateTime(evidence.timing.reported_posted_at)} · Submitted: {dateTime(evidence.timing.submitted_at)}</p>
        <p className="text-ink-soft">{incident.timing.position === 'undetermined' ? 'Multiple sitting windows · verify timing' : `${incident.timing.basis === 'submitted' ? 'Submitted' : 'Seen'} ${incident.timing.position === 'before_sitting' ? 'before the sitting' : incident.timing.position === 'during_sitting' ? 'during the sitting' : 'after the sitting ended'}`}</p>
        <div className="flex flex-wrap gap-2">{chosen && <Button type="button" variant="outline" size="sm" onClick={() => setShowOriginal(!showOriginal)}>{showOriginal ? 'Show corrected copy' : 'Show original'}</Button>}
          <a href={original} target="_blank" rel="noreferrer" className="inline-flex min-h-8 items-center underline underline-offset-4">Open original</a>
          {open && evidence.analysis_status === 'completed' && <Button type="button" variant="outline" size="sm" aria-expanded={revisionOpen} onClick={() => setRevisionOpen(!revisionOpen)}>{revisionOpen ? 'Close corrections' : 'Correct extraction'}</Button>}
          {open && <Button type="button" size="sm" disabled={busy || uploading} onClick={() => void onRerun()}>{busy ? 'Analysing…' : 'Run analysis'}</Button>}
        </div>
        {evidence.failure_reason && <p role="alert" className="text-compromise">{evidence.failure_reason}</p>}
        {evidence.submissions.length > 1 && <p>{evidence.submissions.length} submissions of the same file</p>}
      </div>
      {revisionOpen && <CorrectionEditor key={`${evidence.sha256}:${evidence.revisions.length}`} incidentId={incident.id} evidence={evidence} onSaved={() => setRevisionOpen(false)} />}
    </section>
  </div>
}

function CorrectionEditor({ incidentId, evidence, onSaved }: { incidentId: string; evidence: EvidenceFile; onSaved: () => void }) {
  const client = useQueryClient()
  const raw = evidence.extraction?.lines ?? []
  const revision = evidence.revisions.at(-1)
  const previous = new Map(revision?.edits.map((edit) => [edit.line, edit.text]) ?? [])
  const [values, setValues] = useState(() => raw.map((line, index) => previous.get(index) ?? line.text))
  const [added, setAdded] = useState(() => revision?.added.join('\n') ?? '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  async function save(event: FormEvent) {
    event.preventDefault(); setSaving(true); setError(null)
    try {
      const edits = values.flatMap((text, line) => text === raw[line].text ? [] : [{ line, text }])
      await api(`/incidents/${encodeURIComponent(incidentId)}/evidence/${evidence.sha256}/revisions`, { edits, added: added.split('\n').filter((line) => line.trim()) })
      await client.invalidateQueries({ queryKey: ['scenario'] }); onSaved()
    } catch (reason) { setError(reason instanceof Error ? reason.message : String(reason)) }
    finally { setSaving(false) }
  }
  return <form onSubmit={save} className="space-y-3 border-t bg-canvas/50 p-4">
    <h3 className="font-display text-lg">Correct extraction</h3><p className="text-xs text-ink-soft">Original evidence and raw extraction are preserved. Run analysis after saving.</p>
    <div className="max-h-80 space-y-2 overflow-auto">{raw.map((line, index) => <div key={index} className="grid gap-1"><Label htmlFor={`ocr-line-${index}`}>Line {index + 1}{line.page ? ` · page ${line.page + 1}` : ''}</Label><Textarea id={`ocr-line-${index}`} maxLength={2000} value={values[index]} onChange={(event) => setValues(values.map((value, i) => i === index ? event.target.value : value))} className="min-h-12 bg-card" /></div>)}</div>
    <div className="grid gap-1"><Label htmlFor="ocr-added">Additional lines</Label><Textarea id="ocr-added" value={added} onChange={(event) => setAdded(event.target.value)} placeholder="One line per entry" className="bg-card" /></div>
    {error && <p role="alert" className="text-sm text-compromise">{error}</p>}<Button type="submit" size="sm" disabled={saving}>{saving ? 'Saving…' : 'Save correction'}</Button>
  </form>
}
