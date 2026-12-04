"""Generated papers and uploaded evidence on the local filesystem, addressed by SHA-256. Every read re-hashes the bytes."""
import hashlib
import os
import re
from collections.abc import Iterable
from pathlib import Path
from tempfile import NamedTemporaryFile

from antibocor import settings


class ArtifactError(Exception):
    pass


def path(sha256: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{64}", sha256):
        raise ValueError("An artifact hash is 64 lowercase hexadecimal characters")
    return settings.artifact_dir() / sha256[:2] / sha256


def write(data: bytes) -> str:
    sha256 = hashlib.sha256(data).hexdigest()
    target = path(sha256)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        with NamedTemporaryFile(dir=target.parent, delete=False) as handle:
            handle.write(data)
        os.replace(handle.name, target)
    return sha256


def read(sha256: str) -> bytes:
    try:
        data = path(sha256).read_bytes()
    except FileNotFoundError as error:
        raise ArtifactError(f"Artifact {sha256} is missing") from error
    if hashlib.sha256(data).hexdigest() != sha256:
        raise ArtifactError(f"Artifact {sha256} does not match its hash")
    return data


def intact(sha256: str) -> bool:
    try:
        read(sha256)
    except ArtifactError:
        return False
    return True


def remove(hashes: Iterable[str]) -> None:
    for sha256 in hashes:
        path(sha256).unlink(missing_ok=True)
