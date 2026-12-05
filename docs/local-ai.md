# Browser-local AI (WebLLM)

Status: the experimental browser executor has been exercised in native Windows Chrome on an AMD WebGPU adapter. Its cached benchmark passed schema and timing checks after narrowly handling WebLLM's documented empty thinking prefix; independent examiner quality review and a reliable model-only GPU memory measurement remain open. Semantic mismatches were observed in a broader development screen, so browser authoring is not the default. See [evaluation](evaluation.md#native-windows-webgpu-authoring-5-december-2026).

## Pinned artifact (verified against the installed package)

Source of truth: `prebuiltAppConfig` of `@mlc-ai/web-llm` **0.2.82** (exact version in `package.json`), `modelVersion` `v0_2_80`. `src/lib/local-ai/artifact.test.ts` fails if the pinned record drifts from the installed registry.

| Field | Value |
| --- | --- |
| model_id | `Qwen3-4B-q4f16_1-MLC` (present in the registry; `low_resource_required: true`) |
| Weights | `mlc-ai/Qwen3-4B-q4f16_1-MLC` pinned to commit `a5c9fab855e3ccbdfed2e7e69683d75f30332161` (registry points at the moving `main`) |
| Compiled library | `Qwen3-4B-q4f16_1-ctx4k_cs1k-webgpu.wasm`, pinned to `binary-mlc-llm-libs` commit `6ed5b97c37f4cdc49d1a8044a339db5588176d7e` (registry: `main`) |
| Context window | 4096 (registry override) |
| `vram_required_MB` | 3431.59, the library authors' estimate, not a measurement |
| Download | 83 files, 2.28 GB (Hugging Face tree API at the pinned commit) |
| Quantization | q4f16_1 (needs the `shader-f16` adapter feature; no `required_features` is declared in the registry, so the probe states it) |
| License | Base model `Qwen/Qwen3-4B`: Apache-2.0 (Hugging Face metadata). The MLC conversion repo declares none; WebLLM is Apache-2.0 |
| Cache key | The pinned URLs. A new revision is a new cache entry; loading does not delete other revisions. |

Other models: the registry contains Qwen3 0.6B/1.7B/4B/8B, Qwen2.5, Llama 3.2, Phi 3.5, Gemma 2 and others. It contains **no Qwen3.5 entry**, so Qwen3.5 4B is not evaluated (an ONNX or GGUF artifact is not an MLC artifact, and no conversion was attempted). `Qwen3-8B-q4f16_1-MLC` exists (5695.78 MB estimate, `low_resource_required: false`) and is an optional later comparison, not wired. Transformers.js and wllama were not evaluated; nothing found so far requires a second runtime.

## How it works

- `src/lib/local-ai/worker.ts` hosts WebLLM's `WebWorkerMLCEngineHandler`; `host.ts` creates it with `CreateWebWorkerMLCEngine`. WebLLM is imported dynamically on Prepare only, so SSR and first load touch no GPU global. `isModelCached` reads WebLLM's `webllm/model` cache directly, so pages do not load the 6 MB library just to show status.
- `adapter.ts` (`LocalAiAdapter`) owns the lifecycle: one engine, one generation, 1024-token and 8000-character bounds, timeout (the earlier of request expiry and 180 s), cancellation by `AbortSignal` or `cancel()` (`interruptGenerate`, documented to leave the engine usable), disposal (`unload` and worker terminate). `generate(request, signal)` implements SPRINT contract 2 and never rejects; failures come back as `error: "<code>: message"`. Truncation (`finish_reason: length`) is an error, not a result.
- Device loss, out-of-memory, unknown errors and worker crash dispose the engine and put the adapter in `failed`; nothing continues on a stale engine. A page reload kills the worker; state restarts at `unchecked`. Request expiry is checked on entry.
- Tab contention: an exclusive Web Lock (`antibocor-local-ai`, `ifAvailable`) is held while the model is loaded; a second tab gets an explicit `other-tab` message.
- Storage: `navigator.storage.estimate()` is shown; `persist()` is requested from the Prepare click. Quota failure, failed download and device problems have distinct messages. Cache removal uses WebLLM's `deleteModelAllInfoInCache`.
- Thinking: requests send `extra_body: { enable_thinking: false }` (documented for Qwen3 in WebLLM) together with the JSON schema grammar, so the output budget is not spent on reasoning.
- No cross-origin isolation headers are added: WebLLM does not need them, and `measureUserAgentSpecificMemory` is therefore unavailable (see memory below).
- The Studio offers an explicitly experimental browser executor alongside the existing Ollama path. `runBrowserAuthoring` sends the server's staged requests to `useLocalAi().generate`, submits each raw result through the generated API client, and opens the saved draft for examiner review. Server preparation and validation arrive as AG-UI events; local generation is shown separately. The server uses the configured Ollama or optional ONNX embedding provider; explicitly mapped standards can also use lexical retrieval when embeddings are unavailable. ONNX retrieval quality has not been calibrated. Browser execution has not yet passed independent quality and memory acceptance and is not the default.

## Repeating WG-01 in native Windows Chrome

On 5 December, PowerShell's web request timed out for both the isolated WSL server and the existing app, but Windows `curl.exe --noproxy '*'` reached both successfully. Check local proxy settings if a browser cannot open localhost. Mock browser tests are not GPU evidence.

1. In WSL: `cd apps/web && pnpm dev` (and the API if you also want the app). Open `http://localhost:5173/dev/local-ai` in **Windows Chrome** (not headless, not WSL). It must be `localhost`, a secure context. The route renders nothing in a production build.
2. Close other GPU-heavy applications. Open Chrome Task Manager (Shift+Esc) and Windows Task Manager, Performance, GPU (Dedicated and Shared GPU memory).
3. Cold run: DevTools, Application, Storage, "Clear site data" for `localhost:5173`. Click **Run benchmark** (3 rounds; the first case is a warm-up that pays shader compilation). Watch the GPU memory graph and note the peak Dedicated + Shared value and the Chrome Task Manager "GPU Process" and tab memory peaks.
4. **Download JSON**; rename `cold-…json`. Edit `memory.peakGpuMemoryMB` by hand with your reading and add Chrome version and driver.
5. Cached run: reload the page (do not clear storage), run again, save as `warm-…json`. Its `phases.cachedBefore` must be `true`; `initMs` is then the cached initialisation including shader compilation.
6. Optional: repeat with the tab in the background for a minute, and with a second tab to confirm the "another tab" message.
7. Attach both files. Fields: `phases.initMs` (cold = download + load; `storageAfter - storageBefore` approximates bytes written; `phases.progress` shows when download ended), per-case `ttftMs`, `prefillTokensPerSecond`, `decodeTokensPerSecond`, `wallMs`, `schemaValid`, `reasoningText`, `truncated`, `error`; `responsiveness` (long tasks and maximum frame gap); `verdicts`.

The page cannot see GPU memory. `performance.memory` (JS heap) is reported when Chrome offers it. Peak memory is never inferred from model size or storage quota.

### Go/no-go thresholds (all must hold on the owner's machine)

| Criterion | Threshold |
| --- | --- |
| Schema-valid rate (warmed cases, no reasoning text, no truncation) | 100% |
| Median wall time of a warmed single stage | ≤ 60 s |
| Median decode rate | ≥ 10 tokens/s (playground, unconstrained: 21.3) |
| Longest main-thread long task while generating | ≤ 200 ms |
| Peak GPU memory (owner-measured) | ≤ 6000 MB |
| Errors (device loss, out-of-memory, worker crash) | 0 |

The report's `decision` is always `pending-owner-review`; criteria with no measurement are `null`, never a pass. Quality is not judged by this harness: schema validity says nothing about whether a context is good, and server gates plus examiner review still apply.

Benchmark cases use representative intent and wording schemas with synthetic prompts. Real acceptance must also test the current server-issued schemas in `apps/api/antibocor/studio/pipeline.py`. Unsupported schema keywords or invalid output appear as `parsed: false` / `schemaValid: false` with the raw `text` kept.

## Tests

`pnpm test` covers adapter lifecycle, capability, registry pinning, benchmark scoring and staged orchestration with fake engines. `tests/local-ai.spec.ts` uses a production build with `VITE_LOCAL_AI_HOST=mock`: the mock downloads nothing and returns fixed test fixtures with an explicit `mock` runtime identity. The mock is absent from builds without that variable. This does not measure WebGPU or generated content quality.
