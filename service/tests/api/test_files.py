"""Uploading files, and the ones no task handles (spec 5)."""

import hashlib
from collections.abc import AsyncIterator
from pathlib import Path
from uuid import UUID

import httpx
import pytest

from tests.conftest import Connection
from tests.factories import insert_file, value_of
from utils import files

CSV = b"currency,rate\nUSD,129.41\n"


def everything_in(root: Path) -> list[str]:
    """List the files, and the folders of single uploads."""
    return sorted(
        p.relative_to(root).as_posix()
        for p in root.rglob("*")
        if p.is_file() or p.parent.name == "uploads"
    )


async def test_an_upload_is_stored_and_recorded(
    admin: httpx.AsyncClient, files_root: Path, postgresql: Connection
) -> None:
    response = await admin.post(
        "/api/files",
        params={"name": "../rates.csv"},
        content=CSV,
        headers={"Content-Type": "text/csv"},
    )

    assert response.status_code == 201
    uploaded = response.json()
    assert (uploaded["name"], uploaded["size_bytes"]) == ("rates.csv", len(CSV))
    row = postgresql.execute(
        "SELECT f.origin::text, f.path, f.sha256, f.mime_type, f.status::text, u.email"
        " FROM management.files f JOIN management.users u ON u.id = f.uploaded_by WHERE f.id = %s",
        [uploaded["id"]],
    ).fetchone()
    assert row is not None
    folder = Path(row[1]).parent
    assert row == (
        "upload",
        f"{folder}/rates.csv",
        hashlib.sha256(CSV).hexdigest(),
        "text/csv",
        "handled",
        "admin@example.com",
    )
    assert folder.parent == Path("uploads")
    assert UUID(folder.name)
    assert (files_root / row[1]).read_bytes() == CSV


async def test_an_upload_can_be_larger_than_other_requests(admin: httpx.AsyncClient) -> None:
    response = await admin.post(
        "/api/files", params={"name": "big.pdf"}, content=b"x" * 3 * 1024 * 1024
    )

    assert (response.status_code, response.json()["size_bytes"]) == (201, 3 * 1024 * 1024)


async def _in_pieces() -> AsyncIterator[bytes]:
    for _ in range(4):
        yield b"x" * 40


@pytest.mark.parametrize("streamed", [True, False])
async def test_an_upload_over_the_limit_leaves_nothing_behind(
    admin: httpx.AsyncClient, files_root: Path, monkeypatch: pytest.MonkeyPatch, streamed: bool
) -> None:
    monkeypatch.setattr(files, "MAX_FILE_BYTES", 100)

    response = await admin.post(
        "/api/files",
        params={"name": "big.pdf"},
        content=_in_pieces() if streamed else b"x" * 160,
    )

    assert (response.status_code, response.json()["code"]) == (413, "file_too_large")
    assert everything_in(files_root) == []


async def test_an_empty_upload_is_refused(admin: httpx.AsyncClient, files_root: Path) -> None:
    response = await admin.post("/api/files", params={"name": "empty.csv"}, content=b"")

    assert (response.status_code, response.json()["code"]) == (422, "invalid")
    assert everything_in(files_root) == []


async def test_an_upload_that_breaks_off_leaves_nothing_behind(
    admin: httpx.AsyncClient, files_root: Path, postgresql: Connection
) -> None:
    async def _breaks_off() -> AsyncIterator[bytes]:
        yield CSV
        raise ConnectionResetError

    response = await admin.post("/api/files", params={"name": "rates.csv"}, content=_breaks_off())

    assert response.status_code == 500
    assert everything_in(files_root) == []
    assert value_of(postgresql, "SELECT count(*) FROM management.files") == 0


async def test_an_upload_that_cannot_be_recorded_leaves_nothing_behind(
    admin: httpx.AsyncClient, files_root: Path, postgresql: Connection
) -> None:
    postgresql.execute("ALTER TABLE management.files ADD CHECK (size_bytes = 0)")
    postgresql.commit()

    response = await admin.post("/api/files", params={"name": "rates.csv"}, content=CSV)

    assert response.status_code == 500
    assert everything_in(files_root) == []


async def test_an_upload_from_an_explorer_is_not_read(
    explorer: httpx.AsyncClient, files_root: Path
) -> None:
    read = []

    async def _content() -> AsyncIterator[bytes]:
        read.append(CSV)
        yield CSV

    response = await explorer.post("/api/files", params={"name": "a.csv"}, content=_content())

    assert (response.status_code, read) == (403, [])
    assert everything_in(files_root) == []


async def test_no_database_connection_is_held_while_a_file_arrives(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    held = []

    async def _slowly() -> AsyncIterator[bytes]:
        yield CSV
        held.append(
            value_of(
                postgresql,
                "SELECT count(*) FROM pg_stat_activity WHERE usename = 'fumbo_service'"
                " AND state LIKE 'idle in transaction%%'",
            )
        )
        yield CSV

    response = await admin.post("/api/files", params={"name": "a.csv"}, content=_slowly())

    assert (response.status_code, held) == (201, [0])


async def test_the_files_no_task_handles_are_listed_newest_first(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    insert_file(postgresql, "watched/a.pdf", discovered_at="2026-12-01T10:00:00Z")
    insert_file(postgresql, "watched/cbk/b.pdf", discovered_at="2026-12-02T10:00:00Z")
    insert_file(postgresql, "watched/c.pdf", status="handled")

    listed = (await admin.get("/api/files", params={"status": "unhandled"})).json()["files"]

    assert [(f["name"], f["watched_path"]) for f in listed] == [
        ("b.pdf", "cbk/b.pdf"),
        ("a.pdf", "a.pdf"),
    ]


async def test_an_ignored_file_leaves_the_list(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    file_id = insert_file(postgresql, "watched/a.pdf")

    response = await admin.patch(f"/api/files/{file_id}", json={"status": "ignored"})

    assert (response.status_code, response.json()["status"]) == (200, "ignored")
    listed = (await admin.get("/api/files", params={"status": "unhandled"})).json()
    assert listed == {"files": []}


async def test_only_a_file_no_task_handles_can_be_ignored(
    admin: httpx.AsyncClient, postgresql: Connection
) -> None:
    file_id = insert_file(postgresql, "watched/a.pdf", status="handled")

    response = await admin.patch(f"/api/files/{file_id}", json={"status": "ignored"})

    assert (response.status_code, response.json()["code"]) == (409, "file_not_unhandled")


async def test_a_file_that_does_not_exist_is_not_found(admin: httpx.AsyncClient) -> None:
    response = await admin.patch(
        "/api/files/0198c5a0-0000-7000-8000-000000000001", json={"status": "ignored"}
    )

    assert response.status_code == 404
