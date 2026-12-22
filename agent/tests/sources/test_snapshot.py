"""Snapshots, stored sections, source records and safe file paths (§4.5, F10.2, F10.3)."""

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import pytest

import sources.snapshot
from runtime import Runtime, unit_of_work
from sources import SourceError
from sources.convert import Section
from sources.snapshot import (
    Snapshot,
    load_sections,
    read_source_file,
    record_source,
    store_sections,
    store_snapshot,
)
from tests.conftest import Connection
from tests.factories import insert_run, insert_task

SECTIONS = [Section(index=1, title="Rates", pages=[1, 2], content="| a |")]


def test_content_is_stored_under_its_hash(tmp_path: Path) -> None:
    snapshot = store_snapshot(tmp_path, b"rates")

    digest = hashlib.sha256(b"rates").hexdigest()
    assert snapshot == Snapshot(sha256=digest, path=f"snapshots/{digest}", size_bytes=5)
    assert (tmp_path / snapshot.path).read_bytes() == b"rates"


def test_a_snapshot_is_written_once_and_leaves_no_partial_files(tmp_path: Path) -> None:
    first = store_snapshot(tmp_path, b"rates")
    written = (tmp_path / first.path).stat().st_mtime_ns

    store_snapshot(tmp_path, b"rates")

    assert (tmp_path / first.path).stat().st_mtime_ns == written
    assert len(list((tmp_path / "snapshots").iterdir())) == 1
    assert (tmp_path / first.path).stat().st_mode & 0o222 == 0


def test_converted_sections_are_kept_beside_the_snapshot_and_never_replaced(tmp_path: Path) -> None:
    snapshot = store_snapshot(tmp_path, b"rates")
    assert load_sections(tmp_path, snapshot.sha256) is None

    store_sections(tmp_path, snapshot.sha256, SECTIONS)
    store_sections(tmp_path, snapshot.sha256, [])

    assert load_sections(tmp_path, snapshot.sha256) == SECTIONS
    assert (tmp_path / f"snapshots/{snapshot.sha256}.sections.json").is_file()


def test_a_file_inside_the_files_root_is_read(tmp_path: Path) -> None:
    (tmp_path / "uploads").mkdir()
    (tmp_path / "uploads/rates.csv").write_bytes(b"a,b")

    assert read_source_file(tmp_path, "uploads/rates.csv") == b"a,b"


@pytest.mark.parametrize("path", ["../secret", "/etc/passwd", "link"])
def test_a_path_outside_the_files_root_is_refused(tmp_path: Path, path: str) -> None:
    root = tmp_path / "files"
    root.mkdir()
    (tmp_path / "secret").write_text("x")
    (root / "link").symlink_to(tmp_path / "secret")

    with pytest.raises(SourceError, match="outside"):
        read_source_file(root, path)


def test_a_missing_file_is_a_plain_error(tmp_path: Path) -> None:
    with pytest.raises(SourceError, match=r"rates\.csv could not be found"):
        read_source_file(tmp_path, "uploads/rates.csv")


def test_a_file_over_the_size_limit_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sources.snapshot, "MAX_FILE_BYTES", 3, raising=False)
    (tmp_path / "big.csv").write_bytes(b"1234")

    with pytest.raises(SourceError, match="too large"):
        read_source_file(tmp_path, "big.csv")


def _record(runtime: Runtime, files_root: Path, run_id: UUID, origin: str) -> UUID:
    snapshot = store_snapshot(files_root, b"rates")
    with unit_of_work(runtime) as work:
        return record_source(
            work,
            run_id,
            snapshot,
            kind="web_page",
            origin_uri=origin,
            mime_type="text/html",
            sections=SECTIONS,
            retrieved_at=datetime(2026, 12, 18, 12, 30, tzinfo=UTC),
        )


def test_a_source_is_recorded_once_per_content_and_origin_and_the_run_points_at_it(
    postgresql: Connection, runtime: Runtime, tmp_path: Path
) -> None:
    task = insert_task(postgresql)
    first, second = insert_run(postgresql, task), insert_run(postgresql, task)

    source = _record(runtime, tmp_path, first, "https://example.com/a")

    assert _record(runtime, tmp_path, second, "https://example.com/a") == source
    assert _record(runtime, tmp_path, second, "https://example.com/b") != source
    row = postgresql.execute(
        "SELECT kind, sections, snapshot_path, size_bytes FROM management.sources WHERE id = %s",
        [source],
    ).fetchone()
    assert row is not None
    assert row[0] == "web_page"
    assert row[1] == [{"index": 1, "title": "Rates", "pages": [1, 2]}]
    assert row[2].startswith("snapshots/")
    assert row[3] == 5
    pointer = postgresql.execute(
        "SELECT source_id FROM management.runs WHERE id = %s", [first]
    ).fetchone()
    assert pointer == (source,)
