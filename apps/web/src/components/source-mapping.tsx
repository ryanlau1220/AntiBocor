import { useState } from 'react'
import { Spinner } from '@/components/ui/spinner'
import { Meta } from '@/components/paper'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { mapSourceApiSourcesSourceIdMappingPut, type Retrieval, type SourceChunk } from '@/client'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { api } from '@/lib/api'
import { useLocale } from '@/lib/i18n'

const copy = {
  en: { title: 'Source grounding', close: 'Close mapping', open: 'Map standards', global: 'Source mappings apply across scenarios.', search: 'Search source sections', placeholder: 'Search standards', loading: 'Loading sections…', page: 'page', mappedElsewhere: 'Currently mapped to', moved: '; selecting it moves the mapping.', none: 'No matching sections.', saving: 'Saving…', save: 'Save mapping', checking: 'Checking…', preview: 'Preview retrieval', saveFirst: 'Save changes before previewing.', failed: 'Could not save mapping. Check the selected sections and try again.', saved: 'Mapping saved.', mapped: 'Mapped sections', ranked: 'Ranked sections' },
  ms: { title: 'Sumber rujukan', close: 'Tutup pemetaan', open: 'Petakan standard', global: 'Pemetaan sumber digunakan dalam semua senario.', search: 'Cari bahagian sumber', placeholder: 'Cari standard', loading: 'Memuatkan bahagian…', page: 'halaman', mappedElsewhere: 'Kini dipetakan kepada', moved: '; pemilihan akan memindahkan pemetaan.', none: 'Tiada bahagian yang sepadan.', saving: 'Menyimpan…', save: 'Simpan pemetaan', checking: 'Menyemak…', preview: 'Pratonton carian', saveFirst: 'Simpan perubahan sebelum pratonton.', failed: 'Pemetaan tidak dapat disimpan. Semak bahagian yang dipilih dan cuba lagi.', saved: 'Pemetaan disimpan.', mapped: 'Bahagian dipetakan', ranked: 'Bahagian mengikut kedudukan' },
} as const

export function SourceMapping({ sourceId, objectiveId }: { sourceId: string; objectiveId: string }) {
  const [open, setOpen] = useState(false)
  const t = copy[useLocale().locale]
  return <section aria-label={t.title} className="paper-sheet p-5"><h2 className="font-display text-title-3 font-medium text-ink">{t.title}</h2>
    <Button type="button" variant="outline" size="sm" className="mt-3" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? t.close : t.open}</Button>
    {open && <Mapping key={`${sourceId}:${objectiveId}`} sourceId={sourceId} objectiveId={objectiveId} />}</section>
}

function Mapping({ sourceId, objectiveId }: { sourceId: string; objectiveId: string }) {
  const t = copy[useLocale().locale]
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
    <p className="text-xs text-ink-soft">{t.global}</p>
    <Input type="search" aria-label={t.search} placeholder={t.placeholder} value={search} onChange={(e) => setSearch(e.target.value)} />
    {chunks.isPending && <p className="text-sm text-muted-foreground">{t.loading}</p>}
    {chunks.isError && <p role="alert" className="text-sm text-compromise">{chunks.error.message}</p>}
    <div className="max-h-72 space-y-2 overflow-auto">{visible.map((chunk) => <label key={chunk.chunk_id} className="flex min-h-10 cursor-pointer items-start gap-3 border-b py-2 text-sm">
      <input type="checkbox" className="mt-0.5" checked={selected.includes(chunk.chunk_id)} onChange={(e) => setSelection(e.target.checked ? [...selected, chunk.chunk_id] : selected.filter((id) => id !== chunk.chunk_id))} />
      <span><span className="font-medium text-ink"><Meta>{chunk.code}{chunk.heading}</Meta></span>{chunk.page && <span className="ml-2 text-xs text-muted-foreground">{t.page} {chunk.page}</span>}<span className="line-clamp-2 block text-xs text-ink-soft">{chunk.excerpt}</span>{chunk.objective_id && chunk.objective_id !== objectiveId && <span className="block text-xs text-compromise">{t.mappedElsewhere} {chunk.objective_id}{t.moved}</span>}</span>
    </label>)}{chunks.isSuccess && !visible.length && <p className="text-sm text-muted-foreground">{t.none}</p>}</div>
    <div className="flex flex-wrap gap-2"><Button size="sm" disabled={mapping.isPending || selection === null} onClick={() => mapping.mutate()}>{mapping.isPending && <Spinner />}{mapping.isPending ? t.saving : t.save}</Button><Button variant="outline" size="sm" disabled={preview.isPending || selection !== null} onClick={() => preview.mutate()}>{preview.isPending && <Spinner />}{preview.isPending ? t.checking : t.preview}</Button></div>
    {selection !== null && <p className="text-xs text-muted-foreground">{t.saveFirst}</p>}
    {mapping.isError && <p role="alert" className="text-sm text-compromise">{t.failed}</p>}
    {mapping.isSuccess && <p role="status" className="text-sm text-verified">{t.saved}</p>}
    {preview.isError && <p role="alert" className="text-sm text-compromise">{preview.error.message}</p>}
    {preview.data && <div role="status" className="border-t pt-2 text-sm">{preview.data.abstained ? <p>{preview.data.reason}</p> : <><p>{preview.data.mapped ? t.mapped : t.ranked}</p>{preview.data.reason && <p>{preview.data.reason}</p>}<ul className="mt-2 space-y-2">{preview.data.chunks.map((chunk) => <li key={chunk.chunk_id}><span className="font-medium"><Meta>{chunk.code}{chunk.heading}</Meta></span><p className="text-xs text-ink-soft">{chunk.excerpt}</p></li>)}</ul></>}</div>}
  </div>
}
