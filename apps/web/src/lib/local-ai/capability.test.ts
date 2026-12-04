import { describe, expect, it } from 'vitest'
import { probeCapability, type Environment } from './capability'

const adapter = (features: string[], maxStorageBufferBindingSize = 2 ** 31) => ({ features: new Set(features), limits: { maxStorageBufferBindingSize, maxBufferSize: 2 ** 32 } })
const env = (patch: Partial<Environment> = {}): Environment => ({ isSecureContext: true, hasWorker: true, gpu: { requestAdapter: async () => adapter(['shader-f16']) }, ...patch })

describe('probeCapability', () => {
  it('accepts an adapter with half-precision shaders and a large storage binding', async () => {
    expect(await probeCapability(env())).toMatchObject({ supported: true, features: ['shader-f16'] })
  })
  it.each([
    ['insecure-context', env({ isSecureContext: false })],
    ['no-worker', env({ hasWorker: false })],
    ['no-webgpu', env({ gpu: undefined })],
    ['no-adapter', env({ gpu: { requestAdapter: async () => null } })],
    ['no-adapter', env({ gpu: { requestAdapter: async () => { throw new Error('blocked') } } })],
    ['no-shader-f16', env({ gpu: { requestAdapter: async () => adapter([]) } })],
    ['buffer-limit', env({ gpu: { requestAdapter: async () => adapter(['shader-f16'], 2 ** 27) } })],
  ] as const)('reports %s', async (reason, environment) => {
    expect(await probeCapability(environment)).toEqual({ supported: false, reason })
  })
})
