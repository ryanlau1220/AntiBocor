"""Create isolated output paths without overwriting checked-in evaluation evidence."""
from datetime import datetime, timezone
from pathlib import Path
from tempfile import mkdtemp


def new_output(name: str, *, directory: bool = False) -> Path:
    root = Path(__file__).resolve().parents[1] / "artifacts" / "evals"
    root.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    run = Path(mkdtemp(prefix=f"{name}-{timestamp}-", dir=root))
    return run if directory else run / "report.json"
