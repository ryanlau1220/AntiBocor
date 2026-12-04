import { useSyncExternalStore } from 'react'
import { INITIAL, LocalAiAdapter } from './adapter'
import { requestPersistence } from './capability'
import { browserHost } from './host'
import { mockHost } from './mock-host'
import type { ClientGenerationRequest, ClientGenerationResult, Snapshot } from './types'

let adapter: LocalAiAdapter | undefined
/** Created on first client use. */
export function localAi() {
  adapter ??= new LocalAiAdapter(import.meta.env.VITE_LOCAL_AI_HOST === 'mock' ? mockHost : browserHost)
  return adapter
}

export type LocalAi = Snapshot & typeof actions

const subscribe = (listener: () => void) => localAi().subscribe(listener)

/** Stable across renders, so they are safe in effect dependencies. */
const actions = {
  /** Probes the browser and the cache without downloading anything. */
  check: () => localAi().check(),
  /** Asks for persistent storage first, then downloads and loads the model. Call from a click. */
  prepare: async () => { await requestPersistence(); await localAi().prepare() },
  cancel: () => localAi().cancel(),
  unload: () => localAi().dispose(),
  clearCache: () => localAi().clearCache(),
  generate: (request: ClientGenerationRequest, signal: AbortSignal): Promise<ClientGenerationResult> => localAi().generate(request, signal),
}

/** The browser's local model: its state and the only calls the Studio wiring needs (`generate`, `cancel`). */
export function useLocalAi(): LocalAi {
  const snapshot = useSyncExternalStore(subscribe, () => localAi().getSnapshot(), () => INITIAL)
  return { ...snapshot, ...actions }
}
