"""Scanning the watched folder for new files (architecture §5.3).

Beat sends `watch.scan` every 15 seconds; the scan itself runs only once
`watch_interval_seconds` has passed since the last one. A file is picked up once
its size and modification time are the same in two scans in a row, so files still
being copied in are left alone. What each path looked like at the last scan, and
when that was, are kept in Redis; losing them only delays or hastens a scan.
"""

import hashlib
import logging
import mimetypes
import os
import time
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from uuid import UUID

from celery import shared_task
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert

from crud.notifications import notify_admins
from crud.runs import create_run
from runtime import Runtime, unit_of_work, worker_runtime
from sources.snapshot import MAX_FILE_BYTES, store_snapshot

logger = logging.getLogger(__name__)

WATCHED_FOLDER = "watched"
PARTIAL_SUFFIXES = (".part", ".tmp", ".crdownload")  # downloads and copies in progress
OFFICE_LOCK_PREFIX = "~$"  # lock files Office leaves beside an open document
HASH_CHUNK_BYTES = 1024 * 1024


@dataclass(frozen=True)
class ScanResult:
    """What a scan did: whether it ran, and the files it recorded."""

    scanned: bool
    recorded: list[UUID] = field(default_factory=list)


def last_scan_key(runtime: Runtime) -> str:
    """Return the Redis key holding when the watched folder was last scanned."""
    return f"{runtime.redis_prefix}:watch:last_scan"


def scan_watched(runtime: Runtime) -> ScanResult:
    """Scan the watched folder if the interval has passed, and act on files that settled.

    Each new file is hashed and recorded, then matched against the patterns of
    enabled file-arrival tasks. Each matching task gets a run; a file no task
    handles is flagged and the admins are notified.

    Args:
        runtime: The worker's runtime.

    Returns:
        Whether the scan ran, and the files it recorded.
    """
    with runtime.database.engine.connect() as connection:
        settings = runtime.database.tables.system_settings
        interval = connection.scalar(select(settings.c.watch_interval_seconds))
    now = time.time()
    last = runtime.redis.get(last_scan_key(runtime))
    if last is not None and now - float(last) < (interval or 0):
        return ScanResult(scanned=False)
    runtime.redis.set(last_scan_key(runtime), now)

    root = runtime.settings.files_root.resolve()
    seen_key = f"{runtime.redis_prefix}:watch:seen"
    previous = {_text(k): _text(v) for k, v in runtime.redis.hgetall(seen_key).items()}
    current: dict[str, str] = {}
    recorded: list[UUID] = []
    for path in _candidates(root):
        relative = path.relative_to(root).as_posix()
        try:
            stat = path.stat()
            signature = f"{stat.st_size}:{stat.st_mtime_ns}"
            before_signature, _, sha256 = previous.get(relative, "").rpartition(":")
            if before_signature != signature:
                sha256 = ""  # new or still changing; the next scan tells
            elif not sha256:
                sha256 = _sha256(path)
                if file_id := _record(runtime, path, relative, sha256, stat.st_size):
                    recorded.append(file_id)
        except OSError as e:
            logger.warning("Couldn't read %s: %s; the next scan tries again", relative, e)
            continue
        current[relative] = f"{signature}:{sha256}"

    pipeline = runtime.redis.pipeline()
    pipeline.delete(seen_key)
    for relative, state in current.items():
        pipeline.hset(seen_key, relative, state)
    pipeline.execute()
    return ScanResult(scanned=True, recorded=recorded)


def _text(value: bytes | str) -> str:
    return value.decode() if isinstance(value, bytes) else value


def _candidates(root: Path) -> Iterator[Path]:
    """Yield files under `watched/` that may be new: not hidden, partial or outside the root."""
    for folder, folders, names in os.walk(root / WATCHED_FOLDER):
        folders[:] = [name for name in folders if not name.startswith(".")]
        for name in names:
            if name.startswith((".", OFFICE_LOCK_PREFIX)) or name.endswith(PARTIAL_SUFFIXES):
                continue
            path = Path(folder) / name
            target = path.resolve()
            if target.is_relative_to(root) and target.is_file():
                yield path


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        while chunk := file.read(HASH_CHUNK_BYTES):
            digest.update(chunk)
    return digest.hexdigest()


def _record(runtime: Runtime, path: Path, relative: str, sha256: str, size: int) -> UUID | None:
    """Record a settled file and start a run of each task that handles it.

    A file that is too large to be a source isn't copied; its run says so.

    Returns:
        The new file's id, or `None` if this path already had this content.
    """
    name = PurePosixPath(relative).name
    inside_watched = PurePosixPath(relative).relative_to(WATCHED_FOLDER)
    with unit_of_work(runtime) as work:
        files, tasks = work.tables.files, work.tables.tasks
        file_id: UUID | None = work.connection.scalar(
            insert(files)
            .values(
                origin="watched",
                path=relative,
                original_name=name,
                sha256=sha256,
                size_bytes=size,
                mime_type=mimetypes.guess_type(name)[0],
            )
            .on_conflict_do_nothing(index_elements=["origin", "path", "sha256"])
            .returning(files.c.id)
        )
        if file_id is None:
            return None
        watchers = work.connection.execute(
            select(tasks.c.id, tasks.c.watch_pattern).where(
                tasks.c.trigger == "file_arrival", tasks.c.is_enabled, tasks.c.deleted_at.is_(None)
            )
        ).all()
        handlers = [t.id for t in watchers if inside_watched.full_match(t.watch_pattern)]
        if handlers and size <= MAX_FILE_BYTES:
            # Kept now, as another file may take its place before the run starts.
            store_snapshot(runtime.settings.files_root, path.read_bytes())
        for task_id in handlers:
            create_run(work, task_id, "file_arrival", trigger_file_id=file_id)
            work.send("runs.dispatch", str(task_id))
        status = "handled" if handlers else "unhandled"
        work.connection.execute(update(files).where(files.c.id == file_id).values(status=status))
        if not handlers:
            notify_admins(
                work,
                "unhandled_file",
                title=f"No task handles {name}",
                body=f"{relative} arrived in the watched folder, but no task's pattern matches it.",
                file_id=file_id,
            )
    logger.info("Recorded %s: %s", relative, status)
    return file_id


@shared_task(name="watch.scan")
def scan() -> None:
    """Celery task, every 15 seconds from beat: scan the watched folder if it's time."""
    scan_watched(worker_runtime())
