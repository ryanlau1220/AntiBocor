import { describe, expect, it, vi } from 'vitest'
import type { ClientGenerationRequest, ClientGenerationResult, StagedRun } from '@/client'
import { runBrowserAuthoring, type BrowserAuthoringServices } from './browser-authoring'

const request = (stage: 'intent' | 'wording', attempt: number): ClientGenerationRequest => ({ run_id: 'run', stage, attempt, prompt: 'prompt', json_schema: {}, max_tokens: 100, temperature: 0, seed: 1, expires_at: '2099-01-01T00:00:00Z' })
const state = (stage: 'intent' | 'wording' | null): StagedRun => ({ run_id: 'run', status: stage ? 'awaiting_client' : 'completed', stage, request: stage ? request(stage, stage === 'intent' ? 1 : 2) : null, objective_id: 'algebra.linear', format: 'numeric', source_id: 'source', family_id: 'family', scenario_id: 'scenario', scenario_generation: 1, inventory_sha256: 'hash', retrieved_chunk_ids: [], schema_version: 1, created_at: '', updated_at: '', reason: null, draft_id: stage ? null : 'draft', draft_status: stage ? null : 'validated', results: [] })
const result = (req: ClientGenerationRequest): ClientGenerationResult => ({ run_id: req.run_id, stage: req.stage, attempt: req.attempt, text: '{}', model: { id: 'test', runtime: 'mock', revision: null }, latency_ms: 1, prompt_tokens: null, output_tokens: null, error: null })
const props = { objective_id: 'algebra.linear' }

describe('browser authoring', () => {
  it('executes each server request in order and returns the saved draft', async () => {
    const stages: string[] = []
    const services: BrowserAuthoringServices = {
      start: vi.fn(async () => state('intent')),
      submit: vi.fn(async (_id, value) => state(value.stage === 'intent' ? 'wording' : null)),
      generate: vi.fn(async (req) => result(req)),
      cancel: vi.fn(),
    }
    const done = await runBrowserAuthoring(props, new AbortController().signal, (run) => stages.push(run.stage ?? 'completed'), services)
    expect(done.draft_id).toBe('draft')
    expect(stages).toEqual(['intent', 'wording', 'completed'])
    expect(services.submit).toHaveBeenCalledTimes(2)
    expect(services.cancel).not.toHaveBeenCalled()
  })

  it('releases the server reservation if cancelled while the model is generating', async () => {
    const controller = new AbortController()
    const services: BrowserAuthoringServices = {
      start: vi.fn(async () => state('intent')),
      submit: vi.fn(),
      generate: vi.fn(async (req) => { controller.abort(); return result(req) }),
      cancel: vi.fn(async () => undefined),
    }
    await expect(runBrowserAuthoring(props, controller.signal, () => {}, services)).rejects.toThrow('cancelled')
    expect(services.cancel).toHaveBeenCalledWith('run')
    expect(services.submit).not.toHaveBeenCalled()
  })

  it('releases the reservation when a server submission fails', async () => {
    const services: BrowserAuthoringServices = {
      start: vi.fn(async () => state('intent')),
      submit: vi.fn(async () => { throw new Error('stale') }),
      generate: vi.fn(async (req) => result(req)),
      cancel: vi.fn(async () => undefined),
    }
    await expect(runBrowserAuthoring(props, new AbortController().signal, () => {}, services)).rejects.toThrow('stale')
    expect(services.cancel).toHaveBeenCalledWith('run')
  })

  it('retries an identical result once after a lost network response', async () => {
    const submit = vi.fn().mockRejectedValueOnce(new TypeError('network')).mockResolvedValueOnce(state('wording')).mockResolvedValueOnce(state(null))
    const services: BrowserAuthoringServices = { start: vi.fn(async () => state('intent')), submit, generate: vi.fn(async (req) => result(req)), cancel: vi.fn() }
    await runBrowserAuthoring(props, new AbortController().signal, () => {}, services)
    expect(submit.mock.calls[0]).toEqual(submit.mock.calls[1])
    expect(submit).toHaveBeenCalledTimes(3)
  })
})
