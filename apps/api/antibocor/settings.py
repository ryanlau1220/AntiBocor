"""Configuration from the environment and the repository's .env file."""
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import URL

ROOT = Path(__file__).resolve().parents[3]
load_dotenv(ROOT / ".env")


def _required(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} is not set; copy .env.example to {ROOT / '.env'}")
    return value


def postgres_url(database: str | None = None) -> URL:
    # Local Compose publishes 127.0.0.1:5433; deployments can select another endpoint.
    return URL.create(
        "postgresql+psycopg",
        username=_required("POSTGRES_USER"),
        password=_required("POSTGRES_PASSWORD"),
        host=os.environ.get("POSTGRES_HOST", "127.0.0.1"),
        port=int(os.environ.get("POSTGRES_PORT", "5433")),
        database=database or _required("POSTGRES_DB"),
    )


def artifact_dir() -> Path:
    path = Path(os.environ.get("ARTIFACT_DIR") or "artifacts")
    return path if path.is_absolute() else ROOT / path
