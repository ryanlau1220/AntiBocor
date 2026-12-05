import type { Engine, Host } from './adapter'

/**
 * MOCK. Selected only when the app is built with VITE_LOCAL_AI_HOST=mock (the Playwright build). It never loads WebLLM or a model,
 * and its output is a fixed test fixture with an explicit mock identity. localStorage `antibocor-mock-ai` = `unsupported`
 * makes the probe fail, to exercise the unsupported path.
 */
let cached = false

const engine: Engine = {
  chat: { completions: { create: async (request) => ({
    choices: [{ message: { content: request.response_format.schema.includes('"pattern"')
      ? JSON.stringify({ pattern: 'linear_count', item_ms: 'tiket', item_en: 'ticket', setting_ms: '', setting_en: '', reason: 'Mock test fixture.' })
      : JSON.stringify({ context_ms: 'Sebuah dewan menjual tiket untuk acara.', context_en: 'A venue sells tickets for an event.' }) }, finish_reason: 'stop' }],
    usage: { prompt_tokens: 12, completion_tokens: 4, extra: { time_to_first_token_s: 0.25, prefill_tokens_per_s: 48, decode_tokens_per_s: 20 } },
  }) } },
  interruptGenerate: () => undefined,
  unload: async () => undefined,
}

export const mockHost: Host = {
  identity: { id: 'test-fixture', runtime: 'mock', revision: null },
  probe: async () => (localStorage.getItem('antibocor-mock-ai') === 'unsupported' ? { supported: false, reason: 'no-webgpu' } : { supported: true, features: ['shader-f16'], limits: { maxStorageBufferBindingSize: 2 ** 31, maxBufferSize: 2 ** 32 } }),
  storage: async () => ({ usage: 1.5e9, quota: 60e9, persisted: false }),
  hasCache: async () => cached,
  deleteCache: async () => { cached = false },
  acquireLock: async () => () => undefined,
  now: () => performance.now(),
  async createEngine(onProgress) {
    for (const progress of [0.25, 0.5, 1]) {
      await new Promise((resolve) => setTimeout(resolve, 150))
      onProgress({ progress, text: 'MOCK download' })
    }
    await new Promise((resolve) => setTimeout(resolve, 300))
    cached = true
    return engine
  },
}
