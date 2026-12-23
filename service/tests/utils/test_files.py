"""Paths and names that come from people stay inside the files root (architecture §5.12)."""

from pathlib import Path

import pytest

from utils.files import MAX_NAME_BYTES, resolve_inside_root, safe_name


@pytest.mark.parametrize("path", ["uploads/a/rates.pdf", "watched/cbk/bulletin 12.pdf", "a.csv"])
def test_an_ordinary_path_leads_into_the_files_root(files_root: Path, path: str) -> None:
    assert resolve_inside_root(files_root, path) == files_root.resolve() / path


@pytest.mark.parametrize(
    "path",
    ["../x", "/etc/passwd", "watched/../../x", "..", "", ".", "watched/..", "a\0b"],
)
def test_a_path_that_leads_out_is_refused(files_root: Path, path: str) -> None:
    with pytest.raises(ValueError, match="inside Fumbo's file storage"):
        resolve_inside_root(files_root, path)


def test_a_link_that_leads_out_is_refused(files_root: Path, tmp_path: Path) -> None:
    (tmp_path / "secret.txt").write_text("secret")
    (files_root / "link.txt").symlink_to(tmp_path / "secret.txt")

    with pytest.raises(ValueError, match="inside Fumbo's file storage"):
        resolve_inside_root(files_root, "link.txt")


@pytest.mark.parametrize(
    ("given", "kept"),
    [
        ("Bulletin 12.pdf", "Bulletin 12.pdf"),
        ("../../etc/passwd", "passwd"),
        ("C:\\Users\\amina\\rates.csv", "rates.csv"),
        ("ra\0te\ns.csv", "rates.csv"),
        ("..", "file"),
        (".hidden", "hidden"),
        ("", "file"),
        ("Mfumuko wa bei, Désemba.pdf", "Mfumuko wa bei, Désemba.pdf"),
        ("half \ud800 pair.pdf", "half  pair.pdf"),
    ],
)
def test_a_name_is_made_safe(given: str, kept: str) -> None:
    assert safe_name(given) == kept


def test_a_long_name_is_cut_but_keeps_its_ending() -> None:
    name = safe_name("ü" * 300 + ".pdf")

    assert len(name.encode()) <= MAX_NAME_BYTES
    assert name.endswith("ü.pdf")
