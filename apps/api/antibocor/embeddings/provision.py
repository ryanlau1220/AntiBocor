"""Download the pinned, MIT-licensed BGE-M3 ONNX artifacts as an explicit operator action."""
from __future__ import annotations

import os
import time

import httpx

from antibocor.embeddings import FILES, REVISION, _hash, model_dir

BASE = f"https://huggingface.co/BAAI/bge-m3/resolve/{REVISION}/onnx"


def main() -> None:
    directory = model_dir()
    directory.mkdir(parents=True, exist_ok=True)
    with httpx.Client(follow_redirects=True, timeout=httpx.Timeout(120, connect=20)) as client:
        for name, (size, sha) in FILES.items():
            destination, partial = directory / name, directory / f"{name}.part"
            if destination.is_file() and destination.stat().st_size == size and _hash(destination) == sha:
                print(f"Verified {name}", flush=True)
                continue
            for attempt in range(5):
                offset = partial.stat().st_size if partial.exists() else 0
                if offset == size:
                    if _hash(partial) == sha:
                        break
                    partial.unlink()
                    offset = 0
                if offset > size:
                    partial.unlink()
                    offset = 0
                headers = {"Range": f"bytes={offset}-"} if offset else {}
                print(f"Downloading {name} ({size} bytes; resuming at {offset})", flush=True)
                try:
                    with client.stream("GET", f"{BASE}/{name}", headers=headers) as response:
                        response.raise_for_status()
                        if offset and response.status_code == 206 and not response.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
                            raise ValueError("Server returned an unexpected download range")
                        mode = "ab" if offset and response.status_code == 206 else "wb"
                        with partial.open(mode) as out:
                            for chunk in response.iter_bytes(chunk_size=1024 * 1024):
                                out.write(chunk)
                    break
                except httpx.TransportError:
                    if attempt == 4:
                        raise
                    print("Connection interrupted; resuming download.", flush=True)
                    time.sleep(2 ** attempt)
            if partial.stat().st_size != size or _hash(partial) != sha:
                raise SystemExit(f"Download failed verification: {name}; partial file retained at {partial}")
            os.replace(partial, destination)
            print(f"Verified {name}", flush=True)
    print(f"Model assets ready in {directory}")


if __name__ == "__main__":
    main()
