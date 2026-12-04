import { ARTIFACT } from './artifact'
import type { StorageState, UnsupportedReason } from './types'

type GpuAdapter = { features: Iterable<string> & { has(name: string): boolean }; limits: { maxStorageBufferBindingSize: number; maxBufferSize: number } }
export type Environment = {
  isSecureContext: boolean
  hasWorker: boolean
  gpu?: { requestAdapter(): Promise<GpuAdapter | null> }
}
export type Capability =
  | { supported: true; features: string[]; limits: { maxStorageBufferBindingSize: number; maxBufferSize: number } }
  | { supported: false; reason: UnsupportedReason }

/** Largest single buffer the 4096-token configuration binds is well below 2 GiB; the library's own check is authoritative at load. */
const MIN_STORAGE_BUFFER = 1 << 30

export function browserEnvironment(): Environment {
  return { isSecureContext: window.isSecureContext, hasWorker: typeof Worker !== 'undefined', gpu: (navigator as Navigator & { gpu?: Environment['gpu'] }).gpu }
}

/** Reads only what the model needs: adapter features and two limits. No vendor, architecture or device strings are collected. */
export async function probeCapability(env: Environment): Promise<Capability> {
  if (!env.isSecureContext) return { supported: false, reason: 'insecure-context' }
  if (!env.hasWorker) return { supported: false, reason: 'no-worker' }
  if (!env.gpu) return { supported: false, reason: 'no-webgpu' }
  const adapter = await env.gpu.requestAdapter().catch(() => null)
  if (!adapter) return { supported: false, reason: 'no-adapter' }
  const features = [...adapter.features]
  if (ARTIFACT.requiredFeatures.some((f) => !adapter.features.has(f))) return { supported: false, reason: 'no-shader-f16' }
  const { maxStorageBufferBindingSize, maxBufferSize } = adapter.limits
  if (maxStorageBufferBindingSize < MIN_STORAGE_BUFFER) return { supported: false, reason: 'buffer-limit' }
  return { supported: true, features, limits: { maxStorageBufferBindingSize, maxBufferSize } }
}

export async function readStorage(): Promise<StorageState> {
  if (typeof navigator === 'undefined' || !navigator.storage) return { usage: null, quota: null, persisted: null }
  const estimate = await navigator.storage.estimate().catch(() => ({}) as StorageEstimate)
  const persisted = await navigator.storage.persisted?.().catch(() => null)
  return { usage: estimate.usage ?? null, quota: estimate.quota ?? null, persisted: persisted ?? null }
}

/** Persistence must be requested from a window, after a user action. Browsers may decline without a prompt. */
export async function requestPersistence(): Promise<boolean> {
  return (await navigator.storage?.persist?.().catch(() => false)) ?? false
}
