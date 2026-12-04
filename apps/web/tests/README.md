# Browser tests

From `apps/web`, install dependencies with `pnpm install`, install Chromium with `pnpm exec playwright install chromium`, and run `pnpm test:e2e`. The API's Python environment must already be installed in `apps/api/.venv` using the repository setup instructions.

Ports come from `E2E_API_PORT` (default 18000) and `E2E_WEB_PORT` (default 15173); the fake model listens on the API port + 1. All three must be free, so several checkouts can run the suite at once, for example `E2E_API_PORT=18110 E2E_WEB_PORT=15110 pnpm exec playwright test`.

The suite starts its own servers: `fake-ollama.mjs`, the API on its own PostgreSQL database `antibocor_e2e_<api port>`, recreated for every run on the server from `infra/compose.yaml` (from the repository root, start it with `./manage.sh db-up`), with papers and evidence under `/tmp/antibocor-e2e-<api port>-artifacts`, and Vite. It never touches the normal demo database or a real Ollama. The fake model answers `/v1/chat/completions` (the OpenAI-compatible endpoint the Studio agent uses) with one fixed, valid variation proposal that cites the first source its prompt lists, `/api/embed` with deterministic hashed bag-of-words vectors, `/api/show` with a fake weights digest and `/api/tags` with no models, and counts calls at `GET /__calls`.

Before any spec, the `warmup` project (`warmup.setup.ts`) loads `/`, `/compile`, `/forensics`, `/recovery` and `/studio` once, because a cold Vite dev server compiles each route on its first visit. Running a single spec file still runs the warm-up first. Tests time out after 180 s and assertions after 15 s, since the suite runs real OCR, CP-SAT and PDF rendering on a shared CPU.

- `a2ui.spec.ts` (two tests) mocks the Studio authoring stream and checks that a valid A2UI tree renders as read-only text and that an unsupported component is refused.
- `compile.spec.ts` (two tests) compiles the shared-paper baseline, then independent variants and a replay, with multiple-choice options, the fairness table and a paper's validation dialog; and opens the validation dialog of a replacement paper applied after a confirmed family leak.
- `full-loop.spec.ts` imports a text source, drafts a family from it with the fake model through the real AG-UI run, edits, approves and compiles it, traces a pasted chat message to question 1 on the Selangor paper, confirms its family with a double click (two requests, one confirmation), compiles and applies a replacement with the apply request duplicated at the network level, retries both requests through the API, and fetches the replacement paper's PDF.
- `photo-inclusion.spec.ts` analyses the upside-down Sabah desk photo (derived copy and fused lead *the whole Sabah paper*), confirms the batch, includes the uncertain structure twin on the Selangor paper, which adds Selangor's centres, and checks that the replacement is refused for lack of independent families, with a link to author one.
- `recovery.spec.ts` compiles papers, analyses the synthetic *cropped question, code cut off* with real RapidOCR, confirms *Everything in this storage site*, activates a sealed reserve and fetches the new paper's PDF.
- `studio.spec.ts` drafts a family with the fake model, resamples and saves an edit, saves a failing edit (approval disabled), fixes it, approves it and checks that the inventory lists it and that the model was called exactly once.

Vitest unit tests for UI logic live in `src/**/*.test.ts` and run with `pnpm test`. OCR quality and real local-model authoring are measured by the scripts in `evals/`, not here.
