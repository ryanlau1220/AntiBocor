"""Local-first benchmark: the machine, the local models, latency and peak memory of one bounded run, and every network destination.

Run from the repository root with Ollama running:  apps/api/.venv/bin/python evals/local_first.py [--output PATH]
Before importing any third-party or product module, the script removes every
environment variable whose name looks like a credential (it keeps the names,
never the values) and installs an audit hook that counts every socket
connection and address lookup this process makes. PostgreSQL connections are
opened by libpq, outside the hook, so the database destination is recorded from
the engine URL. It then drafts one Variation family through the Studio
pipeline (stopped after 600 s) and analyses the upside-down Sabah page photo
twice through the forensic pipeline, sampling the resident memory of the
Ollama runners and of this process every 0.25 s. Writes
a timestamped artifact and prints a summary. One run on a shared CPU:
it describes this machine at this load, not the models in general.
"""
from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
import ipaddress
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import threading
import time

# Before any third-party or product import: no credentials in the environment, and every socket this process opens is counted.
CREDENTIAL = re.compile(r"KEY|TOKEN|SECRET|PASSWORD|CREDENTIAL", re.IGNORECASE)
REMOVED = sorted(name for name in os.environ if CREDENTIAL.search(name))
for variable in REMOVED:
    del os.environ[variable]
CONNECTED: Counter = Counter()  # (host, port), or a Unix socket path
LOOKED_UP: Counter = Counter()  # hosts passed to getaddrinfo
_counting = threading.RLock()


def _audit(event: str, args: tuple) -> None:
    if event == "socket.connect":
        address = args[1]
        key = tuple(address[:2]) if isinstance(address, tuple) else address.decode() if isinstance(address, bytes) else str(address)
        with _counting:
            CONNECTED[key] += 1
    elif event == "socket.getaddrinfo":
        host = args[0].decode() if isinstance(args[0], bytes) else args[0]
        with _counting:
            LOOKED_UP[host] += 1


sys.addaudithook(_audit)

from output_paths import new_output  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "apps" / "api"))

import anyio  # noqa: E402
import httpx  # noqa: E402
import psutil  # noqa: E402

from antibocor.compiler.fixtures import MARKS, OBJECTIVES, demo_families, demo_request  # noqa: E402
from antibocor.compiler.pdf import render_pdf  # noqa: E402
from antibocor.compiler.service import compile_exam  # noqa: E402
from antibocor.domain.models import Compilation  # noqa: E402
from antibocor.forensics import fusion, synthetic  # noqa: E402
from antibocor.forensics.pipeline import analyse  # noqa: E402
from antibocor.persistence.db import engine  # noqa: E402
from antibocor.studio import StudioError, ollama  # noqa: E402
from antibocor.studio.service import author  # noqa: E402
from antibocor.studio.sources import DEFAULT_SOURCE  # noqa: E402

# The settings module loads the repository's .env, which holds the local database password.
LOADED = sorted(name for name in os.environ if CREDENTIAL.search(name))

INTERVAL = 0.25
DRAFT_LIMIT = 600


def ollama_api(path: str, body: dict | None = None) -> dict:
    """One request to the local Ollama API, without proxies."""
    with httpx.Client(timeout=httpx.Timeout(30.0, connect=3.0), trust_env=False) as client:
        response = client.post(ollama.endpoint() + path, json=body) if body is not None else client.get(ollama.endpoint() + path)
        response.raise_for_status()
        return response.json()


def listed(name: str, entries: list[dict]) -> dict | None:
    """A model's entry in /api/tags or /api/ps; a name without a tag means :latest."""
    names = {name} if ":" in name else {name, f"{name}:latest"}
    return next((entry for entry in entries if entry.get("name") in names or entry.get("model") in names), None)


def loaded() -> list[dict]:
    """The models Ollama holds in memory now, with their loaded size, the part in VRAM and the allocated context."""
    return [{key: entry.get(key) for key in ("name", "size", "size_vram", "context_length")} for entry in ollama_api("/api/ps").get("models", [])]


def cpu_model() -> str:
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as cpuinfo:
            return next(line.split(":", 1)[1].strip() for line in cpuinfo if line.startswith("model name"))
    except (OSError, StopIteration):
        return platform.processor()


def machine() -> dict:
    release = platform.release()
    return {"platform": platform.platform(), "release": release, "wsl": "microsoft" in release.lower(), "machine": platform.machine(), "cpu": cpu_model(),
            "logical_cpus": psutil.cpu_count(), "physical_cpus": psutil.cpu_count(logical=False), "memory_bytes": psutil.virtual_memory().total,
            "python": platform.python_version(), "ollama": ollama_api("/api/version").get("version")}


def model(name: str, digest: str, tags: list[dict]) -> dict:
    shown = ollama_api("/api/show", {"model": name})
    details, info = shown.get("details", {}), shown.get("model_info", {})
    on_disk = listed(name, tags)
    return {"parameter_size": details.get("parameter_size"), "quantization_level": details.get("quantization_level"), "family": details.get("family"),
            "format": details.get("format"), "trained_context_length": info.get(f"{info.get('general.architecture')}.context_length"),
            "weights_digest": digest, "disk_bytes": on_disk.get("size") if on_disk else None}


def runner_model(cmdline: list[str], models: dict[str, str]) -> str:
    """The model a runner serves: its --model path ends in sha256-<digest of the weights blob>."""
    path = cmdline[cmdline.index("--model") + 1] if "--model" in cmdline[:-1] else ""
    blob = re.search(r"sha256-([0-9a-f]{64})$", path)
    return models.get(blob.group(1), f"sha256-{blob.group(1)[:12]}") if blob else "unknown"


@contextmanager
def sampled(models: dict[str, str]) -> Iterator[dict]:
    """Peak resident memory of each Ollama runner, of their sum and of this process while the block runs, sampled every INTERVAL seconds."""
    memory: dict = {"runner_peak_rss_bytes": {}, "runners_sum_peak_rss_bytes": 0, "process_peak_rss_bytes": 0, "samples": 0}
    stop, me = threading.Event(), psutil.Process()

    def sample() -> None:
        while True:
            total = 0
            for proc in psutil.process_iter(["name", "cmdline"]):
                cmdline = proc.info["cmdline"] or []
                if proc.info["name"] != "ollama" or "runner" not in cmdline:
                    continue
                try:
                    rss = proc.memory_info().rss
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
                label = runner_model(cmdline, models)
                memory["runner_peak_rss_bytes"][label] = max(rss, memory["runner_peak_rss_bytes"].get(label, 0))
                total += rss
            memory["runners_sum_peak_rss_bytes"] = max(total, memory["runners_sum_peak_rss_bytes"])
            memory["process_peak_rss_bytes"] = max(me.memory_info().rss, memory["process_peak_rss_bytes"])
            memory["samples"] += 1
            if stop.wait(INTERVAL):
                return

    thread = threading.Thread(target=sample, daemon=True)
    thread.start()
    try:
        yield memory
    finally:
        stop.set()
        thread.join()


def phase(models: dict[str, str], work: Callable[[], dict]) -> dict:
    before = loaded()
    with sampled(models) as memory:
        record = work()
    return {**record, "memory": memory, "loaded_before": before}


def timed(event: dict, started: dict[str, float], seconds: dict[str, float]) -> None:
    """Pair a step's started and finished events by name."""
    if event["type"] != "step":
        return
    if event["status"] == "started":
        started[event["name"]] = time.monotonic()
    elif event["name"] in started:
        seconds[event["name"]] = round(time.monotonic() - started.pop(event["name"]), 2)


def studio_draft() -> dict:
    """One Variation draft through the Studio pipeline: retrieval, at most three model attempts and the gates."""
    objective = OBJECTIVES[1]
    record: dict = {"objective": objective.id}
    started_steps: dict[str, float] = {}
    steps: dict[str, float] = {}

    async def draft() -> None:
        with anyio.fail_after(DRAFT_LIMIT):
            async for event in author(objective, DEFAULT_SOURCE, demo_families(), family_id="bench.variation.001", marks=MARKS[objective.id]):
                timed(event, started_steps, steps)
                if event["type"] == "result":
                    result = event["draft"]
                    record.update(status=result.status, attempts=[a.model_dump(include={"attempt", "latency_ms", "prompt_tokens", "output_tokens"}) for a in result.attempts],
                                  failing_checks=[c.name for c in result.revisions[-1].validation.checks if not c.passed])

    started = time.monotonic()
    try:
        anyio.run(draft)
    except StudioError as exc:
        record.update(status="error", error={"code": exc.code, "message": exc.message})
    except TimeoutError:
        record.update(status="time_limit", error={"code": "time_limit", "message": f"Stopped by the {DRAFT_LIMIT} s limit."})
    return {**record, "seconds": round(time.monotonic() - started, 1), "steps": steps}


def forensic_run(data: bytes, mime: str, compilation: Compilation) -> dict:
    started_steps: dict[str, float] = {}
    steps: dict[str, float] = {}
    started = time.monotonic()
    for event in analyse(data, mime, compilation):
        timed(event, started_steps, steps)
        if event["type"] == "result":
            report = event["report"]
    return {"seconds": round(time.monotonic() - started, 2), "steps": steps, "summary": fusion.summary(report["fusion"], compilation),
            "semantic_status": report["semantic"]["status"]}


def local(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def network() -> dict:
    with _counting:
        connected, looked_up = CONNECTED.most_common(), LOOKED_UP.most_common()
    connections = [{"host": key[0], "port": key[1], "count": count} if isinstance(key, tuple) else {"path": key, "count": count} for key, count in connected]
    lookups = [{"host": host, "count": count} for host, count in looked_up]
    database = {"host": engine.url.host, "port": engine.url.port}
    outside = sorted({f"{c['host']}:{c['port']}" for c in [*connections, database] if "host" in c and not local(c["host"])}
                     | {item["host"] for item in lookups if not local(item["host"])})
    return {"connections": connections, "lookups": lookups, "database": database, "non_local": outside, "all_local": not outside}


def gib(size: int | None) -> str:
    return f"{size / 2**30:.2f} GiB" if size is not None else "-"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, help="output JSON path; defaults to a timestamped artifact")
    args = parser.parse_args()
    args.output = args.output or new_output("local-first")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    started_at, load_start = datetime.now(timezone.utc), os.getloadavg()
    roles = {"authoring": ollama.authoring_model(), "embedding": ollama.embedding_model()}
    try:
        digests = {name: ollama.model_digest(name) for name in roles.values()}
    except StudioError as exc:
        raise SystemExit(exc.message) from None
    host = machine()
    tags = ollama_api("/api/tags").get("models", [])
    models = {name: {"role": role, **model(name, digests[name], tags)} for role, name in roles.items()}
    by_blob = {digest.removeprefix("sha256:"): name for name, digest in digests.items()}

    phases = {"studio_draft": phase(by_blob, studio_draft)}
    compilation = compile_exam(demo_request())
    data, mime, _ = synthetic.demo("page-photo", compilation, lambda form_id: render_pdf(compilation, form_id))
    for run in (1, 2):  # the first run also loads the OCR models into this process
        phases[f"forensic_run_{run}"] = phase(by_blob, lambda: forensic_run(data, mime, compilation))
    after = loaded()
    for name in models:
        models[name]["loaded_after_runs"] = listed(name, after)
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    draft = phases["studio_draft"]
    result = {
        "started_at": started_at.isoformat(timespec="seconds"), "finished_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "commit": commit,
        "sampling_interval_s": INTERVAL,
        "machine": {**host, "load_average_start": [round(x, 2) for x in load_start], "load_average_end": [round(x, 2) for x in os.getloadavg()]},
        "models": models, "phases": phases, "network": network(),
        "credentials": {"removed": REMOVED, "loaded_from_env_file": LOADED, "completed_without_them": draft["status"] in {"validated", "failed"}},
        "notes": ("One run on a CPU shared with another workstream. Peaks are sampled every 0.25 s, so a shorter spike can be missed. "
                  "The audit hook covers this process, not the Ollama server's own sockets."),
    }
    args.output.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n")
    print(f"Report: {args.output}")
    print(f"{host['cpu']}, {host['logical_cpus']} logical CPUs, {gib(host['memory_bytes'])} RAM, {host['platform']}, Ollama {host['ollama']}")
    for name, facts in models.items():
        on = facts["loaded_after_runs"] or {}
        print(f"{name}: {facts['parameter_size']} {facts['quantization_level']}, disk {gib(facts['disk_bytes'])}, loaded {gib(on.get('size'))} "
              f"(VRAM {gib(on.get('size_vram'))}), context {facts['trained_context_length']} trained / {on.get('context_length')} allocated")
    for label, record in phases.items():
        peaks = ", ".join(f"{runner} {gib(rss)}" for runner, rss in record["memory"]["runner_peak_rss_bytes"].items()) or "no runner"
        outcome = record.get("summary") or f"{record['status']}, {len(record.get('attempts', []))} attempts, failing {record.get('failing_checks')}"
        print(f"{label}: {record['seconds']} s, {outcome}; peak RSS {peaks}, this process {gib(record['memory']['process_peak_rss_bytes'])}")
    destinations = ", ".join(f"{c.get('host', c.get('path'))}:{c.get('port', '')} x{c['count']}" for c in result["network"]["connections"])
    database = result["network"]["database"]
    print(f"Connections: {destinations or 'none'}; database {database['host']}:{database['port']}; all local: {result['network']['all_local']}")
    print(f"Credential variables removed: {', '.join(REMOVED) or 'none'}; loaded from .env: {', '.join(LOADED) or 'none'}")
    print(f"Wrote {args.output}")


if __name__ == "__main__":
    main()
