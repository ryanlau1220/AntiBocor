import type { AppConfig, ModelRecord } from '@mlc-ai/web-llm'

/**
 * The one tested configuration. Values were read from `prebuiltAppConfig` of @mlc-ai/web-llm 0.2.82 (model_id, vram, context override)
 * and pinned beyond it: the weights to a Hugging Face commit and the compiled library to a binary-mlc-llm-libs commit, so the browser
 * cache key (the full URL) changes whenever either artifact changes and a moving `main` can never replace a measured model.
 */
export const ARTIFACT = {
  id: 'Qwen3-4B-q4f16_1-MLC',
  name: 'Qwen3 4B',
  quantization: 'q4f16_1',
  runtime: 'web-llm@0.2.82',
  revision: 'a5c9fab855e3ccbdfed2e7e69683d75f30332161',
  libraryRevision: '6ed5b97c37f4cdc49d1a8044a339db5588176d7e',
  baseModel: 'Qwen/Qwen3-4B',
  license: 'Apache-2.0',
  contextWindow: 4096,
  /** Sum of the 83 files at the pinned revision (Hugging Face tree API): 2.28 GB. */
  downloadBytes: 2_279_167_154,
  /** `vram_required_MB` in the registry; an estimate by the library authors, not a measurement made here. */
  vramRequiredMB: 3431.59,
  /** q4f16 kernels need half-precision shaders. */
  requiredFeatures: ['shader-f16'],
} as const

const record: ModelRecord = {
  model: `https://huggingface.co/mlc-ai/${ARTIFACT.id}/resolve/${ARTIFACT.revision}/`,
  model_id: ARTIFACT.id,
  model_lib: `https://raw.githubusercontent.com/mlc-ai/binary-mlc-llm-libs/${ARTIFACT.libraryRevision}/web-llm-models/v0_2_80/Qwen3-4B-q4f16_1-ctx4k_cs1k-webgpu.wasm`,
  vram_required_MB: ARTIFACT.vramRequiredMB,
  low_resource_required: true,
  overrides: { context_window_size: ARTIFACT.contextWindow },
}

/** Cache API, not IndexedDB: the library's better-tested backend. Entries are keyed by the pinned URLs above. */
export const APP_CONFIG: AppConfig = { model_list: [record], useIndexedDBCache: false }

/** Prompt and output bounds, chosen so prompt + output stays inside the 4096-token context window. */
export const LIMITS = { promptChars: 8000, maxTokens: 1024, generationMs: 180_000 } as const

export const formatGigabytes = (bytes: number) => `${(bytes / 1e9).toFixed(1)} GB`
