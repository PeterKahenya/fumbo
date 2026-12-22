"""Keep exactly what a run read (architecture §4.5).

Content is stored under its SHA-256 at `snapshots/<sha256>`, and the sections it was
converted into beside it. Neither is ever replaced, so a value's section number keeps
meaning the same text, a resumed run reads what it read before, and the same content
is converted once.
"""

import hashlib
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Literal
from uuid import UUID

from pydantic import TypeAdapter
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from runtime import Work
from sources import SourceError
from sources.convert import Section

SNAPSHOTS_FOLDER = "snapshots"
MAX_FILE_BYTES = 200 * 1024 * 1024  # a source is held in memory while it's converted

_SECTIONS = TypeAdapter(list[Section])


@dataclass(frozen=True)
class Snapshot:
    """Stored content: its hash, its path relative to the files root, and its size."""

    sha256: str
    path: str
    size_bytes: int


def read_source_file(files_root: Path, path: str) -> bytes:
    """Read a file a task points at.

    Args:
        files_root: The shared file storage.
        path: The file's path, relative to the files root.

    Returns:
        The file's content.

    Raises:
        SourceError: If the path leads outside the files root, symlinks included,
            or the file is missing, unreadable or too large.
    """
    root = files_root.resolve()
    target = (root / path).resolve()
    if not target.is_relative_to(root):
        raise SourceError(f"The file {path} is outside Fumbo's file storage.")
    try:
        with target.open("rb") as file:
            content = file.read(MAX_FILE_BYTES + 1)
    except FileNotFoundError as e:
        raise SourceError(f"The file {target.name} could not be found.") from e
    except OSError as e:
        raise SourceError(f"The file {target.name} could not be opened.") from e
    if len(content) > MAX_FILE_BYTES:
        raise SourceError(
            f"The file {target.name} is too large; the limit is {MAX_FILE_BYTES // 1024**2} MB."
        )
    return content


def snapshot_path(sha256: str) -> str:
    """Return where content is kept, relative to the files root."""
    return f"{SNAPSHOTS_FOLDER}/{sha256}"


def store_snapshot(files_root: Path, content: bytes) -> Snapshot:
    """Store content under its hash, unless it is already there."""
    digest = hashlib.sha256(content).hexdigest()
    path = snapshot_path(digest)
    _write_once(files_root / path, content)
    return Snapshot(sha256=digest, path=path, size_bytes=len(content))


def store_sections(files_root: Path, sha256: str, sections: list[Section]) -> None:
    """Store the sections converted from a snapshot, unless it already has some."""
    _write_once(_sections_path(files_root, sha256), _SECTIONS.dump_json(sections))


def load_sections(files_root: Path, sha256: str) -> list[Section] | None:
    """Return the sections stored for a snapshot, or None if it hasn't been converted."""
    try:
        return _SECTIONS.validate_json(_sections_path(files_root, sha256).read_bytes())
    except FileNotFoundError:
        return None


def _sections_path(files_root: Path, sha256: str) -> Path:
    return files_root / SNAPSHOTS_FOLDER / f"{sha256}.sections.json"


def _write_once(target: Path, content: bytes) -> None:
    """Write a read-only file that is either whole or absent, keeping any that exists."""
    if target.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=target.parent, prefix=".partial-", delete=False) as partial:
        temporary = Path(partial.name)
        try:
            partial.write(content)
            partial.flush()
            os.fsync(partial.fileno())
            temporary.chmod(0o444)
            temporary.replace(target)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise


def record_source(
    work: Work,
    run_id: UUID,
    snapshot: Snapshot,
    *,
    kind: Literal["file", "web_page"],
    origin_uri: str,
    mime_type: str | None,
    sections: list[Section],
    retrieved_at: datetime,
) -> UUID:
    """Record a source, once per content and origin, and point the run at it.

    Args:
        work: The unit of work to write in.
        run_id: The run that read the source.
        snapshot: Where its content is stored.
        kind: Whether it is a file or a web page.
        origin_uri: The file's path in the files root, or the page's address.
        mime_type: The type the site or the file declared, if any.
        sections: The converted sections; their titles and pages are recorded.
        retrieved_at: When the content was read.

    Returns:
        The source's id. Content already recorded for this origin keeps its first
        record, retrieval time included.
    """
    table = work.tables.sources
    source_id = work.connection.scalar(
        insert(table)
        .values(
            kind=kind,
            origin_uri=origin_uri,
            sha256=snapshot.sha256,
            snapshot_path=snapshot.path,
            mime_type=mime_type,
            size_bytes=snapshot.size_bytes,
            sections=[section.model_dump(exclude={"content"}) for section in sections],
            retrieved_at=retrieved_at,
        )
        .on_conflict_do_nothing(index_elements=["sha256", "origin_uri"])
        .returning(table.c.id)
    ) or work.connection.scalar(
        select(table.c.id).where(
            table.c.sha256 == snapshot.sha256, table.c.origin_uri == origin_uri
        )
    )
    runs = work.tables.runs
    work.connection.execute(update(runs).where(runs.c.id == run_id).values(source_id=source_id))
    return UUID(str(source_id))
