import { Link } from '@tanstack/react-router'
import { CircleAlert, CircleCheck, LoaderCircle } from 'lucide-react'
import { useEffect } from 'react'
import { StatusStamp } from '@/components/paper'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Progress } from '@/components/ui/progress'
import { useT } from '@/lib/i18n'
import { ARTIFACT, formatGigabytes } from '@/lib/local-ai/artifact'
import { useLocalAi, type LocalAi } from '@/lib/local-ai/store'

const percent = (ai: LocalAi) => (ai.status === 'downloading' && ai.progress !== null ? Math.round(ai.progress * 100) : null)

/** Checks the browser and cache once, without downloading anything. */
function useCheckOnce() {
  const { check } = useLocalAi()
  useEffect(() => { void check() }, [check])
}

/** The compact masthead status. It opens the Studio panel, where the model is prepared. */
export function LocalAiStatus() {
  const t = useT()
  const ai = useLocalAi()
  useCheckOnce()
  const label = ai.status === 'downloading' ? t.ai.status.downloading(percent(ai)) : t.ai.status[ai.status]
  const busy = ai.status === 'downloading' || ai.status === 'loading' || ai.status === 'generating'
  const tone = ai.status === 'ready' ? 'verified' : ai.status === 'failed' ? 'compromise' : 'neutral'
  const icon = ai.status === 'ready' ? CircleCheck : ai.status === 'failed' ? CircleAlert : undefined
  return (
    <Link to="/studio" search={{ objective: undefined }} className="flex min-w-0 items-center gap-2 rounded-sm" data-testid="local-ai-status">
      <span role="status">
        <StatusStamp tone={tone} icon={icon}>
          {busy && <LoaderCircle aria-hidden="true" className="size-3 animate-spin motion-reduce:animate-none" />}
          {label}
        </StatusStamp>
      </span>
      <span aria-hidden="true" className="hidden truncate font-mono text-[11px] text-ink-soft xl:inline">{ARTIFACT.name}</span>
    </Link>
  )
}

const gb = (bytes: number | null) => (bytes === null ? '–' : (bytes / 1e9).toFixed(1))

/** The Studio panel: what will be downloaded, one explicit action, real progress and the way out. */
export function LocalAiPanel() {
  const t = useT()
  const ai = useLocalAi()
  useCheckOnce()
  const p = t.ai.panel
  const working = ai.status === 'downloading' || ai.status === 'loading'
  const known = percent(ai)
  const next = ai.status === 'cached' ? p.prepareCached : ai.status === 'failed' ? p.retry : p.prepare
  const loaded = ai.status === 'ready' || ai.status === 'generating' || ai.status === 'cancelled'
  const metrics = ai.metrics
  return (
    <section aria-labelledby="local-ai-title" className="paper-sheet p-5" data-testid="local-ai-panel">
      <p className="eyebrow">{p.eyebrow}</p>
      <h2 id="local-ai-title" className="font-display text-xl text-ink">{p.title}</h2>
      <p className="mt-1 font-mono text-[11px] text-ink-soft">{p.modelLine(ARTIFACT.name, formatGigabytes(ARTIFACT.downloadBytes))}</p>
      <p aria-live="polite" className="mt-3 text-sm font-medium text-ink">{ai.status === 'downloading' ? t.ai.status.downloading(known) : t.ai.status[ai.status]}</p>
      {ai.status === 'unsupported' && ai.unsupported && <p className="mt-1 text-sm text-ink-soft">{p.unsupported[ai.unsupported]}</p>}
      {ai.error && <Alert variant="destructive" className="mt-3"><AlertDescription>{p.errors[ai.error.code]}</AlertDescription></Alert>}
      {working && (
        <div className="mt-3 space-y-1.5">
          {known !== null
            ? <Progress value={known} aria-label={p.progress} />
            : <p className="text-sm text-ink-soft">{p.unknownTotal}</p>}
          {ai.progressText && <p className="truncate font-mono text-[11px] text-ink-soft">{ai.progressText}</p>}
          <p className="text-xs text-ink-soft">{p.keepWorking}</p>
        </div>
      )}
      {ai.loadMs !== null && loaded && <p className="mt-2 font-mono text-[11px] text-ink-soft">{p.loadTime(Math.round(ai.loadMs / 1000))}</p>}
      {metrics && <p className="mt-1 font-mono text-[11px] text-ink-soft">{p.metrics(metrics.timeToFirstTokenMs, metrics.prefillTokensPerSecond && Math.round(metrics.prefillTokensPerSecond), metrics.decodeTokensPerSecond && Math.round(metrics.decodeTokensPerSecond))}</p>}
      <div className="mt-4 flex flex-wrap gap-2">
        {(ai.status === 'not-downloaded' || ai.status === 'cached' || ai.status === 'failed') && <Button size="lg" onClick={() => void ai.prepare()}>{next}</Button>}
        {(ai.status === 'unchecked' || ai.status === 'unsupported') && <Button variant="outline" onClick={() => void ai.check()}>{p.recheck}</Button>}
        {ai.status === 'generating' && <Button variant="outline" onClick={ai.cancel}>{p.cancel}</Button>}
        {loaded && ai.status !== 'generating' && <Button variant="outline" onClick={() => void ai.unload()}>{p.unload}</Button>}
        {(ai.status === 'cached' || ai.status === 'failed' || loaded) && ai.status !== 'generating' && <Button variant="outline" onClick={() => void ai.clearCache()}>{p.clear}</Button>}
      </div>
      <p className="mt-4 text-xs text-ink-soft">{p.runsHere}</p>
      <p className="mt-1 text-xs text-ink-soft">{p.cacheNote}</p>
      {ai.storage.quota !== null && (
        <p className="mt-1 text-xs text-ink-soft">{p.storage(gb(ai.storage.usage), gb(ai.storage.quota))} · {ai.storage.persisted ? p.persisted : p.notPersisted}</p>
      )}
      {(ai.status === 'unsupported' || ai.status === 'failed') && <p className="mt-3 border-t pt-3 text-sm text-ink">{p.manual}</p>}
    </section>
  )
}
