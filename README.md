# AntiBocor

A local-first prototype that compiles an isolated examination paper for every storage site, traces leaked evidence to the papers that carry it, and recovers only the centres that depend on the exposed content. **AI authors. Code verifies. Humans authorize. The system recovers.**

All data is synthetic. There is no authentication or access control: run it on localhost only and never load confidential papers, candidate data or real examination material.

## Start

Requirements: Python 3.12 with [uv](https://docs.astral.sh/uv/), Node.js 24 with pnpm, [Ollama](https://ollama.com/), and Docker with Compose v2. No other system tools are needed: OCR (RapidOCR on ONNX Runtime), PDF rendering (pypdfium2) and PDF typesetting (Typst) install as Python packages.

```sh
./manage.sh setup         # install locked dependencies and initialize an empty database
./manage.sh models pull   # download the configured local models into Ollama
./manage.sh dev           # start PostgreSQL, API and web on localhost
```

Open http://127.0.0.1:5173. The API reference (Scalar) is at http://127.0.0.1:8000/docs. `./manage.sh help` lists all commands. Normal setup and startup preserve existing scenarios; **Reset** in the header returns the current scenario to its preset and deletes its papers, drafts, incidents and evidence, keeping imported sources. `./manage.sh reset` recreates the whole database with only the quick scenario; stop the API first so the reset cannot bypass its write lock. Generated papers, uploaded evidence and newly imported original source files are stored under `artifacts/` (`ARTIFACT_DIR`) by SHA-256; imported source text and chunks remain in the local database. Original files from earlier imports were not retained retroactively. Imports that produce more than 200 chunks are rejected rather than truncated. `./manage.sh db-down` stops PostgreSQL and retains its database volume. Set `ANTIBOCOR_API_PORT` and `ANTIBOCOR_WEB_PORT` to use different development ports; use the same API port when checking status or resetting.

## Demonstration

The scenario selector in the header switches between scenarios, creates one from a synthetic preset (*Quick demonstration*, *School*, *State* with 9,000 candidates, *National* with 60,000, and the synthetic *20-question booklet*) and duplicates the current one; each scenario keeps its own papers, incidents and history. The steps below use the quick scenario.

1. **Control room** shows the synthetic network: three vaults, the batches of centres each supplies (3,560 candidates in total) and a separate reserve store. Compile from here or from the compiler; *Show shared-paper baseline* compiles one common paper for every batch to show what a single leak reaches without isolation.
2. **Compile** builds five papers from one blueprint (three primaries, two sealed reserves) with OR-Tools CP-SAT. The overlap matrix shows that no two papers share a question or a question family. Each paper has a Typst PDF with a QR code and a separate marking scheme. The booklet preset provides 20 questions across two bilingual sections and 60 seeded families for three independent papers. *Shared families allowed* and *Sealed reserves* are blueprint policy: a changed value is saved as a new blueprint version before compiling; raise *Sealed reserves* to see the compiler refuse an impossible request. Switch between isolated variants and the shared-paper baseline; papers mix written and multiple-choice questions, the same number of each on every paper, the uncalibrated fairness table marks structural imbalance between papers, the replay badge confirms the compile is reproducible, and each paper's *Validation* report, including any recovery replacement in use, can be downloaded as JSON.
3. **Detect** accepts a photo, screenshot, PDF or text, or fills a synthetic leaked photo (a cropped question without its code) or leaked message (a question retyped in a chat) from the compiled papers with one click on a sample icon. The same icons prefill the Studio curriculum import, the network CSV and the Recovery sitting and lead times. Every step streams as an AG-UI event. Photos are read twice or three times: as received and as a derived copy with perspective, rotation and lighting corrected (*Show original* toggles them); the upload itself is never changed. Code, wording, numbers, equations and semantic rank are fused into a lead such as *Lead: the whole Sabah paper*, with the matching lines highlighted on the image, or the analysis abstains and says why. The examiner chooses the confirmed scope; each option shows how many candidates it affects.

   Historical papers are searched separately from papers in use, without automatically assigning historical batches to the current sitting. The bounded search covers up to 25 historical papers; beyond that it explicitly reports an incomplete search instead of presenting partial results as complete.
4. **Recover** shows who depends on the exposure next to the shared-paper baseline. Content that may also be exposed is listed apart as *Uncertain related exposure* and is not counted: for the Sabah photo, question family `demo.variation.003` on the Selangor paper has the *Same arithmetic structure, different wording*. *Include in confirmed scope* adds it, and Selangor's 1,640 candidates join the affected count. Before the sitting, activate an eligible sealed reserve or compile a replacement with the shared compiler (*Compile preview*, then *Apply replacement*). After the sitting, the engine reports the resit scope for the authority to decide. To compile a resit paper, the examiner supplies its paper code and start/end times in Malaysia time; the replacement PDF uses that window while historical manifests remain unchanged. If active papers have different sitting windows, the timing of newly uploaded evidence is marked undetermined for review. When independent families run out, it stops and links to the Studio.
5. **Author** shows how many independent families each objective has against the papers that need them. Choose the curriculum source next to *Draft a new family*; under *Curriculum sources* you can import a curriculum PDF such as the KSSM DSKP locally with its attribution, and it is split into one chunk per learning standard. *Draft a new family* retrieves the closest curriculum chunks with BGE-M3 and lexical matching (`ollama pull bge-m3` is required), then asks the local model to author a question. For numeric linear questions, guided authoring supports finding an item count from a unit price, fixed fee and total; for numeric direct variation it supports finding a unit price from a quantity and total. The model interprets the brief and writes bilingual wording while code constructs the maths. Other formats and objectives use the general authoring path. Unsupported guided briefs are recorded as failed drafts. Code validates the result and the review surface arrives as an A2UI activity over AG-UI; an examiner must check the interpretation and wording. In the examiner review below it, edit the wording, a parameter range, a derived expression or the relation; *Resample* shows new instances of the unsaved edit without a model call, *Save and re-check* stores a new version and runs every check again (the review surface refreshes), and *Approve family* approves the current version once it passes. If the scenario, source or approved inventory changes while a draft is being generated, the run is rejected and must be started again. An approved family immediately restores recovery capacity.

A full loop for judges: compile → sample leaked photo icon → *Analyse evidence* → *Everything in this storage site* → *Activate reserve*; then confirm a family leak on another paper and compile a replacement; a second family leak in the same objective exhausts the inventory and sends you to the Studio.

## How to verify

The Compile page also lets you edit and check blueprint sections and explore hypothetical exposures without changing incidents or issued papers. Exposure comparisons use an existing compatible shared-paper baseline; replacement feasibility is computed only when requested. The policy comparison runs the real solver against the current inventory without issuing its hypothetical papers, and reports when it cannot find a result within its limits.

Every line runs from the repository root. Database vector caches reuse curriculum and question embeddings by model tag, model weights digest and text hash; replacing weights under the same tag creates a new cache entry. Generated artifacts are stored by content hash. Builds and tests run again each time; their results are not cached. Evaluations write timestamped output under `artifacts/evals/` by default, preserving checked-in historical reports; pass `--output PATH` to choose another destination.

The database must be running (`./manage.sh db-up`). `./manage.sh test` runs pytest in parallel (`-n auto`, one worker per core, each with its own temporary database that it creates and drops; extra pytest arguments such as `-n 4` or `-n 0` are appended), and the browser tests recreate one per API port, so neither touches the app's data.

```sh
./manage.sh test                # backend and frontend tests; isolated test database
./manage.sh check               # API imports, frontend types and production build
./manage.sh browser-install     # once, before the first browser run
./manage.sh e2e                 # isolated browser tests with fake Ollama
./manage.sh eval containment    # containment comparison, no model
./manage.sh eval studio-gates   # deterministic Studio gate cases, no model
./manage.sh eval forensics      # OCR and bge-m3; about 5 min
./manage.sh eval forensics-holdout # independent-seed synthetic text and conflict cases
./manage.sh eval local-first    # live draft and two forensic runs; 1–10 min
./manage.sh eval studio         # 8 live drafts; 20–40 min on CPU
./manage.sh eval network-scale  # compiler on generated networks, no model or database; about 3 min
```

See [implementation decisions](docs/decisions.md) and [evaluation notes](docs/evaluation.md). The product brief is [HANDOFF.md](HANDOFF.md).

Embeddings use the local Ollama BGE-M3 model by default. If it is unavailable, explicitly mapped standards remain available through lexical retrieval; unmapped coverage abstains. An experimental ONNX CPU provider can be selected with `EMBEDDING_PROVIDER=onnx` after running `./manage.sh embeddings pull` to download approximately 2.3 GB of model assets. ONNX inference has been smoke-tested, but its retrieval quality and automatic coverage have not been calibrated. Forensics reports semantic retrieval as unavailable when the selected provider cannot run.
