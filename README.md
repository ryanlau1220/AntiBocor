# AntiBocor

A local-first prototype that compiles an isolated examination paper for every storage site, traces leaked evidence to the papers that carry it, and recovers only the centres that depend on the exposed content. **AI authors. Code verifies. Humans authorize. The system recovers.**

All data is synthetic. There is no authentication or access control: run it on localhost only and never load confidential papers, candidate data or real examination material.

## Start

Requirements: Python 3.12 with [uv](https://docs.astral.sh/uv/), Node.js 24 with pnpm, [Ollama](https://ollama.com/), and Docker with Compose v2. No other system tools are needed: OCR (RapidOCR on ONNX Runtime), PDF rendering (pypdfium2) and PDF typesetting (Typst) install as Python packages.

```sh
cp .env.example .env      # local database credentials; .env is never committed
infra/setup.sh            # starts PostgreSQL 17 with pgvector in Docker on 127.0.0.1:5433, applies the migrations, seeds the synthetic scenario
ollama pull qwen3:8b      # Studio authoring; set OLLAMA_MODEL to try another local model
ollama pull bge-m3        # multilingual retrieval in the Studio (required) and semantic matching in forensics
cd apps/api
uv run uvicorn antibocor.api.main:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```sh
cd apps/web
pnpm install --frozen-lockfile
pnpm dev
```

Open http://127.0.0.1:5173. The API documentation is at http://127.0.0.1:8000/docs. **Reset** in the header or `infra/setup.sh` restores the seeded scenario, and `/api/health` reports whether the database is reachable and migrated. Generated papers and uploaded evidence are stored under `artifacts/` (`ARTIFACT_DIR`) by SHA-256. `docker compose -f infra/compose.yaml down` stops the database; `down -v` deletes it.

## Demonstration

1. **Control room** shows the synthetic network: three vaults, the batches of centres each supplies (3,560 candidates in total) and a separate reserve store. Compile from here or from the compiler; *Show shared-paper baseline* compiles one common paper for every batch to show what a single leak reaches without isolation.
2. **Compile** builds five papers from one blueprint (three primaries, two sealed reserves) with OR-Tools CP-SAT. The overlap matrix shows that no two papers share a question or a question family. Each paper has a Typst PDF with a QR code and a separate marking scheme. Set *Shared families allowed* or *Sealed reserves* to see the compiler refuse an impossible request. Switch between isolated variants and the shared-paper baseline; papers mix written and multiple-choice questions, the same number of each on every paper, the uncalibrated fairness table marks structural imbalance between papers, the replay badge confirms the compile is reproducible, and each paper's *Validation* report, including any recovery replacement in use, can be downloaded as JSON.
3. **Detect** accepts a photo, screenshot, PDF or text, or generates synthetic evidence from the compiled papers: an upside-down phone photo of a page, a cropped question without its code, a question with a thumb over the numbers, a WhatsApp forward, a Threads post showing two papers, a question retyped in a chat and an unrelated viral image. Every step streams as an AG-UI event. Photos are read twice or three times: as received and as a derived copy with perspective, rotation and lighting corrected (*Show original* toggles them); the upload itself is never changed. Code, wording, numbers, equations and semantic rank are fused into a lead such as *Lead: the whole Sabah paper*, with the matching lines highlighted on the image, or the analysis abstains and says why. The examiner chooses the confirmed scope; each option shows how many candidates it affects.
4. **Recover** shows who depends on the exposure next to the shared-paper baseline. Content that may also be exposed is listed apart as *Uncertain related exposure* and is not counted: for the Sabah photo, question family `demo.variation.003` on the Selangor paper has the *Same arithmetic structure, different wording*. *Include in confirmed scope* adds it, and Selangor's 1,640 candidates join the affected count. Before the sitting, activate an eligible sealed reserve or compile a replacement with the shared compiler (*Compile preview*, then *Apply replacement*). After the sitting, the engine reports the resit scope for the authority to decide. When independent families run out, it stops and links to the Studio.
5. **Author** shows how many independent families each objective has against the papers that need them. Choose the curriculum source next to *Draft a new family*; under *Curriculum sources* you can import a curriculum PDF such as the KSSM DSKP locally with its attribution, and it is split into one chunk per learning standard. *Draft a new family* retrieves the closest curriculum chunks with BGE-M3 and lexical matching (`ollama pull bge-m3` is required), then asks the local model for a family in the typed expression language; code validates it and the review surface arrives as an A2UI activity over AG-UI. In the examiner review below it, edit the wording, a parameter range, a derived expression or the relation; *Resample* shows new instances of the unsaved edit without a model call, *Save and re-check* stores a new version and runs every check again (the review surface refreshes), and *Approve family* approves the current version once it passes. An approved family immediately restores recovery capacity.

A full loop for judges: compile → *Cropped question, code cut off* → *Everything in this storage site* → *Activate reserve*; then confirm a family leak on another paper and compile a replacement; a second family leak in the same objective exhausts the inventory and sends you to the Studio.

## How to verify

Every line runs from the repository root.

The database must be running (`infra/setup.sh`). pytest creates and drops its own database for each session, and the browser tests recreate one per API port, so neither touches the app's data.

```sh
(cd apps/api && uv run pytest -q)                        # backend tests
(cd apps/web && pnpm test)                               # Vitest unit tests for UI logic
(cd apps/web && pnpm typecheck && pnpm build)            # types and production build
(cd apps/web && pnpm exec playwright install chromium)   # once, before the first browser run
(cd apps/web && pnpm exec playwright test)               # browser tests with their own API, web server and fake model (ports 18000, 15173, 18001; E2E_API_PORT and E2E_WEB_PORT change them)
apps/api/.venv/bin/python evals/containment.py           # containment comparison, no model
apps/api/.venv/bin/python evals/studio_gates.py          # Studio gates on known-good and known-bad proposals, no model
apps/api/.venv/bin/python evals/forensics.py             # forensic dataset with OCR and bge-m3, caching stem vectors in the database (about 5 min)
apps/api/.venv/bin/python evals/local_first.py           # local-first benchmark with qwen3:8b and bge-m3: one live draft, two forensic runs (1-10 min)
(cd apps/api && uv run python ../../evals/studio.py)     # Studio authoring with qwen3:8b, 8 live drafts (20-40 min on CPU)
```

See [implementation decisions](docs/decisions.md) and [evaluation notes](docs/evaluation.md). The product brief is [HANDOFF.md](HANDOFF.md).
