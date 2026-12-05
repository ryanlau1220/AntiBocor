import { useState } from 'react'
import { Spinner } from '@/components/ui/spinner'
import { Meta } from '@/components/paper'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { mapSourceApiSourcesSourceIdMappingPut, type Retrieval, type SourceChunk } from '@/client'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { api } from '@/lib/api'

export function SourceMapping({ sourceId, objectiveId }: { sourceId: string; objectiveId: string }) {
  const [open, setOpen] = useState(false)
  return <section aria-label="Source grounding" className="paper-sheet p-5"><h2 className="font-display text-title-3 font-medium text-ink">Source grounding</h2>
    <Button type="button" variant="outline" size="sm" className="mt-3" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'Close mapping' : 'Map standards'}</Button>
    {open && <Mapping key={`${sourceId}:${objectiveId}`} sourceId={sourceId} objectiveId={objectiveId} />}</section>
}

function Mapping({ sourceId, objectiveId }: { sourceId: string; objectiveId: string }) {
  const client = useQueryClient()
  const [selection, setSelection] = useState<string[] | null>(null)
  const [search, setSearch] = useState('')
  const chunks = useQuery({ queryKey: ['source-standards', sourceId], queryFn: () => api<SourceChunk[]>(`/sources/${encodeURIComponent(sourceId)}/standards`) })
  const selected = selection ?? chunks.data?.filter((chunk) => chunk.objective_id === objectiveId).map((chunk) => chunk.chunk_id) ?? []
  const preview = useMutation({ mutationFn: () => api<Retrieval>(`/sources/${encodeURIComponent(sourceId)}/retrieval-preview`, { objective_id: objectiveId }) })
  const mapping = useMutation({
    mutationFn: async () => { await mapSourceApiSourcesSourceIdMappingPut({ path: { source_id: sourceId }, body: { objective_id: objectiveId, chunk_ids: selected }, throwOnError: true, baseUrl: window.location.origin }) },
    onSuccess: async () => { await Promise.all([client.invalidateQueries({ queryKey: ['source-standards', sourceId] }), client.invalidateQueries({ queryKey: ['scenario'] })]); setSelection(null); preview.reset() },
  })
  const visible = chunks.data?.filter((chunk) => `${chunk.code ?? ''} ${chunk.heading} ${chunk.excerpt}`.toLocaleLowerCase().includes(search.toLocaleLowerCase())) ?? []
  return <div className="mt-4 space-y-3">
    <p className="text-xs text-ink-soft">Source mappings apply across scenarios.</p>
    <Input type="search" aria-label="Search source sections" placeholder="Search standards" value={search} onChange={(e) => setSearch(e.target.value)} />
    {chunks.isPending && <p className="text-sm text-muted-foreground">Loading sections</p>}
    {chunks.isError && <p role="alert" className="text-sm text-compromise">{chunks.error.message}</p>}
    <div className="max-h-72 space-y-2 overflow-auto">{visible.map((chunk) => <label key={chunk.chunk_id} className="flex min-h-10 cursor-pointer items-start gap-3 border-b py-2 text-sm">
      <input type="checkbox" className="mt-0.5" checked={selected.includes(chunk.chunk_id)} onChange={(e) => setSelection(e.target.checked ? [...selected, chunk.chunk_id] : selected.filter((id) => id !== chunk.chunk_id))} />
      <span><span className="font-medium text-ink"><Meta>{chunk.code}{chunk.heading}</Meta></span>{chunk.page && <span className="ml-2 text-xs text-muted-foreground">page {chunk.page}</span>}<span className="line-clamp-2 block text-xs text-ink-soft">{chunk.excerpt}</span>{chunk.objective_id && chunk.objective_id !== objectiveId && <span className="block text-xs text-compromise">Currently mapped to {chunk.objective_id}; selecting it moves the mapping.</span>}</span>
    </label>)}{chunks.isSuccess && !visible.length && <p className="text-sm text-muted-foreground">No matching sections.</p>}</div>
    <div className="flex flex-wrap gap-2"><Button size="sm" disabled={mapping.isPending || selection === null} onClick={() => mapping.mutate()}>{mapping.isPending && <Spinner />}{mapping.isPending ? 'Saving' : 'Save mapping'}</Button><Button variant="outline" size="sm" disabled={preview.isPending || selection !== null} onClick={() => preview.mutate()}>{preview.isPending && <Spinner />}{preview.isPending ? 'Checking' : 'Preview retrieval'}</Button></div>
    {selection !== null && <p className="text-xs text-muted-foreground">Save changes before previewing.</p>}
    {mapping.isError && <p role="alert" className="text-sm text-compromise">Could not save mapping. Check the selected sections and try again.</p>}
    {mapping.isSuccess && <p role="status" className="text-sm text-verified">Mapping saved.</p>}
    {preview.isError && <p role="alert" className="text-sm text-compromise">{preview.error.message}</p>}
    {preview.data && <div role="status" className="border-t pt-2 text-sm">{preview.data.abstained ? <p>{preview.data.reason}</p> : <><p>{preview.data.mapped ? 'Mapped sections' : 'Ranked sections'}</p>{preview.data.reason && <p>{preview.data.reason}</p>}<ul className="mt-2 space-y-2">{preview.data.chunks.map((chunk) => <li key={chunk.chunk_id}><span className="font-medium"><Meta>{chunk.code}{chunk.heading}</Meta></span><p className="text-xs text-ink-soft">{chunk.excerpt}</p></li>)}</ul></>}</div>}
  </div>
}
