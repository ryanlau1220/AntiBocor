import { describe, expect, it } from 'vitest'
import { LocalAiAdapter, type Host } from './adapter'
import { CASES, INTENT_SCHEMA, WORDING_SCHEMA, judge, matchesSchema, runCase, type CaseResult } from './benchmark'

const one = (patch: Partial<CaseResult> = {}): CaseResult => ({ id: 'c', stage: 'intent', warmup: false, wallMs: 20_000, ttftMs: 500, prefillTokensPerSecond: 50, decodeTokensPerSecond: 20, promptTokens: 60, outputTokens: 40, text: '{}', parsed: true, schemaValid: true, emptyThinkingPrefix: false, reasoningText: false, truncated: false, error: null, ...patch })

describe('matchesSchema', () => {
  it('enforces the keywords the guided schemas use', () => {
    const good = { pattern: 'linear_count', item_ms: 'tiket', item_en: 'tickets', setting_ms: 'muzium', setting_en: 'museum', reason: 'fee plus price' }
    expect(matchesSchema(good, INTENT_SCHEMA)).toBe(true)
    expect(matchesSchema({ ...good, pattern: 'other' }, INTENT_SCHEMA)).toBe(false)
    expect(matchesSchema({ ...good, extra: 'x' }, INTENT_SCHEMA)).toBe(false)
    expect(matchesSchema({ ...good, item_en: 'x'.repeat(49) }, INTENT_SCHEMA)).toBe(false)
    expect(matchesSchema({ context_ms: 'pendek', context_en: 'A setting sentence.' }, WORDING_SCHEMA)).toBe(false)
    expect(matchesSchema([], WORDING_SCHEMA)).toBe(false)
  })
})

describe('judge', () => {
  it('passes a clean run but leaves unmeasured criteria undecided', () => {
    const verdicts = Object.fromEntries(judge([one(), one({ warmup: true, wallMs: 300_000 })], 80, null).map((v) => [v.criterion, v.pass]))
    expect(verdicts).toEqual({ schemaValidRate: true, warmedMedianWallMs: true, decodeTokensPerSecond: true, longFrameMs: true, peakGpuMemoryMB: null, errors: true })
  })
  it('fails on invalid output, reasoning text, slowness and errors', () => {
    const by = (cases: CaseResult[], long = 10) => Object.fromEntries(judge(cases, long, 7000).map((v) => [v.criterion, v.pass]))
    expect(by([one({ schemaValid: false })]).schemaValidRate).toBe(false)
    expect(by([one({ reasoningText: true })]).schemaValidRate).toBe(false)
    expect(by([one({ wallMs: 90_000 })]).warmedMedianWallMs).toBe(false)
    expect(by([one({ decodeTokensPerSecond: 4 })]).decodeTokensPerSecond).toBe(false)
    expect(by([one()], 900).longFrameMs).toBe(false)
    expect(by([one({ error: 'device-lost: x' })]).errors).toBe(false)
    expect(by([one()]).peakGpuMemoryMB).toBe(false)
  })
  it('does not report zero errors as a pass when no model case ran', () => {
    expect(judge([], null, null).find((v) => v.criterion === 'errors')).toMatchObject({ value: null, pass: null })
  })
  it('has no verdict without warmed cases', () => {
    expect(judge([one({ warmup: true })], null, null).filter((v) => v.pass !== null && v.criterion !== 'errors')).toEqual([])
  })
})

describe('runCase', () => {
  const host = (text: string, finish = 'stop'): Host => ({
    probe: async () => ({ supported: true, features: [], limits: { maxStorageBufferBindingSize: 2 ** 31, maxBufferSize: 2 ** 32 } }),
    storage: async () => ({ usage: null, quota: null, persisted: null }), hasCache: async () => true, deleteCache: async () => undefined,
    acquireLock: async () => () => undefined, now: () => performance.now(),
    createEngine: async () => ({ chat: { completions: { create: async () => ({ choices: [{ message: { content: text }, finish_reason: finish }], usage: { prompt_tokens: 9, completion_tokens: 3, extra: { time_to_first_token_s: 0.1, prefill_tokens_per_s: 90, decode_tokens_per_s: 15 } } }) } }, interruptGenerate: () => undefined, unload: async () => undefined }),
  })
  const intent = CASES[0]

  it('records parse, schema and reasoning failures instead of hiding them', async () => {
    const run = async (text: string, finish?: string) => { const a = new LocalAiAdapter(host(text, finish)); await a.prepare(); return runCase(a, intent, false, 1) }
    expect(await run('{"pattern":"linear_count","item_ms":"tiket","item_en":"tickets","setting_ms":"muzium","setting_en":"museum","reason":"ok"}')).toMatchObject({ parsed: true, schemaValid: true, decodeTokensPerSecond: 15, ttftMs: 100 })
    expect(await run('<think>\n\n</think>\n\n{"pattern":"linear_count","item_ms":"tiket","item_en":"tickets","setting_ms":"muzium","setting_en":"museum","reason":"ok"}')).toMatchObject({ parsed: true, schemaValid: true, emptyThinkingPrefix: true, reasoningText: false })
    expect(await run('<think>hmm</think>{}')).toMatchObject({ parsed: false, reasoningText: true })
    expect(await run('{"pattern":"x"}')).toMatchObject({ parsed: true, schemaValid: false })
    expect(await run('{"patt', 'length')).toMatchObject({ truncated: true, schemaValid: false })
  })
})
