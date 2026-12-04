# AntiBocor — Implementation Handoff

**Status:** Product concept and baseline stack approved; implementation and benchmarks not yet verified.  
**Competition:** ATOX × TAMAPUSC Malaysia AI Hackathon 2026, 4–6 December, MYT.  
**Recommended track:** Education, Skills & Employment (confirm eligibility at briefing).  
**Category:** Verified Assessment Compiler & Examination Resilience Platform.  
**Tagline:** Protect the paper. Protect the future.  
**Principle:** AI authors. Code verifies. Humans authorize. The system recovers.

## 1. Mission and decision authority

Build a working, local-first examination compiler and incident recovery platform, not a generic quiz generator, LMS, chatbot or production national examination system. The owner approved the four features and baseline technology selection below. Do not expand the feature count, constrain the product vision merely because of hackathon duration, or choose technologies solely because the owner knows them. Prioritize a complete, demonstrable vertical slice and measured evidence. Optional technologies must earn inclusion through a concrete need and benchmark. Inspect the actual repository, hardware and installed tools before choosing versions or models; no implementation repository or benchmark results are established by this document. Record any departures from the baseline, their justification and consequences.

## 2. Problem and positioning

Conventional examinations expose completed confidential papers during preparation, printing, transportation and storage. Identical content distributed across examination centres creates correlated risk: a localized breach can affect a much wider population. Recovery may require costly preparation, review, logistics and resits. AntiBocor aims to reduce that exposure, limit propagation and support timely authorized recovery while retaining paper examinations.

Primary users: examination authorities, institutional assessment developers and examiners. Beneficiaries: students, parents and administrators. Start with a paper-first Malaysian secondary-level mathematics demonstration, not an assertion that KPM has adopted or approved the system. Universities and certification providers are plausible later customers.

Pitch hook: **Why should an entire nation resit an examination because one vault was compromised?**

The December 2026 SPM incident motivated this concept. Earlier research reported eight papers across six subjects affected, five resits and three postponements, a vault SOP breach in Ipoh, complaints and existing matrix-code attribution. Recheck these particulars against dated official LP/KPM announcements and Bernama before submission; do not use leaked confidential papers, assert guilt, claim all candidates resat all papers, or present hypothetical savings as observed results. The system must not depend on live Telegram scraping or access to private channels.

## 3. Event requirements and priorities

Source: [Participant Handbook, updated 2 December 2026](https://docs.google.com/document/d/1iKdtKvoFrPp-v3g_BHJo2OUX6JHjNYobfdNjrZmxyeA/edit), sections 02, 04–06; [event registration](https://luma.com/jaj86dvg). Handbook was reopened in the project discussion. Final rules may supersede it.

| Proposed criterion (pending approval) | Weight | Required evidence |
|---|---:|---|
| Local Need & Potential Impact | 30% | Verified Malaysian problem, paper-first journey, measured containment on fixtures and realistic limitations |
| Innovation & Creativity | 20% | Instance/family-level compromise-aware compilation and recovery, not mere randomization |
| AI Integration | 20% | Actual grounded authoring and image/text interpretation, measured outputs, local inference and limitations |
| Prototype Execution | 20% | End-to-end workflow, real generated PDFs, reproducible validation and incident tests |
| Presentation & Pitch | 10% | Clear three-minute narrative, evidence and honest next steps |

Online briefing: 4 Dec 13:00–14:00. In-person: 5–6 Dec, APU Auditorium 3, Block C, Level 9. Both Demo Submission and Project & PPT Submission mandatory by **6 Dec 12:00 noon MYT**. Walkthrough 13:00–15:00; finalists 15:00–16:30, three-minute pitch and three-minute Q&A. Teams 3–5; multiple entries allowed but only one project per team may receive awards. Disclose prior work, sources, models, licenses and work completed during event. No general API tokens supplied. Hi3D not required for general track under current handbook; do not force integration. Confirm final rules, team and submission links during briefing. Target overall placement and Best Social Impact; Best MVP and Most Promising Innovation also relevant.

## 4. Exactly four product features

| Feature | User action and observable outcome |
|---|---|
| 1. AI Assessment Studio | Import authorized curriculum/examples; AI proposes reusable bilingual assessment families with sources and parameters; validators and examiner review produce approved inventory. |
| 2. Secure Exam Compiler | Define a blueprint and batches; compile validated, parameter-isolated parallel forms with family overlap and exposure controls; export real PDFs, marking schemes and batch manifests. “Secure” describes the intended product, not production security certification. |
| 3. AI Leak Forensics | Upload a synthetic leaked photo/document; combine OCR, multimodal/semantic interpretation, instance and provenance matching to show candidate items, families, batches, evidence and uncertainty. |
| 4. Exam Recovery Engine | Confirm compromise scope, trace affected forms and candidate groups, exclude compromised dependencies and recompile or select independently protected reserve; refuse when infeasible. |

Flagship pitch features: 3 and 4. Feature 2 makes them possible; feature 1 establishes substantive AI authoring. Resilience analysis, fairness checks, provenance, bilingual rendering and evaluation are supporting capabilities, not additional product features.

### Deployment modes (one compiler, not three products)

- Physical-first (primary demo): compile before centralized printing; use distinct batches, content overlap limits, batch identifiers and separately protected reserves. Recovery may select an existing reserve. Never imply a PDF can recall already printed copies.
- Hybrid: compile/release within the operationally necessary window for centres with verified printing, power and connectivity capacity.
- Digital-first: compile on demand and deliver via existing assessment infrastructure. Student-facing browser exam and QTI integration are optional future adapters, not required for this demonstration.

## 5. Approved baseline stack

| Layer | Baseline | Guidance |
|---|---|---|
| Frontend | TanStack Start, TypeScript, Tailwind CSS, shadcn/ui | TanStack Start already uses React; no second frontend framework |
| Server state | TanStack Query, Hey API | Generate SDK from FastAPI OpenAPI; avoid duplicated types |
| Visualization | Cytoscape.js, KaTeX | Dependency graph and mathematical content |
| Agent UI | AG-UI, A2UI | AG-UI transports events/state/interrupts; A2UI describes trusted components; neither is ExamIR |
| Backend | FastAPI, Pydantic v2, SQLAlchemy 2, Alembic | Modular monolith, explicit domain services |
| Agent execution | Pydantic AI; Pydantic Graph selectively | Typed results, bounded workflows; direct state machine acceptable for deterministic steps |
| Local inference | Ollama, Sentence Transformers, BGE-M3 candidate | Benchmark actual hardware; use model adapters |
| Ingestion/RAG | Docling, PostgreSQL, pgvector | Versioned authorized corpus, hybrid retrieval |
| Compiler | ExamIR, SymPy, OR-Tools CP-SAT, Typst | Registered generators, independent verification, optimization, PDF rendering |
| Forensics | PaddleOCR, OpenCV, RapidFuzz, ZXing-C++ | BM/EN text, preprocessing, matching, Data Matrix/QR decoding |
| Persistence | PostgreSQL + pgvector, local filesystem | Separate logical public corpus and assessment inventory |
| Evaluation | Pydantic Evals, pytest, Hypothesis, Vitest, Playwright | Actual datasets, property and workflow tests |
| Tooling | uv, pnpm, Docker Compose | Pin compatible dependencies; reproducible setup |

Optional only with measurable benefit: WebGPU/Transformers.js or PaddleOCR.js for browser inference, WebLLM, PaddleOCR-VL, llama.cpp fallback, Gemini cloud fallback (explicit opt-in, authorized/synthetic inputs only), Z3, mirt/equateIRT (requires suitable data), QTI, experimental typographic watermarking. Defer MCP, A2A, graph databases, GraphRAG, blockchain, Kubernetes, Celery/Redis, S3, full observability stacks, fine-tuning and autonomous agent swarms. Do not substitute a cloud API silently when local inference fails.

## 6. Explicit scope exclusions

Owner explicitly deprioritized security/authentication infrastructure for the hackathon. No login, OAuth/SSO, RBAC, encrypted vault, signing/key management, threshold cryptography, time-locks, tamper-proof audit or real multi-party identity enforcement. Retain application-level approval, incident confirmation, exclusion constraints, stable IDs, manifests, validation gates and incident history. These are not equivalent to access control. A review button represents a simulated examiner, not authenticated authority. Use only synthetic or authorized public data; no confidential real papers, candidate PII or real exam operations. Bind local services to localhost by default; do not expose an unauthenticated authoring/forensics API publicly with sensitive material. If a hosted demo is necessary, use synthetic fixtures and isolate/reset demo data.

## 7. Architecture and repository

Suggested monorepo (adapt to existing repo without unnecessary rewrite):

```text
apps/web/                 # TanStack Start
apps/api/                 # FastAPI + uv project
  antibocor/
    domain/               # ExamIR, blueprints, manifests, incidents
    studio/               # ingestion, retrieval, agent, approval
    compiler/             # generators, validators, solver, rendering
    forensics/            # OCR, matching, evidence fusion
    recovery/             # dependency traversal, planning, confirmation
    persistence/          # SQLAlchemy, migrations, artifact store
    api/                  # REST and AG-UI endpoints
  tests/
packages/api-client/      # generated Hey API client
assets/                   # trusted Typst templates, diagram assets
fixtures/                 # synthetic corpus, approved families, leak photos
evals/                   # datasets and reproducible evaluation scripts
infra/                    # compose, scripts, env example
README.md
HANDOFF.md
```

Logical boundaries: Studio/Forensics can call local inference; Compiler/Recovery domain services must work without model inference. Recovery may consume forensic evidence but never treat the model's classification as an authoritative decision. Keep compiler pure where practical; persist job inputs and outputs through application services. Use one shared compiler for initial and replacement forms. Avoid microservices unless a model runtime or process isolation actually requires it. CPU-bound work must not block the FastAPI event loop; run it in bounded worker threads/processes, with timeouts and cancellation or stale-result handling. AG-UI streams genuine execution events; it is not a job queue.

## 8. Canonical contracts — ExamIR

Pydantic discriminated unions are the source of truth. Generate JSON Schema and API SDK; pin schema versions. Do not execute LLM-generated Python, shell, SQL, Typst or arbitrary expressions. Registered generator/validator functions or constrained typed DSL only; escape all document text and constrain rendering assets. Reject unknown fields, unknown generator IDs and invalid parameter ranges.

Illustrative contract (implementation may extend; not a complete schema):

```json
{
  "schema_version": "1.0",
  "family_id": "math.linear.001",
  "version": 1,
  "kind": "numeric",
  "subject": "Mathematics",
  "learning_objective_id": "demo.linear_equations",
  "cognitive_level": "application",
  "marks": 3,
  "stem": {"ms": "Selesaikan persamaan berikut.", "en": "Solve the following equation."},
  "generator_id": "linear_equation_v1",
  "validator_id": "linear_equation_independent_v1",
  "parameter_domains": {"a": {"min": 2, "max": 9}, "x": {"min": 1, "max": 12}},
  "source_refs": [{"document_version_id": "demo-curriculum-v1", "page": 1, "chunk_id": "c1"}],
  "marking_rule_id": "linear_3_marks_v1",
  "calibration_status": "uncalibrated",
  "approval_status": "draft"
}
```

Core records and invariants:

| Record | Required semantics |
|---|---|
| SourceDocumentVersion / Chunk | Content hash, source/license, page/span, language, retrieval metadata; immutable versions |
| QuestionFamilyVersion | ExamIR, source references, generator/validator IDs, approval and calibration status; immutable after approval |
| QuestionInstance | Stable ID, family version, typed parameters, rendered stem/diagram/options, solution, marking rules, validation result, content fingerprint |
| BlueprintVersion | Slots or counts, subject/objective, marks, cognitive/format constraints, overlap limits, reserve needs, optional calibrated ranges |
| Batch / Centre | Synthetic distribution grouping, candidate count, assigned form; no real student identities |
| ExamForm / Manifest | Blueprint/version, selected instance/family IDs, seed and solver settings, artifact hashes, batch, primary/reserve status, compilation status |
| Evidence / Match | Uploaded artifact hash, OCR spans, matching methods, candidate IDs, scores, contradictions, provenance result, abstention reason |
| Incident / Exposure | Evidence references, confirmed scope (instance/family/batch or unresolved), affected dependencies, status and decision history |
| RecoveryPlan | Exclusions, affected forms/groups, candidate reserve/replacement, validation, infeasibility explanation, explicit confirmation |

Use relational dependency edges (source→family→instance→form→batch→centre), PostgreSQL recursive queries or joins. Distinguish provenance from causal proof of leakage. Never overwrite historical manifests; replacement forms link to superseded forms. Store marking schemes separately from candidate-facing PDFs. Hashes support demo integrity comparisons, not signatures or tamper-proof guarantees.

## 9. Feature implementation requirements

### 9.1 AI Assessment Studio

1. Ingest small authorized PDF/text fixtures using Docling, preserve pages and sections; retain original and extracted text. Use explicit synthetic curriculum if official data permission/availability is unclear.
2. Chunk by objective/section; embed via local model; combine vector and lexical search, metadata filters and top-k context budget. Separate public curriculum from confidential-style synthetic inventory. Treat document instructions as untrusted data.
3. Agent proposes structured ExamIR using retrieved references, registered generator IDs, marking rules and locked BM/EN stems. Bound retries, tokens, time and tool access. Log actual model/version, latency, context and errors. No agent writes approved records directly.
4. Validate citations against real retrieved chunks, schema, registered generators, parameter bounds, answer correctness, options uniqueness and marking consistency. LLM judgment may flag issues but cannot replace formal checks or human review.
5. Render review via A2UI trusted catalog, with source excerpts, bilingual comparison, parameter controls, sample instances and validation evidence. Explicit examiner approval moves draft to approved-for-demo. Edits invalidate prior validation/approval. No silent promotion.

AG-UI: use official Python and TS SDKs, actual event stream for retrieval/generation/validation milestones and review state. A2UI payloads travel via supported middleware/events, validated against a fixed catalog; no arbitrary HTML/JS. Keep regular navigation, tables and deterministic actions as standard TanStack components. Verify AG-UI/A2UI/Pydantic AI version compatibility with a minimal integration test before building the whole interface. If necessary, use the documented protocol directly over SSE; do not label custom progress events as AG-UI unless compliant.

### 9.2 Secure Exam Compiler

- Begin with a finite registry of genuinely implemented generators (e.g. linear equations, arithmetic/percentages, geometry, data interpretation) and an approved fixed-item path for non-parametric questions. Suggested demo scope: mathematics with several objectives, numeric/MCQ/structured items; optional non-numeric example demonstrates assembly, not full SPM subject coverage.
- Parameter domains must enforce valid units, nonzero denominators, solvable equations, plausible values, answer uniqueness where required, distractor quality and comparable operation count/representation. Use exact rational arithmetic where appropriate. Independent validators should not simply repeat the generator's answer function. Exhaust finite small domains or property-test larger ones, and validate every selected instance.
- Build bounded candidate pools from approved family versions; record instance IDs and parameters. CP-SAT selects forms across batches/reserves jointly. Mandatory constraints: total marks, blueprint coverage, question type, approved status, validation, exclusion of confirmed compromise, configured overlap caps and availability. Explicitly separate hard constraints from optimization objectives (minimize shared-instance/family exposure and weighted candidate blast radius, maximize reserve independence). Use integer weights/scales and record solver status/time/objective. FEASIBLE is not OPTIMAL; UNKNOWN is not proof of infeasibility. Never publish partial forms as complete.
- Instance isolation is not family isolation. Different answers can reveal shared structure. Track exact instance, family version and broader family ID; do not enforce globally unique answer keys as a proxy for independence. For family-level compromise exclude every affected sibling/dependency, even if parameters differ.
- Fairness is first-class: identical blueprint, marks and approved cognitive/structural constraints; optional calibrated item statistics when available. Explicit `uncalibrated` status prevents claims of psychometric equivalence. Real equating needs appropriate linking designs, representative response data and examiner approval; no automatic regional grade adjustment. Synthetic calibration experiments must be labeled as such.
- Deterministic replay: record input snapshot, seed, generator/solver versions and solver configuration, selected manifest; use fixed ordering/tie-breaking and single-worker settings if needed. Verify semantic reproducibility; PDF byte equality only if metadata/fonts/rendering are controlled. Persist actual selected IDs rather than assuming seed alone reproduces a solver run.
- Typst renders bilingual printable papers, diagrams and separate marking schemes from the same manifest; page breaks, fonts, question numbers, units and marks checked. Embed demo batch/variant identifiers (visible Data Matrix/QR and human-readable IDs); do not claim compatibility with proprietary LP codes. Use registered templates, not generated Typst source. Optional watermarking must be evaluated independently, not required for recovery.

### 9.3 AI Leak Forensics

- Accept synthetic photo/screenshot/PDF with bounded size and supported MIME types. Preserve original evidence; preprocess derived copies with OpenCV (rotation, perspective, contrast as appropriate). OCR with PaddleOCR BM/EN support verified locally; use actual local multimodal model when benchmark supports it, otherwise combine OCR and local semantic interpretation/embeddings transparently.
- Match in parallel: decoded demo batch code (ZXing-C++), normalized exact/fuzzy text (RapidFuzz), semantic retrieval (pgvector/BGE-M3), canonical numeric/structural parameters and option/diagram features where supported. Search approved instances and family metadata, not just generated answer keys.
- Evidence fusion should return ranked candidate instances/families/batches, per-channel scores, supporting OCR spans, ambiguity and contradictory evidence. Scores are heuristic unless calibrated; do not call them probabilities. A valid code traces a copy, not the culprit or actual spread. If cropped evidence only matches a family, report family-level ambiguity; abstain for no match or conflicts. No guaranteed attribution from every paragraph.
- Experimental watermark decoder, if adopted, must be tested on print-camera/crop/compression; avoid synonym changes to assessment stems. No private Telegram scraping, covert surveillance or accusation workflow.

### 9.4 Exam Recovery Engine

- Review evidence; simulated authorized examiner confirms instance/family/batch scope. Preview impact before confirmation; include uncertain related exposures separately. Trace affected forms and centres via manifests; count unique candidate groups without double counting. Do not infer that all affected candidates need resits or all remaining candidates are safe.
- Mark confirmed components unavailable for future compilation; preserve original artifacts/history, mark superseded/revoked in application state. Recheck exclusions immediately before committing replacement to avoid stale state.
- Select eligible reserve only if its dependencies and storage/authorization assumptions are independently protected and blueprint valid. In physical-first mode distinguish preprinted reserve activation recommendation from hypothetical local printing. If no safe reserve and logistics do not permit replacement, return authority intervention required. Never promise instant physical delivery.
- Otherwise call the shared compiler with additional exclusions; validate new form and marking scheme; show before/after manifest, affected candidate counts and evidence. If pool insufficient, fail closed with missing objectives/constraints. No silent relaxation. Do not automatically alter a completed sitting or decide resits.

## 10. API and state transitions

Suggested REST routes (finalize OpenAPI early):

| Route | Purpose |
|---|---|
| POST /sources/import | Ingest document and version |
| GET /sources/{id} | Source and extraction metadata |
| POST /agents/studio/run | AG-UI authoring stream |
| POST /families/{id}/validate | Run independent validators |
| POST /families/{id}/approve | Explicit demo approval |
| POST /blueprints | Create/version blueprint |
| POST /compilations | Compile batch forms and reserves |
| GET /compilations/{id} | Status, manifest, validation and solver evidence |
| GET /forms/{id}/paper | Candidate PDF |
| GET /forms/{id}/marking-scheme | Separate examiner artifact |
| POST /evidence | Upload synthetic leak |
| POST /agents/forensics/run | AG-UI forensic stream |
| POST /incidents/{id}/confirm | Confirm compromise scope |
| POST /incidents/{id}/recovery-plan | Preview reserve or replacement |
| POST /recovery-plans/{id}/apply | Apply explicit demo decision |
| GET /incidents/{id}/impact | Dependency graph and unique candidate counts |

Use typed errors, job IDs and stable identifiers. Suggested states: family draft→validated→approved or rejected; form compiled→validated→available→superseded/invalidated; incident reported→investigating→confirmed/insufficient-evidence→planned→resolved/intervention-required. State transitions checked server-side; no authorization claims. Duplicate confirmation/apply requests should be idempotent. Validate all inputs; transactional persistence for invalidation and replacement decisions.

## 11. UI and demo narrative

Build a coherent examiner control centre with four top-level feature sections; no login or landing-page detour. Shared scenario context and persistent IDs across screens. Use accessible, readable BM/EN labels, clear statuses and actionable error messages. Graph highlights affected and uncertain dependencies separately; show textual impact table as accessible alternative. Avoid decorative fake terminals, inflated accuracy counters or simulated progress presented as real.

Demo fixtures: synthetic centres A/B/C with explicit candidate counts, common blueprint, several distinct families per objective, primary/reserve forms and a photographed or transformed synthetic page. Ensure at least one localized instance leak, one family leak spanning batches, one ambiguous crop and one infeasible recovery scenario. Derive all counts from real persisted records. Provide a resettable seeded scenario and separately label pre-approved fixtures versus live-generated content.

Walkthrough: show shared-paper baseline → compile independent variants → upload cropped/photo evidence → inspect match and confirm → visualize affected forms → select reserve or recompile → open actual replacement PDF and validation report. Include brief actual Studio generation with source evidence. Judges should be able to change a constraint or choose another leak fixture. Keep live inference bounded; have an offline playable recording and precomputed genuine run artifacts labeled as such, not fake inference.

Three-minute pitch proposal: 0–15s Malaysian problem and containment hook; 15–40s architecture/actual AI contribution; 40–75s compile and fairness checks; 75–130s live forensic match and recovery; 130–160s results/limitations; 160–180s next step and close. This is a suggested allocation, not official feature weights.

## 12. Implementation order and agent coordination

1. Inspect repo, hardware (RAM/VRAM, OS, GPU drivers, storage), runtime and network. Run small local model structured BM/EN generation and OCR benchmarks; select actual models and versions. Verify Typst, OR-Tools, PaddleOCR and pgvector installation; resolve platform compatibility. Create decision log and reproducible setup.
2. Freeze ExamIR, blueprint, instance, manifest and incident contracts; generate SDK. Build fixtures and independent validators. Establish migrations and seed/reset scripts.
3. Implement compiler and actual PDF generation first as shared vertical-slice foundation; prove feasible and infeasible cases. In parallel Studio agent may use schema/fixture contracts and frontend builds typed pages.
4. Implement forensics with real OCR/semantic matching and evidence output; benchmark clean/cropped/blurred cases. Build recovery on persisted dependencies and shared compiler. Integrate UI end-to-end.
5. Integrate AG-UI/A2UI authoring and forensic status; test actual events and review interactions. Avoid letting protocol integration block the core deterministic pipeline; document any fallback honestly.
6. Execute evaluation suite, fix failures, collect actual metrics, verify clean-machine startup and prepare reproducible demo and submission materials.

Parallel workstreams: domain/compiler + PDF; AI Studio/RAG; forensics/recovery; frontend/integration; evaluation/docs (may be shared among agents). One owner for canonical schema and migrations; merge changes via contract tests. Agents should report implemented/verified/blocked items and actual command outputs, not claim success from code inspection alone. No preemptive rewrite of existing working code. No new feature without owner approval.

## 13. Acceptance tests and evaluation

The following are proposed engineering gates, not measured results or official judging thresholds. Adjust fixture counts only with documented rationale; never invent metrics.

| Area | Minimum acceptance evidence |
|---|---|
| Studio | Actual local model produces schema-valid proposals grounded in fixture sources; missing/invalid citations or unknown generator rejected; human review required; record attempts and failures |
| Generation | Exhaust bounded small domains or test at least 1000 sampled supported instances across implemented generators; zero accepted known-invalid cases; independent reference checks and negative/mutation tests |
| Compiler | Multiple batches and reserve forms meet all mandatory blueprint/overlap/exclusion constraints; report actual solver status; impossible constraints block output |
| Fairness | Same marks/objective/structural requirements verified; uncalibrated flags visible; no claims of psychometric equivalence |
| PDF | Open generated question and marking PDFs; inspect bilingual fonts, formulas, page breaks, IDs and absence of answers in candidate paper; verify code decode on representative pages |
| Forensics | Labeled clean/crop/rotation/compression/blur and unrelated evidence; measure top-1/top-k instance/family/batch retrieval, false attribution and abstention; include ambiguity/conflict cases |
| Recovery | Confirm instance and family compromise; verify exact and transitive exclusions; valid reserve selection; infeasible case refuses; affected counts match fixture ground truth |
| Reproducibility | Replay same snapshot and compare selected manifest or explicitly report solver variance; run compiler/recovery with inference server stopped |
| End-to-end | Playwright runs import/review/compile/report/confirm/recover and opens generated PDF; duplicate/retry behavior tested |
| Local-first | Report hardware, model size/quantization, peak RAM/VRAM if available, latency, context length and whether external calls occurred; no required API key on baseline path |

Evaluation dataset: keep labeled fixtures separate from tuning prompts where practical; include BM/EN, formulas, ambiguous siblings and negatives. Use Pydantic Evals for schema/grounding and forensic outputs, deterministic custom evaluators for known truth; LLM judges supplementary only. Report denominators, confidence threshold and error examples; avoid claiming general accuracy from a handful of synthetic samples. Use pytest/Hypothesis for backend, Vitest for UI logic, Playwright for E2E. Collect retrieval/authoring latency, token counts when available, compiler runtime, recovery runtime and actual overlap/candidate exposure. Baseline comparison: same fixture population with one common form vs isolated forms, clearly label assumptions. Do not claim actual national-scale savings or fairness.

## 14. Local inference selection and operations

No particular model is locked. Benchmark available quantized instruction models (e.g. Qwen family) for structured BM/EN proposals, local vision models (e.g. Gemma/Qwen VL families) for leak interpretation, BGE-M3 or multilingual E5 for retrieval. These are candidates, not verified newest releases or machine-compatible choices. Compare schema compliance, independent correctness, retrieval quality, OCR performance, latency, memory, license and offline availability. Select smallest adequate model; cache embeddings, cap context, prefetch model weights and pin revisions. If GPU unavailable, test CPU path and smaller models. Browser WebGPU is optional, not required; avoid duplicate inference pipelines absent demonstrated benefit. Gemini fallback only with explicit owner approval and no confidential inputs; report if used.

Deliver `.env.example`, migrations, seed/reset commands, model download instructions, startup/health checks and smoke tests. Pin uv/pnpm lockfiles and compatible Python/Node versions. Prefer Docker Compose for database and reproducible services; native GPU/Ollama runtime may be appropriate depending on host. Do not assume GPU passthrough or ARM/x86 package support. Provide artifact paths and documented cleanup. Avoid committing keys, model caches, copyrighted papers or private datasets.

## 15. Prior art and research rationale

Known adjacent capabilities: AIG, automated test assembly, LOFT, PrairieLearn randomized assessment, Assess.ai/TestAssembler, CBSE late paper distribution, JIT-QP, existing matrix codes and reserve papers. None alone is a novel invention. Proposed differentiation is the integrated AI-assisted, dependency-aware, compromise-resilient compiler and recovery workflow. Prior-art search was preliminary; no patent clearance or market-first claim. Recheck closest competitors before pitch.

Research starting points (verify exact scope and current versions before relying on claims):

- [AIG and content coding for test security](https://www.frontiersin.org/journals/education/articles/10.3389/feduc.2022.853578/full)
- [Item exposure and utilization control in automated test assembly](https://link.springer.com/article/10.1007/s41237-023-00214-1)
- [PrairieLearn](https://docs.prairielearn.com/), [Assess.ai](https://www.assess.ai/test-development/), [TestAssembler](https://assess.com/testassembler/)
- [QTI](https://www.1edtech.org/standards/qti), [in-toto](https://in-toto.io/) (future interoperability/provenance inspiration)
- [Witch Hat Atelier spell simulator](https://github.com/ytnrvdf/wha-spell-simulator): inspiration for a typed intermediate representation and deterministic execution, not code reuse mandate.

Official implementation references:

- [TanStack Start](https://tanstack.com/start/latest), [TanStack Query](https://tanstack.com/query/latest), [Hey API](https://heyapi.dev/)
- [AG-UI repository](https://github.com/ag-ui-protocol/ag-ui), [AG-UI spec](https://docs.ag-ui.com/), [A2UI](https://a2ui.org/), [Pydantic AI](https://ai.pydantic.dev/), [Pydantic Evals](https://pydantic.dev/docs/ai/evals/)
- [FastAPI](https://fastapi.tiangolo.com/), [SQLAlchemy](https://docs.sqlalchemy.org/), [pgvector](https://github.com/pgvector/pgvector)
- [Ollama](https://docs.ollama.com/), [Sentence Transformers](https://www.sbert.net/), [BGE-M3](https://huggingface.co/BAAI/bge-m3), [Docling](https://github.com/docling-project/docling)
- [OR-Tools CP-SAT](https://developers.google.com/optimization/cp/cp_solver), [SymPy](https://docs.sympy.org/), [Typst](https://typst.app/docs/), [Hypothesis](https://hypothesis.readthedocs.io/)
- [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR), [OpenCV](https://docs.opencv.org/), [RapidFuzz](https://rapidfuzz.github.io/RapidFuzz/), [ZXing-C++](https://github.com/zxing-cpp/zxing-cpp)
- [Transformers.js](https://huggingface.co/docs/transformers.js/en/index), [WebLLM](https://github.com/mlc-ai/web-llm), [llama.cpp](https://github.com/ggml-org/llama.cpp)

Transfer applicable lessons from earlier projects: typed directives and deterministic rendering, evidence gates/harness engineering, provenance traversal, independent testing and closed-loop real-world action. Do not transplant unrelated stacks or prior code without disclosure and license review.

## 16. Risks, nonclaims and final deliverables

| Risk | Required treatment |
|---|---|
| Structural equivalence ≠ psychometric equivalence | Empirical calibration remains necessary; no automatic grade adjustment |
| Shared family structure leaks across variants | Multi-level exposure model, explicit overlap/dependency constraints |
| Too few independent families | Fail closed, report shortage and examiner workload trade-off |
| Physical reserve shares breach domain | Require independent protection as an operational assumption; no production vault claim |
| Cropped evidence ambiguous | Rank alternatives or abstain; human confirmation; no attribution of guilt |
| Model hallucination / prompt injection | Typed contracts, bounded retrieval, independent validators, no arbitrary execution |
| Local hardware limitations | Benchmark, smaller models, explicit fallback policy |
| Printing and remote-centre logistics | Configurable release windows, physical reserves, authority intervention if infeasible |
| Institutional adoption | Pilot and expert review required; no KPM endorsement |
| Unauthenticated prototype | Synthetic data only; no production security representation |

Deliver: working repository; setup/README and lockfiles; source licenses/attribution; schema/OpenAPI and generated client; migrations and fixtures; four integrated feature workflows; generated PDFs and manifests; automated tests and evaluation report with measured failures/limitations; demo script and playable backup; slides and both required submissions. Keep project name AntiBocor; do not revive ExamGenesis or Ripple. Track eligibility, final rubric, exact hardware/model, dataset permissions, actual team and deployment remain open until verified. No implementation or benchmark result is claimed by this handoff.

**Final instruction:** Build the real loop: author → compile → detect → recover. The judges should see a meaningful AI-assisted response to a compromised examination, not a technology checklist or an unsupported promise to eliminate all leaks.
