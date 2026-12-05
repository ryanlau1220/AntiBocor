import { useQueryClient } from '@tanstack/react-query'
import { useBlocker } from '@tanstack/react-router'
import { toast } from 'sonner'
import { Check } from 'lucide-react'
import { EvidenceIcon } from '@/components/icons'
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import type { EvidenceAdded, EvidenceFile, Incident } from '@/client'
import { EvidenceViewer } from '@/components/evidence-viewer'
import { Meta, StatusStamp } from '@/components/paper'
import { EvidenceSamples } from '@/components/sample-button'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { api } from '@/lib/api'
import { useLocale, useT } from '@/lib/i18n'
import { formatMyt } from '@/lib/time'
import { setUnsavedEvidence } from '@/lib/unsaved-evidence'
import { cn } from '@/lib/utils'

/** A report is usable only for exactly the evidence and corrections it analysed. */
export function reportIsCurrent(incident: Incident) {
  if (!incident.report || incident.evidence.some((file) => file.analysis_status === 'pending')) return false
  const basis = incident.report.basis ?? []
  const completed = incident.evidence.filter((file) => file.analysis_status === 'completed')
  return basis.length === completed.length && completed.every((file, i) => basis[i]?.sha256 === file.sha256 && basis[i]?.revision === (file.revisions.at(-1)?.number ?? null))
}

/** Where the evidence sits against the sitting windows, in words and a stamp. */
export function TimingStamp({ incident }: { incident: Pick<Incident, 'timing'> }) {
  const u = useT().evidenceUx
  const { position, basis } = incident.timing
  if (position === 'undetermined') return <StatusStamp tone="uncertain">{u.undetermined}</StatusStamp>
  return <StatusStamp tone={position === 'before_sitting' ? 'neutral' : 'compromise'}>{u.timing(basis === 'submitted' ? 'submitted' : 'seen', position)}</StatusStamp>
}

/** `highlight` lists the extraction lines to outline on the evidence, so the evidence follows the finding the examiner is reading. */
export function IncidentEvidence({ incident, busy, onRerun, highlight }: { incident: Incident; busy: boolean; onRerun: () => Promise<void>; highlight: number[] }) {
  const t = useT()
  const u = t.evidenceUx
  const { locale } = useLocale()
  const dateTime = (value: string | null) => (value ? formatMyt(value, locale) : u.unknown)
  const rerun = useRef<HTMLButtonElement>(null)
  const [dirty, setDirty] = useState(false)
  const markDirty = useCallback((value: boolean) => { setDirty(value); setUnsavedEvidence(value) }, [])
  useBlocker({ disabled: !dirty, enableBeforeUnload: false, shouldBlockFn: () => { toast.error(u.finishFirst); return true } })
  useEffect(() => {
    if (!dirty) return
    const warn = (event: BeforeUnloadEvent) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])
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
  const pageCount = Math.max(1, ...(evidence.extraction?.passes ?? []).map((pass) => pass.page + 1))
  const lines = report && reportIsCurrent(incident) && used && (derived || !chosen)
    ? highlight.map((i) => report.extraction.lines[i]).filter((line) => line?.box && (line.file ?? 0) === fileIndex && line.page === page) : []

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
  function select(sha: string) { if (dirty) return void toast.error(u.finishFirst); setSelected(sha); setPage(0); setShowOriginal(false); setPageError(false); setRevisionOpen(false) }
  function changePage(next: number) { setPage(next); setShowOriginal(false); setPageError(false) }
  return <div className="space-y-4">
    <section aria-label={u.files} className="paper-sheet overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b p-4"><h2 className="font-display text-title-3 text-ink">{u.files}</h2>
        {open && <Button type="button" variant="outline" size="sm" disabled={dirty} aria-expanded={adding} onClick={() => { setAdding(!adding); setError(null) }}><EvidenceIcon aria-hidden="true" /> {adding ? u.close : u.add}</Button>}
      </div>
      <div className="flex flex-wrap gap-1 border-b p-2" role="group" aria-label={u.select}>
        {incident.evidence.map((entry) => <button key={entry.sha256} type="button" aria-pressed={entry.sha256 === evidence.sha256} onClick={() => select(entry.sha256)} className={cn('min-h-10 max-w-full truncate border px-3 py-2 text-left text-xs hover:bg-muted', entry.sha256 === evidence.sha256 ? 'border-ink bg-muted font-semibold' : 'border-transparent')}><Meta>{entry.filename}{u.status[entry.analysis_status]}</Meta></button>)}
      </div>
      {adding && <form onSubmit={addEvidence} className="space-y-3 border-b bg-canvas/60 p-4">
        <div className="flex items-center gap-1"><Button type="button" variant="outline" size="sm" asChild><label htmlFor="additional-evidence" className="cursor-pointer">{file ? file.name : u.file}</label></Button><input id="additional-evidence" type="file" className="sr-only" accept="image/png,image/jpeg,application/pdf,text/plain" onChange={(event) => setFile(event.target.files?.[0] ?? null)} /><EvidenceSamples onFile={setFile} disabled={uploading || busy || dirty} /></div>
        <div className="grid gap-2"><Label htmlFor="additional-seen">{u.firstSeen}</Label><Input id="additional-seen" type="datetime-local" value={firstSeen} onChange={(event) => setFirstSeen(event.target.value)} className="h-10 rounded-sm border bg-background px-3 text-sm" /></div>
        <div className="grid gap-2"><Label htmlFor="additional-posted">{u.postedAt}</Label><Input id="additional-posted" type="datetime-local" value={postedAt} onChange={(event) => setPostedAt(event.target.value)} className="h-10 rounded-sm border bg-background px-3 text-sm" /></div>
        <Button type="submit" size="sm" disabled={!file || uploading || busy || dirty}>{uploading ? u.adding : u.addToIncident}</Button>
      </form>}
      {error && <p role="alert" className="p-3 text-sm text-compromise">{error}</p>}
      {(isImage || isPdf) ? <>
        <EvidenceViewer key={`${evidence.sha256}:${page}`} src={src} alt={u.alt(evidence.filename, derived)} badge={derived ? t.evidence.corrected : t.evidence.original} onImageError={() => setPageError(true)}
          overlays={used && lines.map((line, i) => { const [x0, y0, x1, y1] = line.box!; return <span key={i} aria-hidden className="absolute rounded-sm border-2 border-uncertain bg-uncertain/15" style={{ left: `${(x0 / used.width) * 100}%`, top: `${(y0 / used.height) * 100}%`, width: `${((x1 - x0) / used.width) * 100}%`, height: `${((y1 - y0) / used.height) * 100}%` }} /> })} />
        {pageError && <p role="alert" className="p-3 text-sm text-compromise">{u.pageError}</p>}
        {isPdf && <div className="flex items-center gap-2 border-t p-3"><Button type="button" variant="outline" size="sm" disabled={page === 0} onClick={() => changePage(page - 1)}>{u.previous}</Button><span className="text-xs">{u.pageOf(page + 1, pageCount)}</span><Button type="button" variant="outline" size="sm" disabled={page + 1 >= pageCount || pageError} onClick={() => changePage(page + 1)}>{u.next}</Button></div>}
      </> : <pre className="max-h-[420px] overflow-auto p-4 font-mono text-xs whitespace-pre-wrap text-ink">{evidence.extraction?.text ?? u.pending}</pre>}
      {passes.length > 0 && <ul className="divide-y border-t text-xs">{passes.map((pass) => <li key={`${pass.page}-${pass.name}`} className={cn('flex items-baseline gap-3 px-3 py-2', pass.chosen && 'bg-ink/5')}><span className="w-24 shrink-0 font-mono text-ink"><Meta>{pass.name}{isPdf && `p${page + 1}`}</Meta></span><span className="min-w-0 flex-1 text-muted-foreground">{pass.steps.length ? <Meta>{pass.steps}</Meta> : t.evidence.asReceived}</span><span className="shrink-0 font-mono text-muted-foreground">{u.passLines(pass.lines.length, pass.mean_score.toFixed(2))}</span>{pass.chosen && <Check className="size-3.5 text-verified" aria-label={u.used} />}</li>)}</ul>}
      <div className="space-y-2 border-t p-3 text-xs">
        <p>{u.timesLine(dateTime(evidence.timing.first_seen_at), dateTime(evidence.timing.reported_posted_at), dateTime(evidence.timing.submitted_at))}</p>
        <TimingStamp incident={incident} />
        <div className="flex flex-wrap gap-2">{chosen && <Button type="button" variant="outline" size="sm" onClick={() => setShowOriginal(!showOriginal)}>{showOriginal ? u.showCorrected : u.showOriginal}</Button>}
          <Button asChild variant="outline" size="sm"><a href={original} target="_blank" rel="noreferrer">{u.openOriginal}</a></Button>
          {open && evidence.analysis_status === 'completed' && <Button type="button" variant="outline" size="sm" disabled={busy || uploading} aria-expanded={revisionOpen} onClick={() => { if (revisionOpen && dirty) return void toast.error(u.finishFirst); setRevisionOpen(!revisionOpen) }}>{revisionOpen ? u.closeCorrections : u.correct}</Button>}
          {open && <Button ref={rerun} type="button" size="sm" disabled={busy || uploading || dirty} onClick={() => void onRerun()}>{busy ? u.analysing : u.run}</Button>}
        </div>
        {evidence.failure_reason && <p role="alert" className="text-compromise">{evidence.failure_reason}</p>}
        {evidence.submissions.length > 1 && <p>{u.submissions(evidence.submissions.length)}</p>}
      </div>
      {revisionOpen && <CorrectionEditor key={`${evidence.sha256}:${evidence.revisions.length}`} incidentId={incident.id} evidence={evidence} onDirty={markDirty} onClose={() => setRevisionOpen(false)} onSaved={() => { setRevisionOpen(false); toast.success(u.saved); window.setTimeout(() => rerun.current?.focus(), 0) }} />}
    </section>
  </div>
}

function CorrectionEditor({ incidentId, evidence, onSaved, onDirty, onClose }: { incidentId: string; evidence: EvidenceFile; onSaved: () => void; onDirty: (dirty: boolean) => void; onClose: () => void }) {
  const u = useT().evidenceUx
  const client = useQueryClient()
  const raw = evidence.extraction?.lines ?? []
  const revision = evidence.revisions.at(-1)
  const previous = new Map(revision?.edits.map((edit) => [edit.line, edit.text]) ?? [])
  const [values, setValues] = useState(() => raw.map((line, index) => previous.get(index) ?? line.text))
  const [added, setAdded] = useState(() => revision?.added.join('\n') ?? '')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const dirty = values.some((value, index) => value !== (previous.get(index) ?? raw[index].text)) || added !== (revision?.added.join('\n') ?? '')
  useEffect(() => { onDirty(dirty); return () => onDirty(false) }, [dirty, onDirty])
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
    <h3 className="font-display text-lg">{u.correct}</h3><p className="text-xs text-ink-soft">{u.correctNote}</p>
    <div className="max-h-80 space-y-2 overflow-auto">{raw.map((line, index) => <div key={index} className="grid gap-2"><Label htmlFor={`ocr-line-${index}`}>{u.line(index + 1, line.page || null)}</Label><Textarea id={`ocr-line-${index}`} maxLength={2000} value={values[index]} onChange={(event) => setValues(values.map((value, i) => i === index ? event.target.value : value))} className="min-h-12 bg-card" /></div>)}</div>
    <div className="grid gap-2"><Label htmlFor="ocr-added">{u.additional}</Label><Textarea id="ocr-added" value={added} onChange={(event) => setAdded(event.target.value)} placeholder={u.onePerLine} className="bg-card" /></div>
    {error && <p role="alert" className="text-sm text-compromise">{error}</p>}<Button type="submit" size="sm" disabled={saving}>{saving ? u.saving : u.save}</Button>{dirty && <><Button type="button" size="sm" variant="ghost" className="ml-2" onClick={onClose}>{u.discard}</Button><span role="status" className="ml-2 text-xs text-uncertain">{u.unsaved}</span></>}
  </form>
}
