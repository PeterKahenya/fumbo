"""Read the source of a run: fetch or open it, snapshot it, convert it, record it (§5.4)."""

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any, Literal
from urllib.parse import unquote, urlsplit
from uuid import UUID

from sqlalchemy import RowMapping, func, select

from runtime import Runtime, Work, unit_of_work
from sources import SourceError
from sources.convert import Section
from sources.snapshot import (
    load_sections,
    read_source_file,
    record_source,
    snapshot_path,
    store_sections,
    store_snapshot,
)


@dataclass(frozen=True)
class LoadedSource:
    """What a run reads: where it came from, when, its hash and its sections."""

    id: UUID
    origin_uri: str
    sha256: str
    retrieved_at: datetime
    sections: list[Section]


@dataclass(frozen=True)
class _Origin:
    """Where a run's source is, before it is read."""

    kind: Literal["file", "web_page"]
    uri: str
    mime_type: str | None = None
    sha256: str | None = None
    """What a recorded file held when it was found."""


def load_source(runtime: Runtime, run_id: UUID) -> LoadedSource:
    """Return the run's source, reading it unless the run already has.

    A run that is resumed keeps the snapshot it started from, so it never finds a
    page changed halfway through.

    Args:
        runtime: The worker's runtime.
        run_id: The run whose task says what to read.

    Returns:
        The source and its sections.

    Raises:
        SourceError: If it can't be fetched, opened or converted.
    """
    root = runtime.settings.files_root
    with unit_of_work(runtime) as work:
        recorded = _recorded_source(work, run_id)
        origin = _origin(work, run_id)
    if recorded is not None:
        sections = load_sections(root, recorded["sha256"])
        if sections is None:
            raise SourceError("The run's copy of its source is missing.")
        return LoadedSource(
            id=recorded["id"],
            origin_uri=recorded["origin_uri"],
            sha256=recorded["sha256"],
            retrieved_at=recorded["retrieved_at"],
            sections=sections,
        )

    mime_type = origin.mime_type
    if origin.kind == "web_page":
        page = runtime.fetcher.fetch(origin.uri)
        content, mime_type = page.content, page.mime_type
    else:
        content = read_source_file(root, _kept_copy(root, origin.sha256) or origin.uri)
    retrieved_at = datetime.now(UTC)
    snapshot = store_snapshot(root, content)
    sections = load_sections(root, snapshot.sha256)
    if sections is None:
        sections = runtime.converter.convert(content, name=_name(origin), mime_type=mime_type)
        store_sections(root, snapshot.sha256, sections)
    with unit_of_work(runtime) as work:
        source_id = record_source(
            work,
            run_id,
            snapshot,
            kind=origin.kind,
            origin_uri=origin.uri,
            mime_type=mime_type,
            sections=sections,
            retrieved_at=retrieved_at,
        )
    return LoadedSource(source_id, origin.uri, snapshot.sha256, retrieved_at, sections)


def is_unchanged(runtime: Runtime, run_id: UUID, source: LoadedSource) -> bool:
    """Tell whether an automatic run found what its task's last completed run processed.

    Runs an admin started, one-off or re-run, always process their source.
    """
    with unit_of_work(runtime) as work:
        runs, sources = work.tables.runs, work.tables.sources
        run = work.connection.execute(
            select(runs.c.task_id, runs.c.trigger).where(runs.c.id == run_id)
        ).one()
        if run.trigger not in ("recurring", "file_arrival"):
            return False
        last_sha256: Any = work.connection.scalar(
            select(sources.c.sha256)
            .join(runs, runs.c.source_id == sources.c.id)
            .where(
                runs.c.task_id == run.task_id,
                runs.c.status == "completed",
                # A run that skipped its source stored nothing, so it says nothing about it.
                runs.c.summary["source_unchanged"].astext == "false",
            )
            .order_by(runs.c.finished_at.desc())
            .limit(1)
        )
        return bool(last_sha256 == source.sha256)


def _recorded_source(work: Work, run_id: UUID) -> RowMapping | None:
    runs, sources = work.tables.runs, work.tables.sources
    return (
        work.connection.execute(
            select(sources).join(runs, runs.c.source_id == sources.c.id).where(runs.c.id == run_id)
        )
        .mappings()
        .first()
    )


def _origin(work: Work, run_id: UUID) -> _Origin:
    """Find what the run's task points at: a page, a fixed path, an upload or a new file."""
    runs, tasks, files = work.tables.runs, work.tables.tasks, work.tables.files
    row = work.connection.execute(
        select(
            tasks.c.source,
            tasks.c.source_url,
            tasks.c.source_path,
            files.c.path,
            files.c.mime_type,
            files.c.sha256,
        )
        .select_from(runs)
        .join(tasks, tasks.c.id == runs.c.task_id)
        .join(
            files,
            files.c.id == func.coalesce(runs.c.trigger_file_id, tasks.c.upload_id),
            isouter=True,
        )
        .where(runs.c.id == run_id)
    ).one()
    if row.source == "web_page":
        return _Origin("web_page", row.source_url)
    path = row.path or row.source_path
    if path is None:
        raise SourceError("The run has no file to read.")
    return _Origin("file", path, row.mime_type if row.path else None, row.sha256)


def _kept_copy(root: Path, sha256: str | None) -> str | None:
    """Return the path of the copy the scan kept of a file, which may have changed since."""
    if sha256 is None:
        return None
    path = snapshot_path(sha256)
    return path if (root / path).exists() else None


def _name(origin: _Origin) -> str:
    """Name a source for its titles and messages: the file's name, or the page's last part."""
    if origin.kind == "file":
        return PurePosixPath(origin.uri).name
    parts = urlsplit(origin.uri)
    return unquote(PurePosixPath(parts.path).name) or parts.netloc
