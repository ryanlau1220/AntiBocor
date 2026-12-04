import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { LocalAiAdapter, classify, type ChatResponse, type Engine, type Host } from './adapter'
import { ARTIFACT, LIMITS } from './artifact'
import type { Capability } from './capability'
import type { ClientGenerationRequest } from './types'

const supported: Capability = { supported: true, features: ['shader-f16'], limits: { maxStorageBufferBindingSize: 2 ** 31, maxBufferSize: 2 ** 32 } }
const reply = (content = '{"ok":true}', finish = 'stop'): ChatResponse => ({
  choices: [{ message: { content }, finish_reason: finish }],
  usage: { prompt_tokens: 20, completion_tokens: 5, extra: { time_to_first_token_s: 0.5, prefill_tokens_per_s: 40, decode_tokens_per_s: 18 } },
})
const request = (patch: Partial<ClientGenerationRequest> = {}): ClientGenerationRequest => ({
  run_id: 'run-1', stage: 'intent', attempt: 1, prompt: 'Describe.', json_schema: { type: 'object' }, max_tokens: 200, temperature: 0.2, seed: 7,
  expires_at: new Date(Date.now() + 60_000).toISOString(), ...patch,
})

/** Deterministic stand-in for WebLLM. `create` is replaced per test; `crash` fires the worker-crash callback. */
function setup(overrides: Partial<Host> = {}) {
  const engine = { create: vi.fn<(request: unknown) => Promise<ChatResponse>>(async () => reply()), interrupt: vi.fn(), unload: vi.fn(async () => undefined) }
  const fake: Engine = { chat: { completions: { create: (r) => engine.create(r) } }, interruptGenerate: engine.interrupt, unload: engine.unload }
  let crash: (message: string) => void = () => undefined
  const release = vi.fn()
  const host: Host = {
    probe: async () => supported,
    storage: async () => ({ usage: 1, quota: 100, persisted: false }),
    hasCache: async () => false,
    deleteCache: vi.fn(async () => undefined),
    acquireLock: async () => release,
    now: () => performance.now(),
    createEngine: async (onProgress, onCrash) => { crash = onCrash; onProgress({ progress: 0.5, text: 'Fetching' }); onProgress({ progress: 1, text: 'Done' }); return fake },
    ...overrides,
  }
  return { adapter: new LocalAiAdapter(host), engine, host, release, crash: (m = 'worker died') => crash(m) }
}
const ready = async (s = setup()) => { await s.adapter.prepare(); return s }

describe('state', () => {
  it('checks without downloading', async () => {
    const { adapter, host } = setup()
    const create = vi.spyOn(host, 'createEngine')
    await adapter.check()
    expect(adapter.getSnapshot()).toMatchObject({ status: 'not-downloaded', storage: { quota: 100 } })
    expect(create).not.toHaveBeenCalled()
  })
  it('reports the cache and unsupported devices', async () => {
    const cached = setup({ hasCache: async () => true })
    await cached.adapter.check()
    expect(cached.adapter.getSnapshot().status).toBe('cached')
    const none = setup({ probe: async () => ({ supported: false, reason: 'no-webgpu' }) })
    await none.adapter.check()
    expect(none.adapter.getSnapshot()).toMatchObject({ status: 'unsupported', unsupported: 'no-webgpu' })
  })
  it('shows real download progress, then loading with no percentage, then ready', async () => {
    const seen: string[] = []
    const s = setup({ createEngine: async (onProgress) => { onProgress({ progress: 0.25, text: 'a' }); onProgress({ progress: 1, text: 'b' }); return { chat: { completions: { create: async () => reply() } }, interruptGenerate: () => undefined, unload: async () => undefined } } })
    s.adapter.subscribe(() => { const x = s.adapter.getSnapshot(); seen.push(`${x.status}:${x.progress}`) })
    await s.adapter.prepare()
    expect(seen).toContain('downloading:0.25')
    expect(seen).toContain('loading:null')
    expect(s.adapter.getSnapshot()).toMatchObject({ status: 'ready', progress: null })
    expect(s.adapter.getSnapshot().loadMs).not.toBeNull()
  })
  it('never reports a download percentage for an already cached model', async () => {
    const seen: (number | null)[] = []
    const s = setup({ hasCache: async () => true })
    s.adapter.subscribe(() => seen.push(s.adapter.getSnapshot().progress))
    await s.adapter.prepare()
    expect(seen.every((p) => p === null)).toBe(true)
  })
  it('refuses to load when another tab holds the lock', async () => {
    const s = setup({ acquireLock: async () => null })
    await s.adapter.prepare()
    expect(s.adapter.getSnapshot()).toMatchObject({ status: 'failed', error: { code: 'other-tab' } })
  })
  it('keeps the page usable when the download fails or storage is full', async () => {
    const quota = setup({ createEngine: async () => { throw new DOMException('full', 'QuotaExceededError') } })
    await quota.adapter.prepare()
    expect(quota.adapter.getSnapshot().error?.code).toBe('quota')
    expect(quota.release).toHaveBeenCalled()
    const net = setup({ createEngine: async () => { throw new TypeError('Failed to fetch') } })
    await net.adapter.prepare()
    expect(net.adapter.getSnapshot().error?.code).toBe('download')
  })
  it('does not load a second engine while preparing', async () => {
    const s = setup()
    const create = vi.spyOn(s.host, 'createEngine')
    await Promise.all([s.adapter.prepare(), s.adapter.prepare()])
    expect(create).toHaveBeenCalledTimes(1)
  })
  it('does not resurrect an engine disposed while loading', async () => {
    let finish: () => void = () => undefined
    const s = setup({ createEngine: () => new Promise((resolve) => { finish = () => resolve({ chat: { completions: { create: async () => reply() } }, interruptGenerate: () => undefined, unload: async () => undefined }) }) })
    const loading = s.adapter.prepare()
    await vi.waitFor(() => expect(s.adapter.getSnapshot().status).toBe('downloading'))
    await s.adapter.dispose()
    finish()
    await loading
    expect(s.adapter.getSnapshot().status).not.toBe('ready')
    expect(s.release).toHaveBeenCalled()
  })
  it('unloads and releases the lock, then clears the cache', async () => {
    const s = await ready()
    await s.adapter.dispose()
    expect(s.engine.unload).toHaveBeenCalled()
    expect(s.release).toHaveBeenCalled()
    expect(s.adapter.getSnapshot().status).toBe('cached')
    await s.adapter.clearCache()
    expect(s.host.deleteCache).toHaveBeenCalled()
    expect(s.adapter.getSnapshot().status).toBe('not-downloaded')
  })
})

describe('generate', () => {
  beforeEach(() => vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] }))
  afterEach(() => vi.useRealTimers())

  it('returns the contract result with the pinned model identity and WebLLM metrics', async () => {
    const s = await ready()
    const result = await s.adapter.generate(request(), new AbortController().signal)
    expect(result).toMatchObject({ run_id: 'run-1', stage: 'intent', attempt: 1, text: '{"ok":true}', error: null, prompt_tokens: 20, output_tokens: 5, model: { id: ARTIFACT.id, runtime: 'web-llm@0.2.82', revision: ARTIFACT.revision } })
    expect(s.adapter.getSnapshot()).toMatchObject({ status: 'ready', metrics: { timeToFirstTokenMs: 500, decodeTokensPerSecond: 18 } })
    const sent = s.engine.create.mock.calls[0][0]
    expect(sent).toMatchObject({ response_format: { type: 'json_object', schema: '{"type":"object"}' }, max_tokens: 200, seed: 7, stream: false, extra_body: { enable_thinking: false } })
  })
  it('flags truncation instead of passing it off as complete', async () => {
    const s = await ready()
    s.engine.create.mockResolvedValue(reply('{"a":', 'length'))
    expect((await s.adapter.generate(request(), new AbortController().signal)).error).toMatch(/^truncated:/)
  })
  it('rejects unbounded, empty and expired requests before touching the engine', async () => {
    const s = await ready()
    const signal = new AbortController().signal
    for (const bad of [request({ max_tokens: LIMITS.maxTokens + 1 }), request({ prompt: 'x'.repeat(LIMITS.promptChars + 1) }), request({ prompt: '' }), request({ expires_at: new Date(Date.now() - 1).toISOString() })]) {
      expect((await s.adapter.generate(bad, signal)).error).toMatch(/^invalid-request:/)
    }
    expect(s.engine.create).not.toHaveBeenCalled()
  })
  it('reports not-ready before the model is loaded', async () => {
    const { adapter } = setup()
    expect((await adapter.generate(request(), new AbortController().signal)).error).toMatch(/^not-ready:/)
  })
  it('allows one generation at a time', async () => {
    const s = await ready()
    let done: (r: ChatResponse) => void = () => undefined
    s.engine.create.mockReturnValue(new Promise((resolve) => { done = resolve }))
    const first = s.adapter.generate(request(), new AbortController().signal)
    const second = await s.adapter.generate(request({ run_id: 'run-2' }), new AbortController().signal)
    expect(second.error).toMatch(/^busy:/)
    done(reply())
    expect((await first).error).toBeNull()
  })
  it('cancels through the AbortSignal and interrupts the engine', async () => {
    const s = await ready()
    s.engine.create.mockReturnValue(new Promise(() => undefined))
    const controller = new AbortController()
    const running = s.adapter.generate(request(), controller.signal)
    controller.abort()
    expect((await running).error).toMatch(/^cancelled:/)
    expect(s.engine.interrupt).toHaveBeenCalled()
    expect(s.adapter.getSnapshot().status).toBe('cancelled')
    s.engine.create.mockResolvedValue(reply())
    expect((await s.adapter.generate(request(), new AbortController().signal)).error).toBeNull()
  })
  it('cancels through cancel() and when WebLLM reports an aborted finish', async () => {
    const s = await ready()
    s.engine.create.mockReturnValue(new Promise(() => undefined))
    const running = s.adapter.generate(request(), new AbortController().signal)
    s.adapter.cancel()
    expect((await running).error).toMatch(/^cancelled:/)
    s.engine.create.mockResolvedValue(reply('', 'abort'))
    expect((await s.adapter.generate(request(), new AbortController().signal)).error).toMatch(/^cancelled:/)
  })
  it('does not start when already aborted', async () => {
    const s = await ready()
    const controller = new AbortController()
    controller.abort()
    expect((await s.adapter.generate(request(), controller.signal)).error).toMatch(/^cancelled:/)
    expect(s.engine.create).not.toHaveBeenCalled()
  })
  it('times out at the request expiry and leaves the engine usable', async () => {
    const s = await ready()
    s.engine.create.mockReturnValue(new Promise(() => undefined))
    const running = s.adapter.generate(request({ expires_at: new Date(Date.now() + 5_000).toISOString() }), new AbortController().signal)
    await vi.advanceTimersByTimeAsync(5_001)
    expect((await running).error).toMatch(/^timeout:/)
    expect(s.engine.interrupt).toHaveBeenCalled()
    expect(s.adapter.getSnapshot()).toMatchObject({ status: 'ready', error: { code: 'timeout' } })
  })
  it('tears the engine down on device loss and out-of-memory, and does not continue', async () => {
    for (const [message, code] of [['GPUDevice was lost', 'device-lost'], ['Failed to allocate buffer: out of memory', 'out-of-memory']] as const) {
      const s = await ready()
      s.engine.create.mockRejectedValue(new Error(message))
      const result = await s.adapter.generate(request(), new AbortController().signal)
      expect(result.error).toMatch(new RegExp(`^${code}:`))
      expect(s.adapter.getSnapshot()).toMatchObject({ status: 'failed', error: { code } })
      expect(s.engine.unload).toHaveBeenCalled()
      expect((await s.adapter.generate(request(), new AbortController().signal)).error).toMatch(/^not-ready:/)
    }
  })
  it('fails the running generation when the worker crashes', async () => {
    const s = await ready()
    s.engine.create.mockReturnValue(new Promise(() => undefined))
    const running = s.adapter.generate(request(), new AbortController().signal)
    s.crash('Uncaught')
    expect((await running).error).toMatch(/^worker-crash:/)
    expect(s.adapter.getSnapshot()).toMatchObject({ status: 'failed', error: { code: 'worker-crash' } })
    expect(s.release).toHaveBeenCalled()
  })
  it('notices a worker that dies while idle', async () => {
    const s = await ready()
    s.crash()
    await vi.waitFor(() => expect(s.adapter.getSnapshot()).toMatchObject({ status: 'failed', error: { code: 'worker-crash' } }))
    expect((await s.adapter.generate(request(), new AbortController().signal)).error).toMatch(/^not-ready:/)
  })
})

describe('classify', () => {
  it.each([
    [new Error('Cannot find adapter that matches the request'), 'unknown'],
    [Object.assign(new Error('x'), { name: 'ShaderF16SupportError' }), 'unsupported'],
    [new Error('NetworkError when attempting to fetch resource'), 'download'],
    [new Error('GPU device lost'), 'device-lost'],
  ])('%s', (error, code) => expect(classify(error).code).toBe(code))
})
