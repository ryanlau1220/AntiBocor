import { useQuery } from '@tanstack/react-query'
import { FileUp, Library } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import type { FamilyEntry, FamilyInventory, Objective } from '@/client'
import { DocumentSheet, Folio, Rule, StatusStamp } from '@/components/paper'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { api, latestFamilies, useAction, type Scenario, type SourceSummary } from '@/lib/api'
import { cn } from '@/lib/utils'

type LibraryFilters = { q: string; kind: 'all' | 'numeric' | 'multiple_choice'; status: 'all' | 'approved' | 'in_use' | 'exposed' }

/** One curriculum objective: capacity, its learning standards, and its approved families. */
export function ObjectiveCard({ objective, selected, count, papers, onSelect }: { objective: Objective; selected: boolean; count: number; papers: number; onSelect: () => void }) {
  const spare = count - papers
  return (
    <button type="button" onClick={onSelect} aria-pressed={selected}
      className={cn('paper-sheet p-4 text-left transition-all hover:-translate-y-0.5 hover:shadow-md', selected && 'ring-2 ring-ink/30')}>
      <p className="eyebrow">{objective.curriculum_ref}</p>
      <p className="mt-1 font-display text-lg leading-tight text-ink">{objective.title.en}</p>
      <p className="text-xs italic text-muted-foreground">{objective.title.ms}</p>
      <div className="mt-3 flex gap-1" aria-hidden="true">
        {Array.from({ length: Math.max(count, papers) }, (_, i) => (
          <span key={i} className={cn('h-2 flex-1 rounded-full', i < Math.min(count, papers) ? 'bg-ink' : i < count ? 'bg-verified' : 'bg-compromise/30')} />
        ))}
      </div>
      <p className="mt-2 text-xs text-ink-soft">{count} families · {spare >= 0 ? `${spare} spare for recovery` : `${-spare} short of full isolation`}</p>
      {objective.standards.length > 0 && (
        <ul className="mt-2 space-y-0.5 border-t pt-2">
          {objective.standards.slice(0, 4).map((standard) => (
            <li key={`${standard.curriculum}:${standard.code}`} className="font-mono text-[10px] text-ink-soft">
              {standard.curriculum} {standard.code} · {standard.title}
            </li>
          ))}
        </ul>
      )}
    </button>
  )
}

/** Curriculum sources with the import form. */
export function SourcePanel({ scenario }: { scenario: Scenario }) {
  const [file, setFile] = useState<File | null>(null)
  const [attribution, setAttribution] = useState('')
  const importSource = useAction<SourceSummary>((s) => `Imported ${s.title} (${extent(s)})`)
  function submit(event: FormEvent) {
    event.preventDefault()
    if (!file) return
    const form = new FormData()
    form.append('file', file)
    form.append('attribution', attribution.trim())
    importSource.mutate({ path: '/sources/import', body: form })
  }
  return (
    <section aria-labelledby="studio-sources" className="paper-sheet">
      <h2 id="studio-sources" className="px-5 pt-4 pb-3 font-display text-title-3 font-medium text-ink">Curriculum sources</h2>
      <Rule />
      <div className="px-5 py-4">
        <ul className="space-y-2">
          {scenario.sources.map((source) => (
            <li key={source.id} className="text-sm">
              <span className="text-ink">{source.title}</span> <span className="text-xs text-muted-foreground">· {extent(source)}</span>
              <p className="text-xs text-muted-foreground">{source.attribution}</p>
            </li>
          ))}
        </ul>
        <form onSubmit={submit} className="mt-4 flex flex-wrap items-center gap-3">
          <input aria-label="Source file" type="file" accept=".txt,.pdf,text/plain,application/pdf" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="text-xs" />
          <Input aria-label="Attribution" placeholder="Attribution" required minLength={2} maxLength={200} value={attribution} onChange={(e) => setAttribution(e.target.value)} className="h-8 max-w-72 text-xs" />
          <Button type="submit" variant="outline" size="sm" disabled={!file || attribution.trim().length < 2 || importSource.isPending}><FileUp /> Import text or PDF</Button>
        </form>
        <p className="mt-2 text-xs text-muted-foreground">Import only material you are permitted to use.</p>
      </div>
    </section>
  )
}

function extent(source: SourceSummary) {
  return source.standards > 0 ? `${source.standards} learning standards` : `${source.chunks} sections`
}

/** The searchable family library over GET /api/families: status stamps, stems and same-structure siblings. */
export function FamilyLibrary({ objectiveId, scenario }: { objectiveId: string; scenario: Scenario }) {
  const [filters, setFilters] = useState<LibraryFilters>({ q: '', kind: 'all', status: 'all' })
  const [openId, setOpenId] = useState<string>()
  const params = new URLSearchParams({ objective_id: objectiveId })
  if (filters.kind !== 'all') params.set('kind', filters.kind)
  if (filters.status !== 'all') params.set('status', filters.status)
  if (filters.q.trim()) params.set('q', filters.q.trim())
  const inventory = useQuery({
    queryKey: ['families', params.toString()],
    queryFn: () => api<FamilyInventory>(`/families?${params.toString()}`),
  })
  const families = inventory.data?.families ?? []
  const capacity = inventory.data?.capacity.find((c) => c.objective_id === objectiveId)
  return (
    <section aria-labelledby="studio-library" className="paper-sheet">
      <h2 id="studio-library" className="flex items-center gap-2 px-5 pt-4 pb-3 font-display text-title-3 font-medium text-ink"><Library className="size-4" aria-hidden="true" /> Family library</h2>
      <Rule />
      <div className="px-5 py-4">
        <div className="flex flex-wrap items-center gap-2">
          <Input type="search" aria-label="Search families" placeholder="Search stems" value={filters.q}
            onChange={(e) => setFilters((f) => ({ ...f, q: e.target.value }))} className="h-8 max-w-56 text-xs" />
          <Select value={filters.kind} onValueChange={(value) => setFilters((f) => ({ ...f, kind: value as LibraryFilters['kind'] }))}>
            <SelectTrigger aria-label="Filter by kind" size="sm" className="bg-card"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All kinds</SelectItem>
              <SelectItem value="numeric">Numeric</SelectItem>
              <SelectItem value="multiple_choice">Multiple choice</SelectItem>
            </SelectContent>
          </Select>
          <Select value={filters.status} onValueChange={(value) => setFilters((f) => ({ ...f, status: value as LibraryFilters['status'] }))}>
            <SelectTrigger aria-label="Filter by status" size="sm" className="bg-card"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All statuses</SelectItem>
              <SelectItem value="approved">Approved</SelectItem>
              <SelectItem value="in_use">In use</SelectItem>
              <SelectItem value="exposed">Exposed</SelectItem>
            </SelectContent>
          </Select>
          {capacity && <Folio>{capacity.usable} usable · {capacity.needed_per_paper} per paper</Folio>}
        </div>
        {inventory.isError && <p role="alert" className="mt-3 text-sm text-compromise">{inventory.error.message}</p>}
        <ul className="mt-3 divide-y">
          {inventory.isPending && <li className="py-3 text-sm text-muted-foreground">Loading families…</li>}
          {families.map((family) => (
            <li key={`${family.family_id}:${family.version}`} className="py-3">
              <button type="button" aria-expanded={openId === family.family_id} onClick={() => setOpenId(openId === family.family_id ? undefined : family.family_id)}
                className="w-full text-left">
                <div className="flex items-center justify-between gap-3">
                  <span className="min-w-0 truncate font-mono text-[11px] text-ink">{`${family.family_id} v${family.version}`}</span>
                  <span className="flex shrink-0 items-center gap-2">
                    <span className="font-mono text-[10px] text-muted-foreground">{family.kind === 'numeric' ? 'numeric' : 'MCQ'}</span>
                    <LibraryStatusStamp status={family.status} />
                  </span>
                </div>
                <p className="mt-1 text-sm leading-snug text-ink">{highlight(family.stem.en)}</p>
              </button>
              {openId === family.family_id && (
                <div className="mt-2 space-y-1 rounded-md bg-muted/50 p-3">
                  <p className="text-xs italic leading-snug text-ink-soft">{family.stem.ms}</p>
                  <p className="font-mono text-[10.5px] text-muted-foreground">structure {family.structure} · {objectiveTitleOf(scenario, family.objective_id)} · {family.origin}</p>
                  {(family.same_structure_ids.length > 0 || family.sibling_ids.length > 0) && (
                    <p className="font-mono text-[10.5px] text-muted-foreground">
                      {family.same_structure_ids.length > 0 && <>same structure: {family.same_structure_ids.join(', ')}</>}
                      {family.same_structure_ids.length > 0 && family.sibling_ids.length > 0 && ' · '}
                      {family.sibling_ids.length > 0 && <>siblings: {family.sibling_ids.join(', ')}</>}
                    </p>
                  )}
                </div>
              )}
            </li>
          ))}
          {inventory.isSuccess && families.length === 0 && <li className="py-3 text-sm text-muted-foreground">No families match.</li>}
        </ul>
      </div>
    </section>
  )
}

function objectiveTitleOf(scenario: Scenario, id: string) {
  return scenario.objectives.find((o) => o.id === id)?.curriculum_ref ?? id
}

export function LibraryStatusStamp({ status }: { status: FamilyEntry['status'] }) {
  if (status === 'exposed') return <StatusStamp tone="compromise">exposed</StatusStamp>
  if (status === 'in_use') return <StatusStamp tone="neutral">in use</StatusStamp>
  return <StatusStamp tone="verified">approved</StatusStamp>
}

/** Highlight the {placeholders} in a stem so their positions read at a glance. */
export function highlight(template: string) {
  return template.split(/(\{[a-z][a-z0-9_]*\})/g).map((part, i) => (part.startsWith('{') ? <mark key={i} className="rounded bg-muted px-0.5 font-mono text-[0.85em] text-ink">{part.slice(1, -1)}</mark> : part))
}

/** Latest scenario families for the objective — used to compute objective capacity. */
export function objectiveCount(scenario: Scenario, objectiveId: string) {
  return latestFamilies(scenario).filter((f) => f.objective_id === objectiveId && f.approval_status === 'approved').length
}
