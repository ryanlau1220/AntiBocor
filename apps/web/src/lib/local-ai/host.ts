import { APP_CONFIG, ARTIFACT } from './artifact'
import type { Host, Engine } from './adapter'
import { browserEnvironment, probeCapability, readStorage } from './capability'

const LOCK = 'antibocor-local-ai'

/** Cache names WebLLM 0.2.82 writes (`webllm/model`, `webllm/config`, `webllm/wasm`). Entries are keyed by URL. */
async function purgeOtherRevisions() {
  const keep = [APP_CONFIG.model_list[0].model, APP_CONFIG.model_list[0].model_lib]
  for (const name of (await caches.keys()).filter((n) => n.startsWith('webllm/'))) {
    const cache = await caches.open(name)
    for (const request of await cache.keys()) if (!keep.some((prefix) => request.url.startsWith(prefix))) await cache.delete(request)
  }
}

/**
 * Whole-model presence check without loading WebLLM (a 6 MB chunk): tensor-cache.json lists every weight shard, and all must be cached.
 * Same logic as the library's hasModelInCache, which it would otherwise be imported for on every page.
 */
export async function isModelCached(cacheStorage: Pick<CacheStorage, 'open'> = caches, base: string = APP_CONFIG.model_list[0].model): Promise<boolean> {
  const cache = await cacheStorage.open('webllm/model')
  const manifest = await cache.match(new URL('tensor-cache.json', base).href)
  if (!manifest) return false
  const { records } = (await manifest.json()) as { records: { dataPath: string }[] }
  const present = await Promise.all(records.map(async (r) => Boolean(await cache.match(new URL(r.dataPath, base).href))))
  return present.every(Boolean)
}

/** The browser implementation. WebLLM and the worker are imported only when the user prepares the model, never during SSR or page load. */
export const browserHost: Host = {
  probe: () => probeCapability(browserEnvironment()),
  storage: readStorage,
  hasCache: () => isModelCached(),
  deleteCache: async () => (await import('@mlc-ai/web-llm')).deleteModelAllInfoInCache(ARTIFACT.id, APP_CONFIG),
  now: () => performance.now(),
  async acquireLock() {
    if (!navigator.locks) return () => undefined
    return new Promise((resolve) => {
      void navigator.locks.request(LOCK, { ifAvailable: true }, (lock) => {
        if (!lock) return resolve(null)
        return new Promise<void>((held) => resolve(held))
      })
    })
  },
  async createEngine(onProgress, onCrash) {
    const { CreateWebWorkerMLCEngine } = await import('@mlc-ai/web-llm')
    const worker = new Worker(new URL('./worker.ts', import.meta.url), { type: 'module' })
    const crashed = new Promise<never>((_, reject) => {
      worker.addEventListener('error', (event) => {
        const message = event.message || 'The model worker stopped.'
        reject(new Error(message))
        onCrash(message)
      })
    })
    crashed.catch(() => undefined)
    try {
      const engine = await Promise.race([
        CreateWebWorkerMLCEngine(worker, ARTIFACT.id, { appConfig: APP_CONFIG, initProgressCallback: onProgress }),
        crashed,
      ])
      await purgeOtherRevisions().catch(() => undefined)
      return {
        chat: engine.chat as unknown as Engine['chat'],
        interruptGenerate: () => engine.interruptGenerate(),
        unload: async () => { await engine.unload().catch(() => undefined); worker.terminate() },
      }
    } catch (error) {
      worker.terminate()
      throw error
    }
  },
}
