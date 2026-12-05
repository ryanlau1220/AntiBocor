import { ARTIFACT, LIMITS } from './artifact'
import type { Capability } from './capability'
import type { ClientGenerationRequest, ClientGenerationResult, GenerationMetrics, LocalAiErrorCode, Snapshot, StorageState } from './types'

/** The part of a WebLLM engine the adapter uses. Both MLCEngine and WebWorkerMLCEngine satisfy it. */
export type Engine = {
  chat: { completions: { create(request: ChatRequest): Promise<ChatResponse> } }
  interruptGenerate(): void
  unload(): Promise<void>
}
export type ChatRequest = {
  messages: { role: 'user'; content: string }[]
  response_format: { type: 'json_object'; schema: string }
  max_tokens: number
  temperature: number
  seed: number
  stream: false
  extra_body: { enable_thinking: false }
}
export type ChatResponse = {
  choices: { message: { content: string | null }; finish_reason: string | null }[]
  usage?: { prompt_tokens: number; completion_tokens: number; extra?: { time_to_first_token_s: number; prefill_tokens_per_s: number; decode_tokens_per_s: number } }
}
export type Progress = { progress: number; text: string }

/** Everything environment-specific, so the lifecycle can be tested with deterministic fakes. */
export type Host = {
  /** An explicit test-only identity when the host does not run the real model. */
  identity?: ClientGenerationResult['model']
  probe(): Promise<Capability>
  storage(): Promise<StorageState>
  hasCache(): Promise<boolean>
  deleteCache(): Promise<void>
  /** Loads the pinned model in a dedicated worker. `onCrash` fires once if the worker dies after loading. */
  createEngine(onProgress: (report: Progress) => void, onCrash: (message: string) => void): Promise<Engine>
  /** Holds an exclusive cross-tab lock until the returned release is called; null when another tab holds it. */
  acquireLock(): Promise<(() => void) | null>
  now(): number
}

export class AdapterError extends Error {
  constructor(readonly code: LocalAiErrorCode, message: string) {
    super(message)
  }
}

/** Maps what WebLLM, the worker and the browser throw onto the codes the UI and server contract use. */
export function classify(error: unknown): AdapterError {
  if (error instanceof AdapterError) return error
  const name = error instanceof Error ? error.name : ''
  const message = error instanceof Error ? error.message : String(error)
  const text = `${name} ${message}`
  if (/QuotaExceeded|quota/i.test(text)) return new AdapterError('quota', message)
  if (/device.{0,12}lost|DeviceLost/i.test(text)) return new AdapterError('device-lost', message)
  if (/out of memory|OOM|allocat|createBuffer|maxBufferSize|too large/i.test(text)) return new AdapterError('out-of-memory', message)
  if (/ShaderF16|WebGPUNotAvailable|WebGPUNotFound|FeatureSupport/i.test(text)) return new AdapterError('unsupported', message)
  if (/fetch|network|NetworkError|load failed|cors|checksum|integrity|404|5\d\d/i.test(text)) return new AdapterError('download', message)
  return new AdapterError('unknown', message)
}

const fatal: LocalAiErrorCode[] = ['out-of-memory', 'device-lost', 'worker-crash', 'unknown']
export const INITIAL: Snapshot = { status: 'unchecked', progress: null, progressText: '', error: null, unsupported: null, metrics: null, storage: { usage: null, quota: null, persisted: null }, loadMs: null }

/** One engine, one generation at a time, explicit state. Never throws from `generate`: failures come back in `error`. */
export class LocalAiAdapter {
  private snapshot: Snapshot = INITIAL
  private listeners = new Set<() => void>()
  private engine: Engine | null = null
  private release: (() => void) | null = null
  /** Ends the running generation with the given error: cancel, timeout and worker crash all go through it. */
  private stop: ((error: AdapterError) => void) | null = null
  private generating = false
  private preparing: Promise<void> | null = null
  /** Incremented on dispose so a late prepare() cannot resurrect an engine that was torn down meanwhile. */
  private epoch = 0

  constructor(private host: Host) {}

  subscribe = (listener: () => void) => {
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }
  getSnapshot = () => this.snapshot

  private set(patch: Partial<Snapshot>) {
    this.snapshot = { ...this.snapshot, ...patch }
    for (const listener of this.listeners) listener()
  }
  private fail(error: AdapterError) {
    this.set({ status: 'failed', progress: null, error: { code: error.code, message: error.message } })
  }

  /** Probes the browser and the cache without downloading anything. */
  async check() {
    if (this.engine || this.preparing) return
    const [capability, storage] = await Promise.all([this.host.probe(), this.host.storage()])
    if (this.engine || this.preparing) return
    if (!capability.supported) return this.set({ status: 'unsupported', unsupported: capability.reason, storage, error: null })
    const cached = await this.host.hasCache().catch(() => false)
    this.set({ status: cached ? 'cached' : 'not-downloaded', unsupported: null, storage, error: null, progress: null })
  }

  /** Downloads (when not cached) and loads the model. Idempotent while running. */
  prepare(): Promise<void> {
    if (this.engine) return Promise.resolve()
    this.preparing ??= this.load().finally(() => { this.preparing = null })
    return this.preparing
  }

  private async load() {
    const epoch = this.epoch
    const capability = await this.host.probe()
    if (!capability.supported) return this.set({ status: 'unsupported', unsupported: capability.reason, error: null })
    const cached = await this.host.hasCache().catch(() => false)
    this.set({ status: cached ? 'loading' : 'downloading', progress: cached ? null : 0, progressText: '', error: null, unsupported: null })
    const release = await this.host.acquireLock()
    if (!release) return this.fail(new AdapterError('other-tab', 'Another tab holds the local model.'))
    const started = this.host.now()
    try {
      const engine = await this.host.createEngine(
        (report) => {
          if (epoch !== this.epoch) return
          // The library reports download and load as one 0..1 series; once it is complete the remaining time is shader compilation.
          const done = report.progress >= 1
          this.set({ status: done || cached ? 'loading' : 'downloading', progress: done || cached ? null : report.progress, progressText: report.text })
        },
        (message) => this.crashed(new AdapterError('worker-crash', message)),
      )
      if (epoch !== this.epoch) {
        release()
        await engine.unload().catch(() => undefined)
        return
      }
      this.engine = engine
      this.release = release
      this.set({ status: 'ready', progress: null, progressText: '', loadMs: this.host.now() - started, storage: await this.host.storage() })
    } catch (error) {
      release()
      this.fail(classify(error))
      this.set({ storage: await this.host.storage() })
    }
  }

  /** Runs one request. Resolves with `error` set (never rejects) when cancelled, expired, timed out or failed. */
  async generate(request: ClientGenerationRequest, signal: AbortSignal): Promise<ClientGenerationResult> {
    const started = this.host.now()
    const result = (patch: Partial<ClientGenerationResult>): ClientGenerationResult => ({
      run_id: request.run_id, stage: request.stage, attempt: request.attempt, text: '',
      model: this.host.identity ?? { id: ARTIFACT.id, runtime: ARTIFACT.runtime, revision: ARTIFACT.revision },
      latency_ms: Math.round(this.host.now() - started), prompt_tokens: null, output_tokens: null, error: null, ...patch,
    })
    const failure = (code: LocalAiErrorCode, message: string) => result({ error: `${code}: ${message}` })
    const invalid = this.validate(request)
    if (invalid) return failure('invalid-request', invalid)
    if (signal.aborted) return failure('cancelled', 'Cancelled before it started.')
    if (!this.engine) return failure('not-ready', 'The local model is not loaded.')
    if (this.generating) return failure('busy', 'A generation is already running.')
    const engine = this.engine
    const budget = Math.min(LIMITS.generationMs, Date.parse(request.expires_at) - Date.now())
    this.generating = true
    this.set({ status: 'generating', error: null })
    let timer: ReturnType<typeof setTimeout> | undefined
    let onAbort: (() => void) | undefined
    try {
      const interrupted = new Promise<never>((_, reject) => {
        timer = setTimeout(() => reject(new AdapterError('timeout', `No result within ${Math.round(budget / 1000)} s.`)), budget)
        onAbort = () => reject(new AdapterError('cancelled', 'Cancelled.'))
        signal.addEventListener('abort', onAbort, { once: true })
        this.stop = reject
      })
      const response = await Promise.race([
        engine.chat.completions.create({
          messages: [{ role: 'user', content: request.prompt }],
          response_format: { type: 'json_object', schema: JSON.stringify(request.json_schema) },
          max_tokens: request.max_tokens, temperature: request.temperature, seed: request.seed, stream: false,
          // Qwen3 reasons before answering by default; the schema grammar already forbids free text, and reasoning would spend the output budget.
          extra_body: { enable_thinking: false },
        }),
        interrupted,
      ])
      const choice = response.choices[0]
      if (choice.finish_reason === 'abort') throw new AdapterError('cancelled', 'Cancelled.')
      const extra = response.usage?.extra
      const metrics: GenerationMetrics = {
        latencyMs: Math.round(this.host.now() - started),
        timeToFirstTokenMs: extra ? Math.round(extra.time_to_first_token_s * 1000) : null,
        prefillTokensPerSecond: extra?.prefill_tokens_per_s ?? null,
        decodeTokensPerSecond: extra?.decode_tokens_per_s ?? null,
        promptTokens: response.usage?.prompt_tokens ?? null,
        outputTokens: response.usage?.completion_tokens ?? null,
      }
      this.set({ status: 'ready', metrics })
      const truncated = choice.finish_reason === 'length'
      return result({
        text: choice.message.content ?? '', prompt_tokens: metrics.promptTokens, output_tokens: metrics.outputTokens,
        error: truncated ? `truncated: Stopped at the ${request.max_tokens}-token limit.` : null,
      })
    } catch (raw) {
      const error = classify(raw)
      if (error.code === 'cancelled' || error.code === 'timeout') {
        // Documented WebLLM behaviour: interrupt stops decoding and leaves the engine usable.
        engine.interruptGenerate()
        this.set(error.code === 'cancelled' ? { status: 'cancelled', error: null } : { status: 'ready', error: { code: error.code, message: error.message } })
      } else if (fatal.includes(error.code)) {
        await this.dispose()
        this.fail(error)
      } else {
        this.set({ status: 'ready', error: { code: error.code, message: error.message } })
      }
      return failure(error.code, error.message)
    } finally {
      clearTimeout(timer)
      if (onAbort) signal.removeEventListener('abort', onAbort)
      this.stop = null
      this.generating = false
    }
  }

  private validate(request: ClientGenerationRequest): string | null {
    if (request.prompt.length === 0 || request.prompt.length > LIMITS.promptChars) return `The prompt must be 1 to ${LIMITS.promptChars} characters.`
    if (!Number.isInteger(request.max_tokens) || request.max_tokens < 1 || request.max_tokens > LIMITS.maxTokens) return `max_tokens must be 1 to ${LIMITS.maxTokens}.`
    if (!(Date.parse(request.expires_at) > Date.now())) return 'The request has expired.'
    return null
  }

  /** Stops the running generation, if any. The pending `generate` resolves with a cancelled error. */
  cancel() {
    this.stop?.(new AdapterError('cancelled', 'Cancelled.'))
  }

  private crashed(error: AdapterError) {
    if (this.stop) return this.stop(error)
    void this.dispose().then(() => this.fail(error))
  }

  /** Unloads the model and frees GPU memory and the cross-tab lock. The cache stays. */
  async dispose() {
    this.epoch += 1
    const engine = this.engine
    this.engine = null
    this.release?.()
    this.release = null
    await engine?.unload().catch(() => undefined)
    if (this.snapshot.status !== 'failed') this.set({ status: 'cached', progress: null, metrics: null })
  }

  /** Removes the downloaded model from the browser cache. */
  async clearCache() {
    await this.dispose()
    await this.host.deleteCache()
    this.set({ status: 'not-downloaded', error: null, storage: await this.host.storage() })
  }
}
