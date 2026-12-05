# AntiBocor

<p align="center">
  <img src="apps/web/public/logo.png" alt="AntiBocor" width="480" />
</p>

<p align="center">
  <img src="https://img.shields.io/badge/React-19-149ECA?logo=react&amp;logoColor=white" alt="React 19" />
  <img src="https://img.shields.io/badge/FastAPI-Python_3.12-009688?logo=fastapi&amp;logoColor=white" alt="FastAPI and Python 3.12" />
  <img src="https://img.shields.io/badge/PostgreSQL-pgvector-4169E1?logo=postgresql&amp;logoColor=white" alt="PostgreSQL and pgvector" />
</p>

**AntiBocor** is an examination resilience prototype that explores how independent papers, evidence-assisted tracing, and checked reserves can narrow the disruption caused by an examination paper leak.

- **Deployed project:** [antibocor.duckdns.org](https://antibocor.duckdns.org/)
- **Slides:** [View the presentation](https://antibocor.duckdns.org/slides.html)

<p align="center">
  <img src="apps/web/public/demo-preview.png" alt="AntiBocor artwork illustrating protected examination papers, leak tracing, and recovery" width="760" />
</p>

> AntiBocor is an independent hackathon prototype, not an official examination system. The public demo has no authentication: use synthetic data only. Its results do not establish real-world forensic accuracy or psychometric equivalence, and an examiner must review evidence and decisions.

## Table of Contents

- [Project Overview](#project-overview)
- [Installation & Setup](#installation--setup)
- [Project Structure](#project-structure)
- [System Architecture](#system-architecture)
- [Tech Stack](#tech-stack)
- [Core Features](#core-features)
- [Essential Commands](#essential-commands)
- [Data, Findings & Limitations](#data-findings--limitations)

## Project Overview

The 2026 SPM paper leak illustrates the distinction between finding the source of leaked material and limiting the consequences for candidates. AntiBocor models a different approach: distribute papers assembled from independent question families, investigate a suspected leak, and consider recovery only for the affected dependencies. It is a demonstration of this approach, not a reconstruction of the actual incident.

1. **Prepare:** choose a synthetic scenario, review the network of vaults and batches, and use the supplied question inventory or review AI-assisted drafts.
2. **Compile:** generate papers and reserves under the blueprint and configured family-sharing rules.
3. **Investigate:** use a synthetic photo or text as evidence, review the suggested matches, and confirm the incident scope.
4. **Recover:** inspect the affected batches and eligible reserves, then authorize a recovery plan where the checks permit one.

The quick scenario represents three fictional vaults and batches with 3,560 invented candidates. In the included containment comparison, a leak scoped to the synthetic Perak batch affects 1,160 candidates with isolated papers, compared with 3,560 in the shared-paper comparison. These are modelled dependencies, not observed impacts on real candidates.

## Installation & Setup

### Prerequisites

- [Docker](https://docs.docker.com/get-docker/) with Docker Compose, [uv](https://docs.astral.sh/uv/) and [pnpm](https://pnpm.io/installation). The setup script installs the locked Python dependencies using Python 3.12; the web build uses Node.js and pnpm.
- [Ollama](https://ollama.com/) running locally for the configured authoring and embedding models. The default models in `.env.example` are `qwen3:8b` and `bge-m3`; downloading and running them requires sufficient disk space and memory.
- A compatible WebGPU browser and model download are needed for browser-local AI authoring. Other workflows can be explored with the supplied synthetic inventory.

### Run the application

```sh
git clone https://github.com/ryanlau1220/AntiBocor.git
cd AntiBocor
./manage.sh setup
./manage.sh models pull
./manage.sh dev
```

`setup` creates `.env` from [`.env.example`](.env.example) if needed, installs locked dependencies, starts PostgreSQL and seeds the quick scenario when the database is empty. It preserves existing scenarios. Start Ollama before pulling models. Open [http://127.0.0.1:5173](http://127.0.0.1:5173); the API runs at `http://127.0.0.1:8000`. The development servers stop with Ctrl+C; PostgreSQL keeps running until `./manage.sh db-down`.

Settings, including the model names and artifact directory, are in `.env`. Never commit credentials or upload real confidential examination materials to this demo. The optional `./manage.sh embeddings pull` provisions the separate pinned local ONNX embedding model if that provider is configured.

## Project Structure

```text
AntiBocor/
├── apps/
│   ├── api/                 # FastAPI, domain logic, compilation, forensics and recovery
│   └── web/                 # TanStack Start interface, brand assets and slides
├── evals/                   # Evaluation scripts, cases and selected results
├── deploy/                  # Production Dockerfiles and gateway configuration
├── compose.yaml             # Local PostgreSQL and pgvector
├── compose.deploy.yaml      # VPS services
├── manage.sh                # Local setup, development and evaluation commands
└── deploy.sh                # Manual release helper for the configured VPS
```

## System Architecture

```mermaid
flowchart LR
    Examiner["Examiner · browser"] --> Web["React / TanStack Start"]
    Web -->|"API requests and evidence"| API["FastAPI"]
    Web -. "optional WebGPU authoring" .-> BrowserAI["WebLLM · Qwen3 4B"]
    API --> Studio["Authoring and validation"]
    API --> Compile["CP-SAT paper assembly"]
    API --> Forensics["OCR and evidence matching"]
    API --> Recovery["Impact and reserve checks"]
    Studio --> Ollama["Ollama · authoring and embeddings"]
    Forensics --> Ollama
    API --> DB[("PostgreSQL + pgvector")]
    API --> Files["Paper and evidence artifacts"]
```

Browser-local authoring and Ollama are distinct execution paths. Browser AI needs compatible WebGPU hardware; the server-side models depend on the configured Ollama service. The compiler and validators, not the language model, enforce the implemented mathematical and assembly checks.

## Tech Stack

| Area | Tools |
| --- | --- |
| Web | React, TanStack Start and Router, TypeScript, Tailwind CSS |
| API and data | FastAPI, Pydantic, SQLAlchemy, PostgreSQL, pgvector |
| Verification and assembly | SymPy, OR-Tools CP-SAT, Typst |
| Evidence | RapidOCR, image preprocessing, text and semantic matching |
| AI | Ollama, Qwen3, BGE-M3, WebLLM and WebGPU |
| Operations | Docker Compose, Nginx, `uv`, pnpm |

## Core Features

- **Author and review:** draft bilingual mathematics question families, inspect validation results and approve suitable content.
- **Compile and distribute:** assemble primary papers and reserves from a blueprint, with configurable sharing constraints and rendered papers and marking schemes.
- **Investigate evidence:** process synthetic images or text and inspect matching signals and uncertainty before confirming scope.
- **Assess and recover:** trace dependencies to affected batches and candidates, check reserves and record an authorized recovery decision.
- **Explore scenarios:** compare synthetic school, state and national-shaped networks, including inventory constraints and sharing trade-offs.

## Essential Commands

| Command | Purpose |
| --- | --- |
| `./manage.sh setup` | Install dependencies and initialize the local database |
| `./manage.sh dev` | Start the local API and web app |
| `./manage.sh status` | Show database and API status |
| `./manage.sh models` | List models on the configured Ollama server |
| `./manage.sh models pull` | Download the configured Ollama models |
| `./manage.sh backup` | Back up the database and artifacts with the API stopped |
| `./manage.sh check` | Check API imports, frontend types and production build |
| `./manage.sh test` | Run backend and frontend tests |
| `./manage.sh eval containment` | Run the synthetic containment comparison |
| `./manage.sh help` | List all management commands |

`./manage.sh reset` recreates the database and discards existing synthetic scenarios; stop the API first. Evaluation runs normally write to ignored `artifacts/evals/`. See the scripts in [`evals/`](evals/) for their inputs and limitations.

## Data, Findings & Limitations

- The demonstration papers, curriculum, evidence and candidate counts are synthetic. The actual 2026 SPM incident supplies context only.
- The [containment results](evals/containment-results.json) compare dependency scopes in one synthetic scenario. They do not show what would have happened in the real incident.
- The slides' 39-case forensic result comes from machine-rendered, correlated evidence from one synthetic compilation; it is not an estimate of real-photo accuracy. The detailed historical report is not retained in the repository; the [forensics evaluation](evals/forensics.py) can generate a new report. Physical photographs of printed papers remain to be evaluated.
- Item checks and structural blueprint constraints do not establish that different papers are psychometrically equivalent. AI drafts need examiner review.
- Strictly independent papers and reserves require enough approved families. Some scenarios permit controlled sharing; the solver may reject an infeasible request.
- The public demo has no authentication or role-based access control and is unsuitable for confidential materials or live examinations. It cannot prevent an insider or printing and distribution breaches.
- Browser-local model downloads, hardware support and server-side Ollama availability affect AI features. The application's suggested matches and recovery options are decision support, not proof of a leak or an automatic examination-board decision.

Built during the ATOX × TAMAPUSC Malaysia AI Hackathon 2026.
