import { useQuery } from '@tanstack/react-query'
import { CurriculumIcon, FamilyIcon } from '@/components/icons'
import { FileText } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import type { FamilyEntry, FamilyInventory, Objective } from '@/client'
import { DocumentSheet, Folio, Rule, StatusStamp } from '@/components/paper'
import { SampleButton } from '@/components/sample-button'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { api, latestFamilies, useAction, type Scenario, type SourceSummary } from '@/lib/api'
import { useT } from '@/lib/i18n'
import { sampleFile } from '@/lib/samples'
import { cn } from '@/lib/utils'

type LibraryFilters = { q: string; kind: 'all' | 'numeric' | 'multiple_choice' | 'structured'; status: 'all' | 'approved' | 'in_use' | 'exposed' }

/** One curriculum objective: capacity, its learning standards, and its approved families. */
export function ObjectiveCard({ objective, selected, count, onSelect }: { objective: Objective; selected: boolean; count: number; onSelect: () => void }) {
  return (
    <button type="button" onClick={onSelect} aria-pressed={selected}
      className={cn('group relative flex min-h-32 flex-col border-t-2 px-1 pt-4 pb-3 text-left transition-colors hover:border-ink', selected ? 'border-ink' : 'border-rule')}>
      <span className="font-mono text-xs tracking-wide text-ink-soft">{objective.curriculum_ref}</span>
      <span className="mt-2 font-display text-xl leading-tight text-ink">{objective.title.en}</span>
      <span className="mt-0.5 text-xs italic text-ink-soft">{objective.title.ms}</span>
      <span className="mt-auto pt-4 font-mono text-xs text-ink-soft">{count} approved families</span>
    </button>
  )
}

/** Curriculum sources with the import form. */
export function SourcePanel({ scenario }: { scenario: Scenario }) {
  const t = useT()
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
              <span className="text-ink">{source.title}</span> <span className="text-xs text-muted-foreground">{extent(source)}</span>
            </li>
          ))}
        </ul>
        <form onSubmit={submit} className="mt-4 grid gap-3">
          <div className="flex flex-wrap items-center gap-3">
            <Button type="button" variant="outline" size="sm" asChild>
              <label className="cursor-pointer has-[input:focus-visible]:outline-2 has-[input:focus-visible]:outline-offset-2 has-[input:focus-visible]:outline-ring"><CurriculumIcon aria-hidden="true" /> {file ? file.name : 'Choose file'}
                <input aria-label="Source file" type="file" accept=".txt,.pdf,text/plain,application/pdf" onChange={(e) => setFile(e.target.files?.[0] ?? null)} className="sr-only" />
              </label>
            </Button>
            <SampleButton label={t.sample.curriculum} icon={FileText} onClick={async () => { setFile(await sampleFile('/api/sources/sample')); setAttribution(t.sample.curriculumAttribution) }} />
          </div>
          <Input aria-label="Attribution" placeholder="Attribution" required minLength={2} maxLength={200} value={attribution} onChange={(e) => setAttribution(e.target.value)} className="text-sm" />
          <Button type="submit" variant="outline" size="sm" className="justify-self-start" disabled={!file || attribution.trim().length < 2 || importSource.isPending}><CurriculumIcon aria-hidden="true" /> Import text or PDF</Button>
        </form>
        <p className="mt-2 text-xs text-muted-foreground">Import only material you are permitted to use.</p>
      </div>
    </section>
  )
}

function extent(source: SourceSummary) {
  return source.standards > 0 ? `${source.standards} learning standards` : `${source.chunks} sections`
}

/** The searchable family library over GET /api/families: status stamps, stems and . */
export function FamilyLibrary({ objectiveId }: { objectiveId: string }) {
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
      <h2 id="studio-library" className="flex items-center gap-2 px-5 pt-4 pb-3 font-display text-title-3 font-medium text-ink"><FamilyIcon className="size-4" aria-hidden="true" /> Family library</h2>
      <Rule />
      <div className="px-5 py-4">
        <div className="flex flex-wrap items-center gap-2">
          <Input type="search" aria-label="Search families" placeholder="Search stems" value={filters.q}
            onChange={(e) => setFilters((f) => ({ ...f, q: e.target.value }))} className="min-w-40 flex-1 text-sm" />
          <Select value={filters.kind} onValueChange={(value) => setFilters((f) => ({ ...f, kind: value as LibraryFilters['kind'] }))}>
            <SelectTrigger aria-label="Filter by kind" size="sm" className="bg-card"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All kinds</SelectItem>
              <SelectItem value="numeric">Numeric</SelectItem>
              <SelectItem value="multiple_choice">Multiple choice</SelectItem>
              <SelectItem value="structured">Structured</SelectItem>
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
          {capacity && <Folio><span>{capacity.usable} usable</span><span>{capacity.needed_per_paper} per paper</span></Folio>}
        </div>
        {inventory.isError && <p role="alert" className="mt-3 text-sm text-compromise">{inventory.error.message}</p>}
        <ul className="mt-3 divide-y">
          {inventory.isPending && <li className="py-3 text-sm text-muted-foreground">Loading families</li>}
          {families.map((family) => (
            <li key={`${family.family_id}:${family.version}`} className="py-3">
              <button type="button" aria-expanded={openId === family.family_id} onClick={() => setOpenId(openId === family.family_id ? undefined : family.family_id)}
                className="w-full text-left">
                <div className="flex items-center justify-between gap-3">
                  <span className="flex shrink-0 items-center gap-2">
                    <span className="font-mono text-xs text-muted-foreground">{{ numeric: 'numeric', multiple_choice: 'MCQ', structured: 'structured' }[family.kind]}</span>
                    <LibraryStatusStamp status={family.status} />
                  </span>
                </div>
                <p className="mt-1 text-sm leading-snug text-ink">{highlight(family.stem.en)}</p>
              </button>
              {openId === family.family_id && (
                <div className="mt-2 rounded-md bg-muted/50 p-3">
                  <p className="text-xs italic leading-snug text-ink-soft">{family.stem.ms}</p>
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


export function LibraryStatusStamp({ status }: { status: FamilyEntry['status'] }) {
  if (status === 'exposed') return <StatusStamp tone="compromise">exposed</StatusStamp>
  if (status === 'in_use') return <StatusStamp tone="neutral">in use</StatusStamp>
  return <StatusStamp tone="verified">approved</StatusStamp>
}

/** Highlight the {placeholders} in a stem so their positions read at a glance. */
export function highlight(template: string) {
  return template.split(/(\{[a-z][a-z0-9_]*\})/g).map((part, i) => (part.startsWith('{') ? <mark key={i} className="rounded bg-muted px-1 font-mono text-xs text-ink">{part.slice(1, -1)}</mark> : part))
}

/** Latest scenario families for the objective — used to compute objective capacity. */
export function objectiveCount(scenario: Scenario, objectiveId: string) {
  return latestFamilies(scenario).filter((f) => f.objective_id === objectiveId && f.approval_status === 'approved').length
}
