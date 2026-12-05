import { createFileRoute } from '@tanstack/react-router'
import { Spinner } from '@/components/ui/spinner'
import { Meta } from '@/components/paper'
import { useRef, useState } from 'react'
import { CodeIcon } from '@/components/icons'
import { PageTitle } from '@/components/page'
import { Button } from '@/components/ui/button'
import { ARTIFACT, formatGigabytes } from '@/lib/local-ai/artifact'
import { artifactSummary, CASES, judge, runCase, THRESHOLDS, type BenchmarkReport, type CaseResult } from '@/lib/local-ai/benchmark'
import { readMemory, watchResponsiveness } from '@/lib/local-ai/measure'
import { localAi, useLocalAi } from '@/lib/local-ai/store'
import { probeCapability, browserEnvironment } from '@/lib/local-ai/capability'

export const Route = createFileRoute('/dev/local-ai')({ component: Benchmark })

/** WG-01 harness. Development only: the route renders nothing in a production build. */
function Benchmark() {
  const ai = useLocalAi()
  const [report, setReport] = useState<BenchmarkReport>()
  const [running, setRunning] = useState(false)
  const [rounds, setRounds] = useState(3)
  const progress = useRef<{ tMs: number; progress: number | null; text: string }[]>([])
  if (!import.meta.env.DEV && import.meta.env.VITE_LOCAL_AI_HOST !== 'mock') return null

  async function run() {
    setRunning(true)
    setReport(undefined)
    const adapter = localAi()
    const started = performance.now()
    progress.current = []
    const unsubscribe = adapter.subscribe(() => {
      const { progress: p, progressText } = adapter.getSnapshot()
      if (progressText) progress.current.push({ tMs: Math.round(performance.now() - started), progress: p, text: progressText })
    })
    const startedAt = new Date().toISOString()
    const capability = await probeCapability(browserEnvironment())
    await adapter.check()
    const cachedBefore = adapter.getSnapshot().status === 'cached'
    const storageBefore = adapter.getSnapshot().storage.usage
    const stopWatching = watchResponsiveness()
    await adapter.prepare()
    const initMs = adapter.getSnapshot().loadMs
    const storageAfter = adapter.getSnapshot().storage.usage
    const cases: CaseResult[] = []
    if (adapter.getSnapshot().status === 'ready') {
      for (let round = 0; round < rounds; round += 1) {
        for (const [index, spec] of CASES.entries()) cases.push(await runCase(adapter, spec, round === 0 && index === 0, 1000 + round * 10 + index))
      }
    }
    const responsiveness = stopWatching()
    unsubscribe()
    const memory = await readMemory()
    const failure = adapter.getSnapshot().error
    setReport({
      kind: 'antibocor-local-ai-benchmark', startedAt, artifact: artifactSummary(),
      environment: {
        userAgent: navigator.userAgent, secureContext: window.isSecureContext, origin: location.origin, hardwareConcurrency: navigator.hardwareConcurrency ?? null,
        adapterFeatures: capability.supported ? capability.features : [], limits: capability.supported ? capability.limits : null,
      },
      phases: { cachedBefore, initMs, storageBefore, storageAfter, progress: progress.current.filter((_, i, all) => i === 0 || i === all.length - 1 || i % 20 === 0) },
      responsiveness, memory: { ...memory, peakGpuMemoryMB: null, note: 'GPU memory is not visible to the page. The owner records peak Dedicated and Shared GPU memory from Windows Task Manager or the browser Task Manager and writes it into the file.' },
      cases, verdicts: judge(cases, responsiveness.maxLongTaskMs, null), decision: 'pending-owner-review',
      mock: import.meta.env.VITE_LOCAL_AI_HOST === 'mock',
      ...(failure ? { error: failure } : {}),
    } as BenchmarkReport)
    setRunning(false)
  }

  function download() {
    if (!report) return
    const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' }))
    const link = Object.assign(document.createElement('a'), { href: url, download: `local-ai-benchmark-${report.startedAt.replace(/[:.]/g, '-')}.json` })
    link.click()
    URL.revokeObjectURL(url)
  }

  return (
    <>
      <PageTitle icon={CodeIcon} title="Local AI benchmark" />
      <section className="paper-sheet max-w-3xl space-y-3 p-5">
        <p className="font-mono text-xs text-ink-soft"><Meta><span>{ARTIFACT.id}</span><span>{ARTIFACT.runtime}</span><span>weights {ARTIFACT.revision.slice(0, 7)}</span><span>{formatGigabytes(ARTIFACT.downloadBytes)}</span><span>state {ai.status}</span></Meta></p>
        <label className="flex items-center gap-2 text-sm">Rounds of {CASES.length} cases (the first case is a warm-up)
          <input type="number" min={1} max={10} value={rounds} onChange={(e) => setRounds(Number(e.target.value))} className="w-16 rounded-sm border px-2 py-1" disabled={running} />
        </label>
        <div className="flex gap-2">
          <Button disabled={running} onClick={() => void run()}>{running && <Spinner />}{running ? 'Running' : 'Run benchmark'}</Button>
          <Button variant="outline" disabled={!report} onClick={download}>Download JSON</Button>
        </div>
        <p className="text-xs text-ink-soft">Go/no-go: <Meta>{Object.entries(THRESHOLDS).map(([k, v]) => `${k} ${'min' in v ? `at least ${v.min}` : `at most ${v.max}`}`)}</Meta></p>
        {report && <pre className="max-h-96 overflow-auto rounded-sm border bg-card p-3 font-mono text-xs" data-testid="benchmark-report">{JSON.stringify({ verdicts: report.verdicts, phases: { ...report.phases, progress: undefined }, responsiveness: report.responsiveness, cases: report.cases.map((c) => ({ id: c.id, warmup: c.warmup, wallMs: c.wallMs, schemaValid: c.schemaValid, error: c.error })) }, null, 2)}</pre>}
      </section>
    </>
  )
}
