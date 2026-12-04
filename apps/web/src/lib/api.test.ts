import { afterEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError, candidates, latestFamilies, objectiveTitle, paperName, questionLabel, scopeLabel, shortId, timeAgo, totalCandidates, type Scope } from './api'
import { scenario } from './test-scenario'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.useRealTimers()
})

function stubFetch(response: Response) {
  const fetch = vi.fn().mockResolvedValue(response)
  vi.stubGlobal('fetch', fetch)
  return fetch
}

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })

describe('api', () => {
  it('sends a GET without init when there is no body', async () => {
    const fetch = stubFetch(json({ ok: true }))
    await api('/scenario')
    expect(fetch).toHaveBeenCalledWith('/api/scenario', undefined)
  })

  it('posts a JSON body', async () => {
    const fetch = stubFetch(json({}))
    await api('/compile', { mode: 'isolated' })
    expect(fetch).toHaveBeenCalledWith('/api/compile', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{"mode":"isolated"}' })
  })

  it('posts FormData as multipart without a content type', async () => {
    const fetch = stubFetch(json({}))
    const form = new FormData()
    form.append('first_seen_at', '2026-03-02T08:00')
    await api('/evidence', form)
    expect(fetch).toHaveBeenCalledWith('/api/evidence', { method: 'POST', headers: undefined, body: form })
  })

  it('returns the parsed JSON on success', async () => {
    stubFetch(json({ id: 'incident-0a1b2c3d4e5f' }))
    await expect(api('/evidence', {})).resolves.toEqual({ id: 'incident-0a1b2c3d4e5f' })
  })

  it('raises ApiError with a string detail', async () => {
    stubFetch(json({ detail: 'Compile papers first' }, 409))
    const error = await api('/evidence', {}).catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).message).toBe('Compile papers first')
    expect((error as ApiError).detail).toBe('Compile papers first')
  })

  it('raises ApiError with the message of an object detail', async () => {
    const detail = { message: 'No eligible reserve', shortages: [] }
    stubFetch(json({ detail }, 422))
    const error = await api('/recovery', {}).catch((e: unknown) => e)
    expect((error as ApiError).message).toBe('No eligible reserve')
    expect((error as ApiError).detail).toEqual(detail)
  })

  it('names the status when the error body is not JSON', async () => {
    stubFetch(new Response('Bad gateway', { status: 502 }))
    await expect(api('/scenario')).rejects.toThrow('Request failed (502)')
  })
})

describe('shortId', () => {
  it('drops the compilation prefix of a form', () => expect(shortId('comp-0a1b2c3d4e5f-batch-sgr')).toBe('batch-sgr'))
  it('drops the item prefix', () => expect(shortId('item-3f9a1c0e5b7d2a4c6e81')).toBe('3f9a1c0e5b7d2a4c6e81'))
  it('turns the incident prefix into #', () => expect(shortId('incident-0a1b2c3d4e5f')).toBe('#0a1b2c3d4e5f'))
})

describe('paperName', () => {
  it('names a reserve by its number', () => expect(paperName(scenario(), 'comp-0a1b2c3d4e5f-reserve-2')).toBe('Reserve 2'))
  it('does not mistake a primary batch named reserve-1 for a reserve', () => {
    const original = scenario()
    const network = { ...original.network, batches: [...original.network.batches, { ...original.network.batches[0], id: 'reserve-1', name: 'Reserve district' }] }
    expect(paperName(scenario({ network }), 'comp-0a1b2c3d4e5f-primary-reserve-1')).toBe('Reserve district paper')
  })
  it('names a primary by its batch', () => expect(paperName(scenario(), 'comp-0a1b2c3d4e5f-batch-sgr')).toBe('Selangor paper'))

  it('names every paper of a shared compilation the shared paper', () => {
    const shared = scenario()
    const compilation = { ...shared.compilation!, mode: 'shared' as const }
    expect(paperName(scenario({ compilation }), 'comp-0a1b2c3d4e5f-batch-sgr')).toBe('Shared paper')
  })

  it('names a form of a replacement compilation a replacement', () => {
    const state = { compilation_id: 'comp-0a1b2c3d4e5f', version: 2, replacement_ids: ['comp-99aa88bb77cc'] }
    expect(paperName(scenario({ state }), 'comp-99aa88bb77cc-batch-sgr')).toBe('Selangor replacement')
  })

  it('falls back to an unknown paper', () => expect(paperName(scenario(), 'comp-0a1b2c3d4e5f-batch-jhr')).toBe('Unknown paper'))
})

describe('scopeLabel', () => {
  const label = (type: Scope, id: string) => scopeLabel({ scope: { type, id } }, scenario())
  it('is unconfirmed without a scope', () => expect(scopeLabel({ scope: null }, scenario())).toBe('Unconfirmed'))
  it('names a storage site', () => expect(label('storage_site', 'vault-sgr-02')).toBe('Selangor vault 02'))
  it('names a batch by its paper', () => expect(label('batch', 'batch-sgr')).toBe('Selangor paper'))
  it('names a paper', () => expect(label('paper', 'comp-0a1b2c3d4e5f-reserve-1')).toBe('Reserve 1'))
  it('names a family', () => expect(label('family', 'demo.linear.001')).toBe('Question family demo.linear.001'))
  it('names an instance by its short id', () => expect(label('instance', 'item-3f9a1c0e5b7d2a4c6e81')).toBe('Question 3f9a1c0e5b7d2a4c6e81'))
  it('uses the kind and id without a scenario', () => expect(scopeLabel({ scope: { type: 'storage_site', id: 'vault-sgr-02' } })).toBe('Storage site vault-sgr-02'))
})

describe('questionLabel', () => {
  it('numbers a question on a primary paper', () => expect(questionLabel(scenario(), 'item-1b3d5f7a9c0e2b4d6f83')).toBe('Question 1 on the Selangor paper'))
  it('numbers a question on a reserve', () => expect(questionLabel(scenario(), 'item-0f2b4d6f8a0c2e4a6c38')).toBe('Question 2 on Reserve 1'))
  it('falls back to the short id', () => expect(questionLabel(scenario(), 'item-ffffffffffffffffffff')).toBe('Question ffffffffffffffffffff'))
})

describe('scenario helpers', () => {
  it('keeps the highest version of each family', () => {
    const latest = latestFamilies(scenario())
    expect(latest.map((f) => [f.family_id, f.version])).toEqual([['demo.linear.001', 2], ['demo.variation.001', undefined]])
  })

  it('counts candidates per batch and in total', () => {
    const data = scenario()
    expect(candidates(data.network.batches[0])).toBe(1160)
    expect(totalCandidates(data)).toBe(3560)
  })

  it('titles an objective in English and falls back to its id', () => {
    expect(objectiveTitle(scenario(), 'relations.variation')).toBe('Variation')
    expect(objectiveTitle(scenario(), 'geometry.circles')).toBe('geometry.circles')
  })
})

describe('timeAgo', () => {
  const now = new Date('2026-03-02T10:00:00Z')
  const at = (minutes: number) => new Date(now.getTime() - minutes * 60000).toISOString()

  it('names recent, minute, hour and older times', () => {
    vi.useFakeTimers()
    vi.setSystemTime(now)
    expect(timeAgo(at(0.2))).toBe('just now')
    expect(timeAgo(at(5))).toBe('5 min ago')
    expect(timeAgo(at(180))).toBe('3 h ago')
    expect(timeAgo(at(3 * 24 * 60))).toBe(new Date(at(3 * 24 * 60)).toLocaleDateString('en-MY', { day: 'numeric', month: 'short' }))
  })
})
