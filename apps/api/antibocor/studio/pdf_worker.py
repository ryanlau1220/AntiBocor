"""Run bounded PDF curriculum extraction in a terminable subprocess."""
from __future__ import annotations

import base64
import json
import subprocess
import sys
from pathlib import Path

from antibocor.studio.sources import Source, make_pdf_source


def extract_pdf(source_id: str, title: str, data: bytes, license: str, attribution: str) -> Source:
    payload = {"source_id": source_id, "title": title, "data": base64.b64encode(data).decode("ascii"),
               "license": license, "attribution": attribution}
    try:
        result = subprocess.run([sys.executable, "-m", "antibocor.studio.pdf_worker"], input=json.dumps(payload), text=True,
                                capture_output=True, timeout=60, check=False, cwd=Path(__file__).resolve().parents[2])
    except subprocess.TimeoutExpired as exc:
        raise ValueError("PDF extraction exceeded its 60-second limit") from exc
    if result.returncode:
        raise ValueError("PDF extraction failed; check that the document is a valid text-based PDF")
    try:
        response = json.loads(result.stdout)
        if "error" in response:
            raise ValueError(response["error"])
        return Source.model_validate(response["source"])
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise ValueError("PDF extraction returned an invalid result") from exc


def main() -> None:
    try:
        payload = json.load(sys.stdin)
        source = make_pdf_source(payload["source_id"], payload["title"], base64.b64decode(payload["data"], validate=True),
                                 payload["license"], payload["attribution"])
        result = {"source": source.model_dump(mode="json")}
    except (ValueError, KeyError, TypeError) as exc:
        result = {"error": str(exc)}
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()
