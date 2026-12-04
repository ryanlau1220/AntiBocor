import { useMutation } from '@tanstack/react-query'
import { Shuffle } from 'lucide-react'
import { useEffect, useState } from 'react'
import { DocumentSheet, Folio } from '@/components/paper'
import { Question } from '@/components/question'
import { Button } from '@/components/ui/button'
import { api, type Draft, type FamilyEdit, type Preview } from '@/lib/api'

const SAMPLES = 4

/** Live multi-instance preview of the current revision: rendered Question components with KaTeX. */
export function DraftPreview({ draft, edit }: { draft: Draft; edit: FamilyEdit }) {
  const version = draft.revisions[draft.revisions.length - 1].version
  const key = `${draft.id}:${version}:${JSON.stringify(edit)}`
  const [loaded, setLoaded] = useState<string>()
  const { mutate, isPending, data, error } = useMutation({
    mutationFn: (seed: number) => api<Preview>(`/drafts/${draft.id}/preview`, { ...edit, seed, count: SAMPLES }),
  })
  // One automatic sample per revision, so the preview is live after each save and re-check.
  useEffect(() => {
    if (key === loaded || isPending) return
    setLoaded(key)
    mutate(stableSeed(key))
  }, [key, loaded, isPending, mutate])
  const stale = loaded !== undefined && loaded !== key
  return (
    <DocumentSheet as="section" title="Rendered preview"
      folio={data && !stale ? <Folio>{data.valid} of {data.checked} valid · {data.distinct_answers} answer{data.distinct_answers === 1 ? '' : 's'}</Folio> : undefined}
      actions={<Button variant="outline" size="sm" onClick={() => mutate(Math.floor(Math.random() * 2 ** 31))} disabled={isPending}><Shuffle /> Resample preview</Button>}>
      <div className="px-5 py-4">
        {error && <p role="alert" className="text-sm text-compromise">{error.message}</p>}
        {isPending && <p role="status" className="text-sm text-muted-foreground">Rendering instances…</p>}
        {data && !stale && (
          <ol className="space-y-3">
            {data.samples.slice(0, SAMPLES).map((item, index) => (
              <li key={item.id} className="border-t pt-3 first:border-t-0 first:pt-0"><Question item={item} number={index + 1} showAnswer compact /></li>
            ))}
          </ol>
        )}
        {data && stale && <p className="text-sm text-ink-soft">The revision changed since this preview — resampling…</p>}
      </div>
    </DocumentSheet>
  )
}

/** The seed ties the automatic preview to the exact revision content, so identical revisions resample identically. */
function stableSeed(key: string) {
  let h = 0
  for (let i = 0; i < key.length; i++) h = (Math.imul(31, h) + key.charCodeAt(i)) | 0
  return Math.abs(h)
}
