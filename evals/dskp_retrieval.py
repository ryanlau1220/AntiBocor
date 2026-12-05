"""Measure curriculum retrieval per objective on a local copy of the DSKP with the real BGE-M3 model.

Run from apps/api, with POSTGRES_DB naming a database created by
`uv run python -m antibocor.bootstrap --recreate` (it holds the vector cache):

    uv run python ../../evals/dskp_retrieval.py --pdf PATH [--output PATH]

The PDF is imported with the app's make_pdf_source and never stored. For each
objective the script scores every learning standard twice, against the
objective's titles only (the query before the vocabulary expansion) and against
the expanded query the app uses, and records the top three with their codes,
pages, headings, scores and whether they belong to the objective's DSKP topic.
It does the same on the synthetic curriculum with its objective tags removed,
then runs the app's retrieval, which abstains below ABSTAIN_SEMANTIC, on both
sources. The report holds no source text beyond excerpts of at most 200
characters.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time

import httpx
import pdfplumber

from output_paths import new_output

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))

from antibocor.compiler.fixtures import CHUNKS, OBJECTIVES  # noqa: E402
from antibocor.embeddings import OllamaBgeM3, provider  # noqa: E402
from antibocor.persistence.vectors import chunk_vectors  # noqa: E402
from antibocor.studio import ollama  # noqa: E402
from antibocor.studio.retrieval import ABSTAIN_SEMANTIC, embed_candidates, query, retrieve, score  # noqa: E402
from antibocor.studio.sources import DEFAULT_SOURCE, Source, make_pdf_source  # noqa: E402

# Relevance labels: the pages of each objective's learning standards in the BPK DSKP KSSM Mathematics
# Form 4 and 5, English edition (2019), with this sha256. Linear equations in one variable has no topic there.
LABELLED_SHA256 = "1de8ad1cfc23fd7bf0ff9df3e13d0af016af8c6f22d424113824347eada83919"
TOPIC_PAGES = {"algebra.linear": set(), "relations.variation": {92, 93}, "consumer.money": {86, 102, 106}, "measurement.motion": {72}}
TOP = 3


def titles(objective) -> str:
    return f"{objective.title.ms} {objective.title.en}"


def ollama_get(path: str) -> dict:
    with httpx.Client(timeout=httpx.Timeout(30.0, connect=3.0), trust_env=False) as client:
        response = client.get(ollama.endpoint() + path)
        response.raise_for_status()
        return response.json()


def command(*args: str) -> str | None:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=30, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def load() -> dict:
    top = command("ps", "-eo", "pcpu,comm", "--sort=-pcpu")
    return {"load_average": [round(x, 2) for x in os.getloadavg()], "top_processes": top.splitlines()[1:6] if top else None}


def hardware() -> dict:
    cpu = next((line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines() if line.startswith("model name")), platform.processor())
    memory = next(int(line.split()[1]) * 1024 for line in Path("/proc/meminfo").read_text().splitlines() if line.startswith("MemTotal"))
    return {"cpu": cpu, "logical_cpus": os.cpu_count(), "memory_bytes": memory, "platform": platform.platform(), "python": platform.python_version(),
            "ollama": command("ollama", "--version")}


def ranked(text: str, source: Source, embedding: OllamaBgeM3, relevant: set[str]) -> dict:
    cache_key = embedding.fingerprint
    vector, _ = embed_candidates(source.chunks, text, embedding)
    scored = score(text, source.chunks, chunk_vectors.similarities(cache_key, vector, [c.sha256 for c in source.chunks]))
    on_topic = [item for item in scored if item.chunk_id in relevant]
    off_topic = [item for item in scored if item.chunk_id not in relevant]
    return {
        "best_score": scored[0].score,
        "best_semantic": max(item.semantic for item in scored),
        "best_relevant_semantic": max((item.semantic for item in on_topic), default=None),
        "best_irrelevant_semantic": max((item.semantic for item in off_topic), default=None),
        "relevant_in_top_3": sum(item.chunk_id in relevant for item in scored[:TOP]),
        "first_relevant_rank": next((i for i, item in enumerate(scored, 1) if item.chunk_id in relevant), None),
        "best_relevant_score": on_topic[0].score if on_topic else None,
        "best_irrelevant_score": off_topic[0].score if off_topic else None,
        "top": [{**item.model_dump(exclude={"sha256"}), "relevant": item.chunk_id in relevant} for item in scored[:TOP]],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pdf", type=Path, required=True, help="Local DSKP PDF (never committed)")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args()
    output = args.output or new_output("dskp-retrieval")
    started_at, before = datetime.now(timezone.utc), load()

    data = args.pdf.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    with pdfplumber.open(args.pdf) as pdf:
        pages = len(pdf.pages)
    clock = time.monotonic()
    dskp = make_pdf_source("dskp-local", args.pdf.name, data, "Local copy, not redistributed", "Bahagian Pembangunan Kurikulum, KPM")
    import_seconds = round(time.monotonic() - clock, 2)
    labelled = digest == LABELLED_SHA256

    embedding = provider()
    if not isinstance(embedding, OllamaBgeM3):
        raise SystemExit("This evaluation measures Ollama embeddings; set EMBEDDING_PROVIDER=ollama.")
    model = embedding.name
    weights = ollama.model_digest(model)
    tag = next((m for m in ollama_get("/api/tags")["models"] if m["name"] in {model, f"{model}:latest"}), {})
    clock = time.monotonic()
    embed_candidates(dskp.chunks, titles(OBJECTIVES[0]), embedding)
    embed_seconds = round(time.monotonic() - clock, 2)
    loaded = next((m for m in ollama_get("/api/ps").get("models", []) if m.get("name") in {model, f"{model}:latest"}), {})

    untagged = DEFAULT_SOURCE.model_copy(update={"chunks": [c.model_copy(update={"objective_id": None}) for c in DEFAULT_SOURCE.chunks]})
    objectives = {}
    for objective in OBJECTIVES:
        relevant = {c.id for c in dskp.chunks if c.page in TOPIC_PAGES[objective.id]} if labelled else set()
        decision = retrieve(dskp, objective)
        objectives[objective.id] = {
            "title": objective.title.en,
            "standards": [ref.model_dump() for ref in objective.standards],
            "relevant_chunks": len(relevant),
            "dskp": {"titles_only": ranked(titles(objective), dskp, embedding, relevant),
                     "expanded": ranked(query(objective), dskp, embedding, relevant)},
            "synthetic_untagged": {"titles_only": ranked(titles(objective), untagged, embedding, {CHUNKS[objective.id]}),
                                   "expanded": ranked(query(objective), untagged, embedding, {CHUNKS[objective.id]})},
            "retrieval": {"dskp": {"abstained": decision.abstained, "best_semantic": decision.best_semantic, "chunks": [c.chunk_id for c in decision.chunks]},
                          "synthetic": retrieve(DEFAULT_SOURCE, objective).model_dump(include={"abstained", "mapped", "best_semantic"})},
        }

    report = {
        "started_at": started_at.isoformat(), "finished_at": datetime.now(timezone.utc).isoformat(),
        "commit": command("git", "-C", str(ROOT), "rev-parse", "HEAD"), "dirty": bool(command("git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no")),
        "pdf": {"name": args.pdf.name, "sha256": digest, "pages": pages, "labelled": labelled, "chunks": len(dskp.chunks),
                "chunk_pages": len({c.page for c in dskp.chunks}), "standards": sum(1 for c in dskp.chunks if c.code), "import_seconds": import_seconds},
        "embedding": {"model": model, "weights_digest": weights, "manifest_digest": tag.get("digest"), "quantization": tag.get("details", {}).get("quantization_level"),
                      "first_embedding_seconds": embed_seconds, "resident_bytes": loaded.get("size"), "size_vram": loaded.get("size_vram")},
        "abstain_semantic": ABSTAIN_SEMANTIC,
        "hardware": hardware(), "load_start": before, "load_end": load(),
        "objectives": objectives,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    main()
