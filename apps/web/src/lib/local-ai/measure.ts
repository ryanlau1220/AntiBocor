/** Browser-side responsiveness and memory sampling for the benchmark. Everything is `null` when the browser does not offer it. */
export type Responsiveness = { longTasks: number; maxLongTaskMs: number; maxFrameGapMs: number | null }

export function watchResponsiveness(): () => Responsiveness {
  let longTasks = 0
  let maxLongTaskMs = 0
  let maxFrameGapMs = 0
  let last = performance.now()
  let frame = requestAnimationFrame(function tick(now) {
    maxFrameGapMs = Math.max(maxFrameGapMs, now - last)
    last = now
    frame = requestAnimationFrame(tick)
  })
  let observer: PerformanceObserver | null = null
  try {
    observer = new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) { longTasks += 1; maxLongTaskMs = Math.max(maxLongTaskMs, entry.duration) }
    })
    observer.observe({ type: 'longtask', buffered: false })
  } catch { /* Long Task API missing: longTasks stays 0 and the frame gap is the only signal. */ }
  return () => {
    cancelAnimationFrame(frame)
    observer?.disconnect()
    return { longTasks, maxLongTaskMs: Math.round(maxLongTaskMs), maxFrameGapMs: Math.round(maxFrameGapMs) }
  }
}

type MemoryApi = { memory?: { usedJSHeapSize: number }; measureUserAgentSpecificMemory?: () => Promise<{ bytes: number }> }

/** `performance.memory` is Chrome-only and covers this tab's JS heap; measureUserAgentSpecificMemory needs cross-origin isolation, which the app does not enable. Neither sees GPU memory. */
export async function readMemory() {
  const perf = performance as Performance & MemoryApi
  const bytes = crossOriginIsolated && perf.measureUserAgentSpecificMemory ? (await perf.measureUserAgentSpecificMemory().catch(() => null))?.bytes ?? null : null
  return { jsHeapUsedMB: perf.memory ? Math.round(perf.memory.usedJSHeapSize / 1e6) : null, measureUserAgentSpecificMemoryBytes: bytes }
}
