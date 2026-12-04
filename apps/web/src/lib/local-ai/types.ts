/** The two shapes shared with the server's staged authoring contract. The adapter knows nothing else about the server. */
export type ClientGenerationRequest = {
  run_id: string
  stage: 'intent' | 'wording'
  attempt: number
  prompt: string
  json_schema: object
  max_tokens: number
  temperature: number
  seed: number
  /** ISO 8601. */
  expires_at: string
}

export type ClientGenerationResult = {
  run_id: string
  stage: 'intent' | 'wording'
  attempt: number
  /** Raw model output. Untrusted. */
  text: string
  model: { id: string; runtime: string; revision: string | null }
  latency_ms: number
  prompt_tokens: number | null
  output_tokens: number | null
  error: string | null
}

/** Why a local run or preparation stopped. The code is the prefix of `ClientGenerationResult.error`. */
export type LocalAiErrorCode =
  | 'unsupported'
  | 'busy'
  | 'other-tab'
  | 'quota'
  | 'download'
  | 'out-of-memory'
  | 'device-lost'
  | 'worker-crash'
  | 'timeout'
  | 'cancelled'
  | 'expired'
  | 'invalid-request'
  | 'not-ready'
  | 'unknown'

export type LocalAiStatus = 'unchecked' | 'unsupported' | 'not-downloaded' | 'downloading' | 'loading' | 'ready' | 'generating' | 'cancelled' | 'failed' | 'cached'

export type GenerationMetrics = {
  latencyMs: number
  timeToFirstTokenMs: number | null
  prefillTokensPerSecond: number | null
  decodeTokensPerSecond: number | null
  promptTokens: number | null
  outputTokens: number | null
}

export type StorageState = { usage: number | null; quota: number | null; persisted: boolean | null }

export type Snapshot = {
  status: LocalAiStatus
  /** 0..1 while the engine reports a known total; null when unknown. */
  progress: number | null
  progressText: string
  error: { code: LocalAiErrorCode; message: string } | null
  unsupported: UnsupportedReason | null
  metrics: GenerationMetrics | null
  storage: StorageState
  /** Time spent initialising the engine on the last prepare, milliseconds. */
  loadMs: number | null
}

export type UnsupportedReason = 'insecure-context' | 'no-webgpu' | 'no-adapter' | 'no-shader-f16' | 'buffer-limit' | 'no-worker'
