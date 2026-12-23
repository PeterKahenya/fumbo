"""Scanning the watched folder for new files (architecture §5.3, plan F6.2 and F7.1)."""

import hashlib
import os
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import pytest
import time_machine

from runtime import Runtime
from tasks.runs import execute_run
from tasks.watch import last_scan_key, scan_watched
from tests.agent_helpers import playing, run_row, turn
from tests.conftest import Connection
from tests.doubles import RecordingSender
from tests.factories import insert_task, insert_user, update_settings

START = datetime(2026, 12, 18, 9, 0, tzinfo=UTC)
INTERVAL_SECONDS = 60


@pytest.fixture
def files_root(tmp_path: Path) -> Path:
    """An empty files root with its watched folder."""
    (tmp_path / "watched").mkdir()
    return tmp_path


@pytest.fixture
def watching(runtime: Runtime, files_root: Path, postgresql: Connection) -> Runtime:
    """The runtime with its files root in a temporary folder, scanning every minute."""
    update_settings(postgresql, watch_interval_seconds=INTERVAL_SECONDS)
    return replace(runtime, settings=runtime.settings.model_copy(update={"files_root": files_root}))


@pytest.fixture
def clock() -> Iterator[time_machine.Traveller]:
    """A frozen clock starting at `START`; `shift` moves it on."""
    with time_machine.travel(START, tick=False) as traveller:
        yield traveller


def _watch_task(postgresql: Connection, pattern: str, **overrides: object) -> UUID:
    values: dict[str, object] = {
        "source": "watched",
        "watch_pattern": pattern,
        "trigger": "file_arrival",
        "source_url": None,
    }
    return insert_task(postgresql, **(values | overrides))


def _drop(files_root: Path, relative: str, content: bytes = b"rates") -> Path:
    path = files_root / "watched" / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


def _settle(runtime: Runtime, clock: time_machine.Traveller) -> None:
    """Scan twice, a full interval apart, so files that stayed the same are picked up."""
    for _ in range(2):
        clock.shift(timedelta(seconds=INTERVAL_SECONDS + 1))
        scan_watched(runtime)


def _files(postgresql: Connection) -> list[tuple[object, ...]]:
    rows = postgresql.execute(
        "SELECT path, origin, status FROM management.files ORDER BY path, discovered_at"
    ).fetchall()
    return [tuple(row) for row in rows]


def _runs(postgresql: Connection, task_id: UUID) -> list[tuple[object, ...]]:
    rows = postgresql.execute(
        "SELECT r.trigger, f.path FROM management.runs r "
        "JOIN management.files f ON f.id = r.trigger_file_id WHERE r.task_id = %s",
        [task_id],
    ).fetchall()
    return [tuple(row) for row in rows]


# --- Throttling ----------------------------------------------------------------------------


def test_a_scan_is_skipped_until_the_interval_has_passed(
    watching: Runtime, clock: time_machine.Traveller, files_root: Path
) -> None:
    assert scan_watched(watching).scanned is True

    clock.shift(timedelta(seconds=INTERVAL_SECONDS - 1))
    assert scan_watched(watching).scanned is False

    clock.shift(timedelta(seconds=2))
    assert scan_watched(watching).scanned is True


def test_a_changed_interval_applies_from_the_next_check(
    postgresql: Connection, watching: Runtime, clock: time_machine.Traveller
) -> None:
    scan_watched(watching)
    update_settings(postgresql, watch_interval_seconds=5)

    clock.shift(timedelta(seconds=6))

    assert scan_watched(watching).scanned is True


def test_losing_the_last_scan_time_only_makes_the_next_scan_early(
    watching: Runtime, clock: time_machine.Traveller
) -> None:
    scan_watched(watching)
    watching.redis.delete(last_scan_key(watching))

    assert scan_watched(watching).scanned is True


# --- New files -----------------------------------------------------------------------------


def test_a_new_file_starts_a_run_of_the_task_whose_pattern_matches(
    postgresql: Connection,
    watching: Runtime,
    clock: time_machine.Traveller,
    files_root: Path,
    sender: RecordingSender,
) -> None:
    task_id = _watch_task(postgresql, "cbk/*.pdf")
    _drop(files_root, "cbk/bulletin.pdf")

    _settle(watching, clock)

    assert _files(postgresql) == [("watched/cbk/bulletin.pdf", "watched", "handled")]
    assert _runs(postgresql, task_id) == [("file_arrival", "watched/cbk/bulletin.pdf")]
    assert sender.sent == [("runs.dispatch", (str(task_id),))]


def test_a_new_file_is_recorded_with_its_hash_size_and_type(
    postgresql: Connection, watching: Runtime, clock: time_machine.Traveller, files_root: Path
) -> None:
    _watch_task(postgresql, "*.csv")
    _drop(files_root, "rates.csv", b"a,b\n1,2\n")

    _settle(watching, clock)

    row = postgresql.execute(
        "SELECT original_name, sha256, size_bytes, mime_type FROM management.files"
    ).fetchone()
    assert row == ("rates.csv", hashlib.sha256(b"a,b\n1,2\n").hexdigest(), 8, "text/csv")


def test_double_star_patterns_match_files_in_any_folder(
    postgresql: Connection, watching: Runtime, clock: time_machine.Traveller, files_root: Path
) -> None:
    task_id = _watch_task(postgresql, "**/*.xlsx")
    _drop(files_root, "a/b/rates.xlsx")
    _drop(files_root, "top.xlsx")

    _settle(watching, clock)

    assert sorted(str(path) for _, path in _runs(postgresql, task_id)) == [
        "watched/a/b/rates.xlsx",
        "watched/top.xlsx",
    ]


def test_a_file_that_matches_several_tasks_starts_a_run_of_each(
    postgresql: Connection, watching: Runtime, clock: time_machine.Traveller, files_root: Path
) -> None:
    first = _watch_task(postgresql, "*.pdf")
    second = _watch_task(postgresql, "bulletin*")
    _drop(files_root, "bulletin.pdf")

    _settle(watching, clock)

    assert len(_runs(postgresql, first)) == 1
    assert len(_runs(postgresql, second)) == 1


def test_disabled_and_deleted_tasks_do_not_handle_files(
    postgresql: Connection, watching: Runtime, clock: time_machine.Traveller, files_root: Path
) -> None:
    _watch_task(postgresql, "*.pdf", is_enabled=False)
    _watch_task(postgresql, "*.pdf", deleted_at=START)
    _drop(files_root, "bulletin.pdf")

    _settle(watching, clock)

    assert _files(postgresql) == [("watched/bulletin.pdf", "watched", "unhandled")]


def test_a_file_no_task_handles_is_flagged_and_admins_are_notified(
    postgresql: Connection,
    watching: Runtime,
    clock: time_machine.Traveller,
    files_root: Path,
    sender: RecordingSender,
) -> None:
    admin = insert_user(postgresql, "ada@example.com", "admin")
    _drop(files_root, "mystery.pdf")

    _settle(watching, clock)

    assert _files(postgresql) == [("watched/mystery.pdf", "watched", "unhandled")]
    row = postgresql.execute(
        "SELECT user_id, kind, title, file_id IS NOT NULL FROM management.notifications"
    ).fetchone()
    assert row == (admin, "unhandled_file", "No task handles mystery.pdf", True)
    assert [name for name, _ in sender.sent] == ["notify.email"]


# --- Files that aren't ready, or aren't new ------------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        ".hidden.pdf",
        ".cache/rates.pdf",
        "rates.pdf.part",
        "rates.tmp",
        "rates.crdownload",
        "~$rates.xlsx",
    ],
)
def test_hidden_and_partial_files_are_ignored(
    postgresql: Connection,
    watching: Runtime,
    clock: time_machine.Traveller,
    files_root: Path,
    name: str,
) -> None:
    _watch_task(postgresql, "**/*")
    _drop(files_root, name)

    _settle(watching, clock)

    assert _files(postgresql) == []


def test_a_file_still_being_written_is_picked_up_once_it_settles(
    postgresql: Connection, watching: Runtime, clock: time_machine.Traveller, files_root: Path
) -> None:
    _watch_task(postgresql, "*.pdf")
    path = _drop(files_root, "bulletin.pdf", b"part one")
    clock.shift(timedelta(seconds=INTERVAL_SECONDS + 1))
    scan_watched(watching)

    path.write_bytes(b"part one, part two")
    clock.shift(timedelta(seconds=INTERVAL_SECONDS + 1))
    scan_watched(watching)
    assert _files(postgresql) == []

    clock.shift(timedelta(seconds=INTERVAL_SECONDS + 1))
    scan_watched(watching)
    assert _files(postgresql) == [("watched/bulletin.pdf", "watched", "handled")]


def test_the_same_file_is_detected_once(
    postgresql: Connection, watching: Runtime, clock: time_machine.Traveller, files_root: Path
) -> None:
    task_id = _watch_task(postgresql, "*.pdf")
    _drop(files_root, "bulletin.pdf")

    _settle(watching, clock)
    _settle(watching, clock)

    assert len(_runs(postgresql, task_id)) == 1


def test_the_same_file_is_detected_once_even_after_the_scan_state_is_lost(
    postgresql: Connection,
    watching: Runtime,
    clock: time_machine.Traveller,
    files_root: Path,
    redis_prefix: str,
) -> None:
    task_id = _watch_task(postgresql, "*.pdf")
    _drop(files_root, "bulletin.pdf")
    _settle(watching, clock)

    for key in watching.redis.scan_iter(f"{redis_prefix}:*"):
        watching.redis.delete(key)
    _settle(watching, clock)

    assert len(_runs(postgresql, task_id)) == 1


def test_new_content_at_the_same_path_is_a_new_file(
    postgresql: Connection, watching: Runtime, clock: time_machine.Traveller, files_root: Path
) -> None:
    task_id = _watch_task(postgresql, "*.pdf")
    path = _drop(files_root, "bulletin.pdf", b"week 1")
    _settle(watching, clock)

    path.write_bytes(b"week 2, longer")
    os.utime(path, (START.timestamp() + 3600, START.timestamp() + 3600))
    _settle(watching, clock)

    assert len(_runs(postgresql, task_id)) == 2


def test_a_symlink_pointing_out_of_the_files_root_is_ignored(
    postgresql: Connection,
    watching: Runtime,
    clock: time_machine.Traveller,
    files_root: Path,
    tmp_path_factory: pytest.TempPathFactory,
) -> None:
    _watch_task(postgresql, "*")
    outside = tmp_path_factory.mktemp("outside") / "secret.txt"
    outside.write_text("not yours")
    (files_root / "watched" / "secret.txt").symlink_to(outside)

    _settle(watching, clock)

    assert _files(postgresql) == []


# --- Files that can't be read, or don't stay -------------------------------------------------


def test_a_file_that_cannot_be_read_does_not_hold_up_the_others(
    watching: Runtime,
    clock: time_machine.Traveller,
    files_root: Path,
    postgresql: Connection,
    caplog: pytest.LogCaptureFixture,
) -> None:
    locked = _drop(files_root, "a.csv")
    locked.chmod(0)
    _drop(files_root, "b.csv")

    _settle(watching, clock)

    assert [row[0] for row in _files(postgresql)] == ["watched/b.csv"]
    assert "watched/a.csv" in caplog.text
    locked.chmod(0o644)
    _settle(watching, clock)
    assert [row[0] for row in _files(postgresql)] == ["watched/a.csv", "watched/b.csv"]


def test_a_run_reads_the_file_that_started_it_even_if_it_was_replaced_since(
    watching: Runtime, clock: time_machine.Traveller, files_root: Path, postgresql: Connection
) -> None:
    task_id = _watch_task(postgresql, "*.csv")
    for content in (b"Day,KES\n14,129.33\n", b"Day,KES\n15,129.41\n"):
        _drop(files_root, "rates.csv", content)
        _settle(watching, clock)
    (files_root / "watched" / "rates.csv").unlink()

    runs = postgresql.execute(
        "SELECT id FROM management.runs WHERE task_id = %s ORDER BY number", [task_id]
    ).fetchall()
    for (run_id,) in runs:
        postgresql.execute(
            "UPDATE management.runs SET dispatched_at = now() WHERE id = %s", [run_id]
        )
        postgresql.commit()
        execute_run(playing(watching, turn(says="Done.")), run_id)
        assert run_row(postgresql, run_id)["status"] == "completed"

    read = postgresql.execute(
        "SELECT f.sha256 = s.sha256 FROM management.runs r "
        "JOIN management.files f ON f.id = r.trigger_file_id "
        "JOIN management.sources s ON s.id = r.source_id"
    ).fetchall()
    assert read == [(True,), (True,)]


def test_a_file_no_task_handles_is_not_copied(
    watching: Runtime, clock: time_machine.Traveller, files_root: Path
) -> None:
    _drop(files_root, "notes.txt")

    _settle(watching, clock)

    assert not (files_root / "snapshots").exists()
