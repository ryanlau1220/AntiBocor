"""Where and how a measurement ran: the machine, the commit, the load and whether Ollama used a GPU.
Imported by the benchmark scripts. It reads system facts and the local Ollama API only; it never changes drivers or the Ollama service.
"""
from __future__ import annotations
import hashlib
import os
from pathlib import Path
import platform
import shutil
import subprocess
import httpx
import psutil
from antibocor.studio import ollama
ROOT = Path(__file__).resolve().parents[1]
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
def _run(*command: str) -> str | None:
    try:
        return subprocess.run(command, capture_output=True, text=True, timeout=30).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
def commit() -> dict:
    """The checked-out commit and whether tracked files differ from it."""
    head = _run("git", "-C", str(ROOT), "rev-parse", "HEAD")
    status = _run("git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no")
    return {"commit": (head or "").strip(), "dirty": bool((status or "").strip())}
def sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
def load() -> dict:
    """The load averages and the six busiest processes, as `ps` reports them."""
    top = (_run("ps", "-eo", "pcpu,comm", "--sort=-pcpu") or "").splitlines()[:6]
    return {"load_average": [round(x, 2) for x in os.getloadavg()], "top_processes": top}
def acceleration() -> dict:
    """What Ollama runs on: its version, the VRAM share of each loaded model, `ollama ps`, the GPU device nodes and tools,
    and the GPU lines of the service log when it is readable without sudo."""
    log = _run("journalctl", "-u", "ollama", "--no-pager", "-n", "400")
    keywords = ("gpu", "vulkan", "rocm", "cuda", "compute", "offload", "library=")
    return {"ollama_version": (_run("ollama", "--version") or "").strip(), "api_ps": loaded(),
            "ollama_ps": (_run("ollama", "ps") or "").strip().splitlines(),
            "dev_dri": os.path.exists("/dev/dri"), "dev_dxg": os.path.exists("/dev/dxg"),
            "vulkaninfo": shutil.which("vulkaninfo") is not None, "rocminfo": shutil.which("rocminfo") is not None,
            "journal_gpu_lines": [line for line in (log or "").splitlines() if any(k in line.lower() for k in keywords)][-12:] if log else None}
