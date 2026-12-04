import { describe, expect, it } from 'vitest'
import { APP_CONFIG, ARTIFACT } from './artifact'
import { isModelCached } from './host'

describe('pinned artifact', () => {
  // WebLLM's ESM build touches `location` at import; a stub is enough because nothing here runs the engine.
  it('matches the installed WebLLM registry entry apart from the pinned revisions', async () => {
    Object.assign(globalThis, { location: { href: 'http://localhost/' } })
    const { prebuiltAppConfig, modelVersion } = await import('@mlc-ai/web-llm')
    const registry = prebuiltAppConfig.model_list.find((m) => m.model_id === ARTIFACT.id)!
    const pinned = APP_CONFIG.model_list[0]
    expect(registry).toBeDefined()
    expect(pinned.model_id).toBe(registry.model_id)
    expect(pinned.vram_required_MB).toBe(registry.vram_required_MB)
    expect(pinned.overrides).toEqual(registry.overrides)
    expect(registry.model).toBe(`https://huggingface.co/mlc-ai/${ARTIFACT.id}`)
    expect(pinned.model).toBe(`${registry.model}/resolve/${ARTIFACT.revision}/`)
    expect(pinned.model_lib.split('/web-llm-models/')[1]).toBe(registry.model_lib.split('/web-llm-models/')[1])
    expect(pinned.model_lib.split('/web-llm-models/')[1].startsWith(modelVersion)).toBe(true)
    expect(pinned.model_lib).toContain(ARTIFACT.libraryRevision)
    expect(ARTIFACT.runtime).toBe(`web-llm@${(await import('@mlc-ai/web-llm/package.json', { with: { type: 'json' } })).default.version}`)
  })
})

describe('isModelCached', () => {
  const base = 'https://example.test/model/'
  const store = (urls: string[]) => ({ open: async () => ({ match: async (u: string) => (urls.includes(u) ? new Response(u.endsWith('tensor-cache.json') ? JSON.stringify({ records: [{ dataPath: 'a.bin' }, { dataPath: 'b.bin' }] }) : 'x') : undefined) }) }) as unknown as CacheStorage
  it('needs the manifest and every shard it lists', async () => {
    expect(await isModelCached(store([]), base)).toBe(false)
    expect(await isModelCached(store([`${base}tensor-cache.json`, `${base}a.bin`]), base)).toBe(false)
    expect(await isModelCached(store([`${base}tensor-cache.json`, `${base}a.bin`, `${base}b.bin`]), base)).toBe(true)
  })
})
