import { useQuery } from '@tanstack/react-query'
import { Shuffle } from 'lucide-react'
import { useEffect, useState } from 'react'
import { DocumentSheet, Folio } from '@/components/paper'
import { Question } from '@/components/question'
import { Button } from '@/components/ui/button'
import { api, type Draft, type FamilyEdit, type Preview } from '@/lib/api'

const SAMPLES = 4

/** Live multi-instance preview of the current revision: rendered Question components with KaTeX. */
export function DraftPreview({ draft, edit }: { draft: Draft; edit: FamilyEdit | null }) {
  const version = draft.revisions[draft.revisions.length - 1].version
  const key = edit ? JSON.stringify(edit) : null
  const [settled, setSettled] = useState<string | null>(key)
  const [sample, setSample] = useState(0)
  // Debounce typing; query keys keep older responses from replacing a newer edit.
  useEffect(() => {
    const timer = window.setTimeout(() => setSettled(key), 400)
    return () => window.clearTimeout(timer)
  }, [key])
  const ready = key !== null && settled === key
  const { isFetching, data, error } = useQuery({
    queryKey: ['draft-preview', draft.id, version, settled, sample],
    queryFn: () => api<Preview>(`/drafts/${draft.id}/preview`, { ...JSON.parse(settled!), seed: sample || stableSeed(`${draft.id}:${version}:${settled}`), count: SAMPLES }),
    enabled: ready,
    retry: false,
  })
  return (
    <DocumentSheet as="section" title="Rendered preview"
      folio={data && ready ? <Folio><span>{data.valid} of {data.checked} valid</span><span>{data.distinct_answers} answer{data.distinct_answers === 1 ? '' : 's'}</span></Folio> : undefined}
      actions={<Button variant="outline" size="sm" onClick={() => setSample(Math.floor(Math.random() * (2 ** 31 - 1)) + 1)} disabled={!ready || isFetching}><Shuffle aria-hidden="true" /> Resample preview</Button>}>
      <div className="px-5 py-4">
        {!key && <p className="text-sm text-ink-soft">Complete the parameter ranges to preview.</p>}
        {ready && error && <p role="alert" className="text-sm text-compromise">{error.message}</p>}
        {key && (!ready || isFetching) && <p role="status" className="text-sm text-muted-foreground">Rendering instances</p>}
        {data && ready && !isFetching && (
          <ol className="space-y-3">
            {data.samples.slice(0, SAMPLES).map((item, index) => (
              <li key={item.id} className="border-t pt-3 first:border-t-0 first:pt-0"><Question item={item} number={index + 1} showAnswer compact /></li>
            ))}
          </ol>
        )}
      </div>
    </DocumentSheet>
  )
}

/** The seed ties the automatic preview to the exact revision content, so identical revisions resample identically. */
function stableSeed(key: string) {
  let h = 0
  for (let i = 0; i < key.length; i++) h = (Math.imul(31, h) + key.charCodeAt(i)) | 0
  return h & 0x7fffffff
}
