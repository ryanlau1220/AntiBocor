import { ARTIFACT } from './artifact'
import type { LocalAiAdapter } from './adapter'
import type { ClientGenerationRequest } from './types'

/**
 * WG-01 harness. Cases use the guided-authoring schemas of apps/api/antibocor/studio/pipeline.py (GuidedIntent, GuidedWording),
 * written out as the JSON Schema Pydantic emits for them, with synthetic prompts. The schema keywords below are the ones the server
 * contract will send; unsupported keywords show up as errors in the exported file instead of being assumed away.
 */
export const INTENT_SCHEMA = {
  type: 'object',
  additionalProperties: false,
  required: ['pattern', 'item_ms', 'item_en', 'setting_ms', 'setting_en', 'reason'],
  properties: {
    pattern: { type: 'string', enum: ['linear_count', 'linear_rate', 'unsupported'] },
    item_ms: { type: 'string', maxLength: 48 },
    item_en: { type: 'string', maxLength: 48 },
    setting_ms: { type: 'string', maxLength: 48 },
    setting_en: { type: 'string', maxLength: 48 },
    reason: { type: 'string', maxLength: 160 },
  },
} as const

export const WORDING_SCHEMA = {
  type: 'object',
  additionalProperties: false,
  required: ['context_ms', 'context_en'],
  properties: {
    context_ms: { type: 'string', minLength: 10, maxLength: 180 },
    context_en: { type: 'string', minLength: 10, maxLength: 180 },
  },
} as const

const intentPrompt = (brief: string) => `Choose the structure for a Form 3 algebra question. Brief: ${brief}. Patterns: linear_count (a fixed charge plus a price per item, find the number of items), linear_rate (a fixed charge and item count, find the price per item), unsupported. Name the item and setting in Malay and English.`
const wordingPrompt = (item: string) => `Write one setting sentence in Malay and one in English for a school mathematics question about ${item}. No numbers, no questions, no prices.`

export const CASES = [
  { id: 'intent-museum', stage: 'intent', schema: INTENT_SCHEMA, prompt: intentPrompt('museum tickets with a booking fee'), max_tokens: 240 },
  { id: 'intent-canteen', stage: 'intent', schema: INTENT_SCHEMA, prompt: intentPrompt('the cost of 6 packets of nasi lemak'), max_tokens: 240 },
  { id: 'intent-unsupported', stage: 'intent', schema: INTENT_SCHEMA, prompt: intentPrompt('the area of a circular garden'), max_tokens: 240 },
  { id: 'wording-museum', stage: 'wording', schema: WORDING_SCHEMA, prompt: wordingPrompt('museum tickets'), max_tokens: 400 },
  { id: 'wording-canteen', stage: 'wording', schema: WORDING_SCHEMA, prompt: wordingPrompt('packets of nasi lemak at a school canteen'), max_tokens: 400 },
] as const

/** Go/no-go thresholds for making WebLLM + the pinned Qwen3 4B the browser default. All must hold on the owner's machine. */
export const THRESHOLDS = {
  schemaValidRate: { min: 1, note: 'Every warmed case parses and satisfies its schema, with no reasoning text and no truncation.' },
  warmedMedianWallMs: { max: 60_000, note: 'Median wall time of a warmed single stage, so intent plus wording stays near the 40 to 60 s of the Ollama baseline.' },
  decodeTokensPerSecond: { min: 10, note: 'Median decode rate; the unconstrained playground figure was 21.3.' },
  longFrameMs: { max: 200, note: 'No main-thread long task above this while generating: the page must stay usable.' },
  peakGpuMemoryMB: { max: 6000, note: 'Owner-measured in Task Manager (Dedicated + Shared GPU memory) with the model loaded; the registry estimates 3432 MB. Windows and WSL share this memory.' },
  errors: { max: 0, note: 'No device loss, out-of-memory or worker crash across the run.' },
} as const

export type CaseResult = {
  id: string
  stage: 'intent' | 'wording'
  warmup: boolean
  wallMs: number
  ttftMs: number | null
  prefillTokensPerSecond: number | null
  decodeTokensPerSecond: number | null
  promptTokens: number | null
  outputTokens: number | null
  text: string
  parsed: boolean
  schemaValid: boolean
  emptyThinkingPrefix: boolean
  reasoningText: boolean
  truncated: boolean
  error: string | null
}

export type Verdict = { criterion: string; pass: boolean | null; value: number | null; detail: string }

export type BenchmarkReport = {
  kind: 'antibocor-local-ai-benchmark'
  startedAt: string
  artifact: { id: string; revision: string; libraryRevision: string; runtime: string; quantization: string; license: string; vramRequiredMB: number }
  environment: { userAgent: string; secureContext: boolean; origin: string; hardwareConcurrency: number | null; adapterFeatures: string[]; limits: { maxStorageBufferBindingSize: number; maxBufferSize: number } | null }
  /** `storageBefore`/`storageAfter` are navigator.storage.estimate().usage: their difference approximates bytes written, not bytes transferred. */
  phases: { cachedBefore: boolean; initMs: number | null; storageBefore: number | null; storageAfter: number | null; progress: { tMs: number; progress: number | null; text: string }[] }
  responsiveness: { longTasks: number; maxLongTaskMs: number; maxFrameGapMs: number | null }
  memory: { jsHeapUsedMB: number | null; measureUserAgentSpecificMemoryBytes: number | null; peakGpuMemoryMB: null; note: string }
  cases: CaseResult[]
  verdicts: Verdict[]
  /** Always starts as pending: the go/no-go is a human decision made from measured owner-machine files. */
  decision: 'pending-owner-review'
  mock: boolean
}

type Schema = { required: readonly string[]; properties: Record<string, { type: string; enum?: readonly string[]; minLength?: number; maxLength?: number }> }

/** Checks the keywords the two schemas use. Deliberately small: it validates the benchmark's own output, the server stays authoritative. */
export function matchesSchema(value: unknown, schema: Schema): boolean {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) return false
  const record = value as Record<string, unknown>
  const keys = Object.keys(record)
  if (schema.required.some((k) => !(k in record)) || keys.some((k) => !(k in schema.properties))) return false
  return keys.every((k) => {
    const rule = schema.properties[k]
    const v = record[k]
    return typeof v === 'string' && (!rule.enum || rule.enum.includes(v)) && (rule.minLength === undefined || v.length >= rule.minLength) && (rule.maxLength === undefined || v.length <= rule.maxLength)
  })
}

const median = (values: number[]) => {
  if (values.length === 0) return null
  const sorted = [...values].sort((a, b) => a - b)
  const mid = sorted.length >> 1
  return sorted.length % 2 ? sorted[mid] : (sorted[mid - 1] + sorted[mid]) / 2
}

/** Pure scoring of a finished run against THRESHOLDS. A criterion with no measurement is `null`, never a pass. */
export function judge(cases: CaseResult[], longestLongTaskMs: number | null, peakGpuMemoryMB: number | null): Verdict[] {
  const warmed = cases.filter((c) => !c.warmup)
  const rate = warmed.length ? warmed.filter((c) => c.schemaValid && !c.reasoningText && !c.truncated).length / warmed.length : null
  const wall = median(warmed.map((c) => c.wallMs))
  const decode = median(warmed.flatMap((c) => (c.decodeTokensPerSecond === null ? [] : [c.decodeTokensPerSecond])))
  const errors = cases.filter((c) => c.error && !c.truncated).length
  const t = THRESHOLDS
  return [
    { criterion: 'schemaValidRate', value: rate, pass: rate === null ? null : rate >= t.schemaValidRate.min, detail: t.schemaValidRate.note },
    { criterion: 'warmedMedianWallMs', value: wall, pass: wall === null ? null : wall <= t.warmedMedianWallMs.max, detail: t.warmedMedianWallMs.note },
    { criterion: 'decodeTokensPerSecond', value: decode, pass: decode === null ? null : decode >= t.decodeTokensPerSecond.min, detail: t.decodeTokensPerSecond.note },
    { criterion: 'longFrameMs', value: longestLongTaskMs, pass: longestLongTaskMs === null ? null : longestLongTaskMs <= t.longFrameMs.max, detail: t.longFrameMs.note },
    { criterion: 'peakGpuMemoryMB', value: peakGpuMemoryMB, pass: peakGpuMemoryMB === null ? null : peakGpuMemoryMB <= t.peakGpuMemoryMB.max, detail: t.peakGpuMemoryMB.note },
    { criterion: 'errors', value: cases.length ? errors : null, pass: cases.length ? errors <= t.errors.max : null, detail: t.errors.note },
  ]
}

/** Reasoning markup that would mean the model ignored the grammar. */
const REASONING = /<\/?think>/i
const EMPTY_THINK_PREFIX = '<think>\n\n</think>\n\n'

/** Runs one case through the real adapter. `warmup` marks the first run, which pays shader compilation and is excluded from the verdict. */
export async function runCase(adapter: LocalAiAdapter, spec: (typeof CASES)[number], warmup: boolean, seed: number): Promise<CaseResult> {
  const request: ClientGenerationRequest = {
    run_id: `bench-${spec.id}`, stage: spec.stage, attempt: 1, prompt: spec.prompt, json_schema: spec.schema,
    max_tokens: spec.max_tokens, temperature: 0.2, seed, expires_at: new Date(Date.now() + 300_000).toISOString(),
  }
  const result = await adapter.generate(request, new AbortController().signal)
  const truncated = result.error?.startsWith('truncated') ?? false
  const metrics = result.error && !truncated ? null : adapter.getSnapshot().metrics
  let parsed = false
  let schemaValid = false
  const emptyThinkingPrefix = result.text.startsWith(EMPTY_THINK_PREFIX)
  const normalized = emptyThinkingPrefix ? result.text.slice(EMPTY_THINK_PREFIX.length) : result.text
  try {
    const value: unknown = JSON.parse(normalized)
    parsed = true
    schemaValid = matchesSchema(value, spec.schema as unknown as Schema)
  } catch { /* recorded as parsed: false */ }
  return {
    id: spec.id, stage: spec.stage, warmup, wallMs: result.latency_ms,
    ttftMs: metrics?.timeToFirstTokenMs ?? null, prefillTokensPerSecond: metrics?.prefillTokensPerSecond ?? null, decodeTokensPerSecond: metrics?.decodeTokensPerSecond ?? null,
    promptTokens: result.prompt_tokens, outputTokens: result.output_tokens, text: result.text, parsed, schemaValid,
    emptyThinkingPrefix, reasoningText: REASONING.test(normalized), truncated, error: result.error,
  }
}

export const artifactSummary = () => ({ id: ARTIFACT.id, revision: ARTIFACT.revision, libraryRevision: ARTIFACT.libraryRevision, runtime: ARTIFACT.runtime, quantization: ARTIFACT.quantization, license: ARTIFACT.license, vramRequiredMB: ARTIFACT.vramRequiredMB })
