# Attribution and disclosure

Third-party software, models, fonts, schemas and data used by AntiBocor, followed by the currently available development history. Package versions and counts below were recorded in an earlier inventory; verify them against the submitted build's lockfiles. Earlier notes referenced commits `aff920d` and `9941d0a`, but those commits are not present in this checkout, so their relationship to the current lockfiles cannot be verified from its Git history. Model and tool details were recorded on the development machine on 4 December 2026.

## Prior work and event work

The event opened with the online briefing at 13:00 MYT on 4 December 2026; in-person development followed on 5 and 6 December ([participant handbook](https://docs.google.com/document/d/1iKdtKvoFrPp-v3g_BHJo2OUX6JHjNYobfdNjrZmxyeA/mobilebasic), sections 01 and 04; [event page](https://luma.com/jaj86dvg)).

**Available history.** This checkout currently begins with `0d712be` ("Init project"), authored at 13:46:50 MYT on 4 December 2026. It is a snapshot of work that already existed: the commit time does not establish when each part was created. Earlier notes referred to `0b15686`, `aff920d` and `9941d0a`; they are not in the current Git history. Their original history and attribution cannot be verified from this checkout.

**Known development context.** Codex helped build the initial prototype before the briefing and contributed fixes and tooling afterward, as recorded in the project conversation. Earlier documentation attributed some subsequent work, including the seed families, to Kiro; the precise scope and timing are not established by the available Git history. The team must verify the work performed by each person and tool, and distinguish prior work from event work, before submitting.

These commands show the history and local changes available in this checkout; neither commit timestamps nor Git author identities alone establish authorship or when a snapshot's contents were created:

```sh
git log --reverse --date=iso-strict --format='%ad %h %s'
git status --short
git diff --stat HEAD
```

`HANDOFF.md` section 15 lists the research and design references that informed the design. Apart from the A2UI schemas, the shadcn/ui component sources and the generated API client described below, no third-party source code is copied into this repository.

## Models

| Model | Used for | Size | Licence | Source |
|---|---|---|---|---|
| `qwen3:8b` (Ollama ID `500a1f067a9f`) | Studio drafts, default | 8.2B parameters, Q4_K_M, 5.2 GB | Apache-2.0 | [ollama.com/library/qwen3](https://ollama.com/library/qwen3); upstream [Qwen/Qwen3-8B](https://huggingface.co/Qwen/Qwen3-8B) |
| `qwen3:4b` (`359d7dd4bcda`) | Earlier recorded Studio runs; selectable with `OLLAMA_MODEL` | 4.0B parameters, Q4_K_M, 2.5 GB | Apache-2.0 | [ollama.com/library/qwen3](https://ollama.com/library/qwen3) |
| `bge-m3` (`790764642607`) | Hybrid curriculum retrieval in Studio and supplementary multilingual semantic ranking in forensics; evaluated only on small synthetic and DSKP samples | 567M parameters, F16, 1.2 GB | MIT | [ollama.com/library/bge-m3](https://ollama.com/library/bge-m3); upstream [BAAI/bge-m3](https://huggingface.co/BAAI/bge-m3) |
| PP-OCRv6 small text detection and recognition; PP-OCR mobile v2.0 direction classifier | OCR in forensics, as ONNX files bundled in `rapidocr` 3.10.0 | 9.9 MB, 21 MB, 0.6 MB | Apache-2.0 | PaddleOCR models converted by RapidAI: [ModelScope RapidAI/RapidOCR](https://www.modelscope.cn/models/RapidAI/RapidOCR) |

The Ollama models' licences are the ones `ollama show <model> --license` reports; the OCR models carry the Apache-2.0 licence of PaddleOCR and RapidOCR. Ollama 0.17.7 (MIT, [ollama/ollama](https://github.com/ollama/ollama)) serves the Ollama models on localhost. `llama3` and `nomic-embed-text` are also installed on the development machine; AntiBocor does not use them now, and `nomic-embed-text` was used only by the pre-event version.

## Schemas

| Schema | Licence | Source |
|---|---|---|
| A2UI v1.0 protocol schemas (`agent_to_renderer.json`, `common_types.json`) and Basic Catalog (`catalog.json`), vendored with their licence in `apps/api/antibocor/agent_ui/a2ui_schemas/` | Apache-2.0 | [a2ui-project/a2ui](https://github.com/a2ui-project/a2ui) at commit `95d22d8e8c342a6ec6431405b320fc7233e7b5e8` |
| AG-UI event types, through the SDKs listed below | MIT | [ag-ui-protocol/ag-ui](https://github.com/ag-ui-protocol/ag-ui) |

`apps/api/openapi.json` is generated from AntiBocor's own API.

## Fonts

| Font | Where | Licence | Source |
|---|---|---|---|
| Newsreader | Web display type | SIL OFL 1.1 | `@fontsource-variable/newsreader` 5.3.0; [productiontype/Newsreader](https://github.com/productiontype/Newsreader) |
| Instrument Sans | Web body text | SIL OFL 1.1 | `@fontsource-variable/instrument-sans` 5.3.0; [Instrument/instrument-sans](https://github.com/Instrument/instrument-sans) |
| JetBrains Mono | Web labels and IDs | SIL OFL 1.1 | `@fontsource/jetbrains-mono` 5.3.0; [JetBrains/JetBrainsMono](https://github.com/JetBrains/JetBrainsMono) |
| KaTeX fonts | Web mathematics | SIL OFL 1.1 for the font files; KaTeX itself is MIT | `katex` 0.19.1; [KaTeX/KaTeX](https://github.com/KaTeX/KaTeX) |
| DejaVu Sans | Text in the PDF papers and marking schemes, embedded as a subset | DejaVu Fonts License (Bitstream Vera licence; DejaVu changes are public domain) | Bundled in `apps/api/antibocor/compiler/templates/fonts/`; [dejavu-fonts.github.io](https://dejavu-fonts.github.io/License.html) |
| New Computer Modern Math | Formulas in the PDFs, embedded as a subset | GUST Font License | Bundled with the Typst compiler ([typst/typst-assets](https://github.com/typst/typst-assets)) |
| Aileron Regular | Text drawn into generated synthetic evidence images | CC0 | Bundled with Pillow's `ImageFont.load_default`; [dotcolon.net/fonts/aileron](https://dotcolon.net/fonts/aileron/) |

## Python packages (`apps/api`)

`apps/api/uv.lock` lists 93 third-party packages. The table lists the direct dependencies from `apps/api/pyproject.toml` and, under them, the transitive packages that do work the user sees.

| Package | Version | Licence | Role | Source |
|---|---|---|---|---|
| fastapi | 0.165.1 | MIT | API | [fastapi/fastapi](https://github.com/fastapi/fastapi) |
| uvicorn[standard] | 0.55.0 | BSD-3-Clause | ASGI server | [Kludex/uvicorn](https://github.com/Kludex/uvicorn) |
| pydantic | 2.14.4 | MIT | Typed contracts | [pydantic/pydantic](https://github.com/pydantic/pydantic) |
| sqlalchemy | 2.1.9 | MIT | Persistence | [sqlalchemy.org](https://www.sqlalchemy.org) |
| alembic | 1.20.1 | MIT | Schema migrations | [sqlalchemy/alembic](https://github.com/sqlalchemy/alembic) |
| psycopg[binary] | 3.3.9 | LGPL-3.0-only | PostgreSQL driver | [psycopg/psycopg](https://github.com/psycopg/psycopg) |
| pgvector | 0.5.1 | MIT | Vector columns and cosine distance in SQLAlchemy | [pgvector/pgvector-python](https://github.com/pgvector/pgvector-python) |
| python-dotenv | 1.2.4 | BSD-3-Clause | Reads `.env` | [theskumar/python-dotenv](https://github.com/theskumar/python-dotenv) |
| httpx | 0.29.0 | BSD-3-Clause | Calls to Ollama | [encode/httpx](https://github.com/encode/httpx) |
| python-multipart | 0.0.34 | Apache-2.0 | File uploads | [Kludex/python-multipart](https://github.com/Kludex/python-multipart) |
| ortools | 9.15.6755 | Apache-2.0 | CP-SAT solver | [google/or-tools](https://github.com/google/or-tools) |
| sympy | 1.14.0 | BSD-3-Clause | Independent answer validation | [sympy/sympy](https://github.com/sympy/sympy) |
| typst | 0.15.2 | Apache-2.0 | PDF typesetting; bundles the Typst compiler (Apache-2.0) | [messense/typst-py](https://github.com/messense/typst-py) |
| qrcode[pil] | 8.2 | BSD-3-Clause | QR codes on papers | [lincolnloop/python-qrcode](https://github.com/lincolnloop/python-qrcode) |
| rapidfuzz | 3.14.7 | MIT | Fuzzy text matching | [rapidfuzz/RapidFuzz](https://github.com/rapidfuzz/RapidFuzz) |
| pillow | 12.3.0 | MIT-CMU | Image handling | [python-pillow/Pillow](https://github.com/python-pillow/Pillow) |
| zxing-cpp | 3.2.1 | Apache-2.0 | QR decoding in evidence | [zxing-cpp/zxing-cpp](https://github.com/zxing-cpp/zxing-cpp) |
| ag-ui-protocol | 0.1.22 | MIT | AG-UI event stream | [ag-ui-protocol/ag-ui](https://github.com/ag-ui-protocol/ag-ui) |
| jsonschema | 4.26.0 | MIT | A2UI validation | [python-jsonschema/jsonschema](https://github.com/python-jsonschema/jsonschema) |
| pdfplumber | 0.11.10 | MIT | Page-aware PDF source import | [jsvine/pdfplumber](https://github.com/jsvine/pdfplumber) |
| rapidocr | 3.10.0 | Apache-2.0 | OCR pipeline | [RapidAI/RapidOCR](https://github.com/RapidAI/RapidOCR) |
| onnxruntime | 1.32.0 | MIT | OCR model inference | [microsoft/onnxruntime](https://github.com/microsoft/onnxruntime) |
| pytest (dev) | 9.2.0 | MIT | Tests | [pytest-dev/pytest](https://github.com/pytest-dev/pytest) |
| hypothesis (dev) | 6.170.27 | MPL-2.0 | Property tests | [HypothesisWorks/hypothesis](https://github.com/HypothesisWorks/hypothesis) |
| pypdfium2 (via pdfplumber) | 5.15.2 | BSD-3-Clause and Apache-2.0, plus the bundled PDFium's dependency licences | Rendering PDF evidence and synthetic photos | [pypdfium2-team/pypdfium2](https://github.com/pypdfium2-team/pypdfium2) |
| pdfminer.six (via pdfplumber) | 20260107 | MIT | PDF text extraction | [pdfminer/pdfminer.six](https://github.com/pdfminer/pdfminer.six) |
| opencv-python-headless (via rapidocr) | 5.1.0.95 | Apache-2.0 | Image preprocessing for OCR | [opencv/opencv-python](https://github.com/opencv/opencv-python) |
| numpy (via rapidocr and ortools) | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | Arrays for OCR and the solver | [numpy.org](https://numpy.org) |

The remaining packages are permissively licensed (MIT, BSD, Apache-2.0, PSF-2.0, MIT-0), except `certifi` (MPL-2.0), `tqdm` (MPL-2.0 and MIT) and `psycopg-binary` (LGPL-3.0-only, the compiled part of psycopg[binary]). Each package's licence ships in its installed metadata.

## Web packages (`apps/web`)

Direct dependencies from `apps/web/package.json`, with the versions resolved by `apps/web/pnpm-lock.yaml`.

| Package | Version | Licence |
|---|---|---|
| @a2ui/react, @a2ui/web_core | 0.15.0 | Apache-2.0 |
| @ag-ui/client, @ag-ui/core | 1.0.5 | MIT |
| @tanstack/react-start | 1.170.0 | MIT |
| @tanstack/react-router | 1.170.46 | MIT |
| @tanstack/react-query | 5.108.4 | MIT |
| react, react-dom | 19.3.1 | MIT |
| tailwindcss, @tailwindcss/vite | 4.3.5 | MIT |
| radix-ui | 1.8.1 | MIT |
| cytoscape | 3.35.0 | MIT |
| katex | 0.19.1 | MIT (fonts: SIL OFL 1.1) |
| lucide-react | 0.468.0 | ISC |
| sonner | 2.0.8 | MIT |
| class-variance-authority | 0.7.1 | Apache-2.0 |
| clsx 2.1.1, cn 0.5.2, tailwind-merge 3.7.3, tw-animate-css 1.4.0, zod 3.25.76 | as listed | MIT |
| @fontsource-variable/newsreader, @fontsource-variable/instrument-sans, @fontsource/jetbrains-mono | 5.3.0 | SIL OFL 1.1 |
| @hey-api/openapi-ts (dev) | 0.99.0 | MIT |
| @playwright/test (dev) | 1.65.2 | Apache-2.0 |
| typescript (dev) | 5.9.3 | Apache-2.0 |
| vite (dev) | 8.4.1 | MIT |
| @vitejs/plugin-react (dev) | 6.3.1 | MIT |
| @types/node, @types/react, @types/react-dom, @types/cytoscape, @types/katex (dev) | as locked | MIT |

`pnpm licenses list` reports 294 resolved packages: 247 MIT, 12 Apache-2.0, 11 ISC, 9 BSD-3-Clause, 3 SIL OFL 1.1, 3 BSD-2-Clause, 2 MPL-2.0 (`lightningcss`, a build tool), and one each under Apache-2.0 AND BSD-3-Clause (`@bufbuild/protobuf`), MPL-2.0 OR Apache-2.0 (`dompurify`), CC-BY-4.0 (`caniuse-lite`, browser-support data used at build time), Python-2.0 (`argparse`), BlueOak-1.0.0 (`graceful-fs`), Unlicense (`isbot`) and 0BSD (`tslib`). The A2UI packages bring in Lit (BSD-3-Clause) and, through `@a2ui/markdown-it` (Apache-2.0), DOMPurify.

Two kinds of source code in `apps/web/src` were generated by tools rather than written by hand: the components in `components/ui/` come from [shadcn/ui](https://ui.shadcn.com) (MIT), and `client/` is generated from `apps/api/openapi.json` by @hey-api/openapi-ts.

## Runtimes and tools

CPython 3.12 (PSF-2.0) with [uv](https://github.com/astral-sh/uv) 0.10.8 (MIT or Apache-2.0); Node.js 24.14.0 (MIT) with [pnpm](https://github.com/pnpm/pnpm) 12.16.1 (MIT); Ollama 0.17.7 (MIT); Chromium from Playwright for the browser tests (BSD-3-Clause and others); Docker Engine 28.5.2 (Apache-2.0) with Docker Compose 2.40.3 (Apache-2.0), running the `pgvector/pgvector:pg17` image with PostgreSQL 17.12 and pgvector 0.8.7, both under the PostgreSQL License ([pgvector/pgvector](https://github.com/pgvector/pgvector)).

## Data

| Data | Origin and permission |
|---|---|
| Curriculum source `synthetic-curriculum-v2` | A bilingual synthetic teaching fixture written for this demonstration (`apps/api/antibocor/studio/sources.py`). It states that it is not an official Malaysian curriculum document. |
| 24 question families | Synthetic bilingual questions in `apps/api/antibocor/compiler/fixtures.py`; earlier notes attribute them to Kiro, but the precise authorship is unverified. No examiner has reviewed them. Families drafted in the Studio are generated locally during use. |
| Distribution network | Three storage sites, a reserve store and six centres. The centres are named after real towns; their candidate counts are invented. |
| Synthetic evidence | Images and texts generated from the compiled papers (rotation, blur, crops, retyped text), plus unrelated synthetic text and images (`evals/forensics-output/` and the app's sample evidence). |
| DSKP KSSM Matematik (Kementerian Pendidikan Malaysia) | One public PDF was imported locally to measure PDF import ([decisions](docs/decisions.md#technology)). It is not in the repository and is not redistributed. |
| Incident facts | KPM's media statement and news reports, quoted briefly with links in [docs/facts.md](docs/facts.md). Copyright stays with the publishers. |

No leaked examination material, real candidate data or real examination operations are used.
