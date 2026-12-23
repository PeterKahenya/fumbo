"""The shared file storage: every path and file name the service uses goes through here.

`watched/`, `uploads/` and `snapshots/` live under the files root, which the service and
the agent share. Paths and names come from people, so they are never trusted.
"""

import asyncio
import hashlib
import re
import shutil
from collections.abc import AsyncIterable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from uuid import uuid4

from pydantic import BaseModel, TypeAdapter

from errors import ApiError

UPLOADS_FOLDER = "uploads"
WATCHED_FOLDER = "watched"
SNAPSHOTS_FOLDER = "snapshots"
MAX_FILE_BYTES = 200 * 1024 * 1024  # the agent holds a source in memory; it has the same limit
MAX_NAME_BYTES = 200  # file systems allow 255, and the agent adds to names
WRITE_BYTES = 1024 * 1024  # fewer, larger writes, as each one goes through a thread

_UNPRINTABLE_RE = re.compile(r"[\x00-\x1f\x7f\ud800-\udfff]")


@dataclass(frozen=True)
class StoredFile:
    """An upload that is safely on disk."""

    path: str
    """Relative to the files root."""
    name: str
    sha256: str
    size_bytes: int


def resolve_inside_root(root: Path, path: str) -> Path:
    """Return where a relative path leads, following links.

    Args:
        root: The files root.
        path: A path relative to it, as someone gave it.

    Returns:
        The absolute path. Nothing has to exist there yet.

    Raises:
        ValueError: If it's absolute, isn't below the root, or leads out of it.
    """
    root = root.resolve()
    relative = PurePosixPath(path)
    if "\0" not in path and not relative.is_absolute() and ".." not in relative.parts:
        target = (root / relative).resolve()
        if target != root and target.is_relative_to(root):
            return target
    raise ValueError("The file has to be inside Fumbo's file storage.")


def safe_name(name: str) -> str:
    """Return a file name that can't lead anywhere, hide itself or be too long."""
    name = re.split(r"[/\\]", _UNPRINTABLE_RE.sub("", name))[-1].strip().lstrip(".")
    suffix = PurePosixPath(name).suffix if len(PurePosixPath(name).suffix) <= 10 else ""
    stem = name.removesuffix(suffix).encode()[: MAX_NAME_BYTES - len(suffix.encode())]
    return stem.decode(errors="ignore") + suffix or "file"


class _Section(BaseModel):
    index: int
    content: str


_SECTIONS = TypeAdapter(list[_Section])


def read_sections(root: Path, sha256: str) -> dict[int, str]:
    """Return what each section of a source says, as the agent converted it.

    Args:
        root: The files root.
        sha256: The hash of what was read.

    Returns:
        The text by the section's number; empty if it isn't kept any more.
    """
    try:
        stored = (root / SNAPSHOTS_FOLDER / f"{sha256}.sections.json").read_bytes()
    except FileNotFoundError:
        return {}
    return {section.index: section.content for section in _SECTIONS.validate_json(stored)}


async def store_upload(root: Path, name: str, content: AsyncIterable[bytes]) -> StoredFile:
    """Write an upload to a folder of its own, hashing it on the way.

    Args:
        root: The files root.
        name: What the person's file is called.
        content: The file, in pieces.

    Returns:
        Where it is, and what it holds.

    Raises:
        ApiError: 413 if it's too large, or 422 if it's empty. Whatever goes wrong,
            nothing is left on disk.
    """
    name = safe_name(name)
    path = f"{UPLOADS_FOLDER}/{uuid4()}/{name}"
    target = root / path
    digest, size, waiting = hashlib.sha256(), 0, bytearray()
    await asyncio.to_thread(target.parent.mkdir, parents=True)
    try:
        with target.open("xb") as file:
            async for piece in content:
                size += len(piece)
                if size > MAX_FILE_BYTES:
                    limit = f"{MAX_FILE_BYTES // 1024**2} MB"
                    raise ApiError(
                        413, "file_too_large", f"That file is too large. The limit is {limit}."
                    )
                digest.update(piece)
                waiting += piece
                if len(waiting) >= WRITE_BYTES:
                    await asyncio.to_thread(file.write, bytes(waiting))
                    waiting.clear()
            await asyncio.to_thread(file.write, bytes(waiting))
        if size == 0:
            raise ApiError(422, "invalid", "That file is empty.")
    except BaseException:
        remove_upload(root, path)
        raise
    return StoredFile(path=path, name=name, sha256=digest.hexdigest(), size_bytes=size)


def remove_upload(root: Path, path: str) -> None:
    """Delete an upload that isn't going to be used, and its folder."""
    shutil.rmtree((root / path).parent, ignore_errors=True)
