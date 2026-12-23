"""Passwords and session tokens (architecture §6.1)."""

import uuid

import jwt
import pytest
import time_machine
from pydantic import TypeAdapter, ValidationError

from schema.auth import NewPassword
from security import (
    create_token,
    hash_password,
    new_temporary_password,
    read_token,
    verify_password,
)

SECRET = "a-secret-that-only-this-test-uses-0123456789"
USER_ID = uuid.UUID("0198c5a0-0000-7000-8000-000000000001")


def test_a_password_is_stored_as_a_salted_bcrypt_hash() -> None:
    first, second = hash_password("correct horse battery"), hash_password("correct horse battery")

    assert first.startswith("$2b$12$")
    assert first != second
    assert verify_password("correct horse battery", first)
    assert not verify_password("correct horse batterz", first)


@pytest.mark.parametrize("attempt", ["", "x" * 100, "é" * 40, "nul\0byte", "\ud800"])
def test_an_unusable_attempt_is_a_wrong_password_not_an_error(attempt: str) -> None:
    assert not verify_password(attempt, hash_password("correct horse battery"))


@pytest.mark.parametrize("password", ["elevenchars", "x" * 73, "é" * 37, "nul\0 in the middle"])
def test_a_new_password_outside_the_rule_is_refused(password: str) -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(NewPassword).validate_python(password)


@pytest.mark.parametrize("password", ["twelve chars", "x" * 72, "  spaces are kept  "])
def test_a_new_password_inside_the_rule_is_kept_as_typed(password: str) -> None:
    assert TypeAdapter(NewPassword).validate_python(password).get_secret_value() == password


def test_a_temporary_password_is_twenty_random_characters() -> None:
    passwords = {new_temporary_password() for _ in range(50)}

    assert len(passwords) == 50
    assert all(len(p) == 20 and p.isalnum() for p in passwords)


def test_a_token_says_who_and_which_session_version() -> None:
    session = read_token(create_token(USER_ID, 3, SECRET), SECRET)

    assert session is not None
    assert (session.user_id, session.version) == (USER_ID, 3)


def test_a_token_lasts_twelve_hours() -> None:
    with time_machine.travel("2026-12-23T08:00:00Z", tick=False) as clock:
        token = create_token(USER_ID, 1, SECRET)
        clock.shift(12 * 3600 - 1)
        assert read_token(token, SECRET) is not None
        clock.shift(2)
        assert read_token(token, SECRET) is None


@pytest.mark.parametrize(
    "token",
    [
        "",
        "not-a-token",
        jwt.encode({"sub": str(USER_ID), "ver": 1, "exp": 4102444800}, "another-secret" * 4),
        jwt.encode({"sub": str(USER_ID), "ver": 1, "exp": 4102444800}, None, algorithm="none"),
        jwt.encode({"sub": str(USER_ID), "ver": 1}, SECRET),
        jwt.encode({"sub": str(USER_ID), "exp": 4102444800}, SECRET),
        jwt.encode({"sub": "someone", "ver": 1, "exp": 4102444800}, SECRET),
        jwt.encode({"sub": str(USER_ID), "ver": "one", "exp": 4102444800}, SECRET),
    ],
)
def test_a_token_we_did_not_make_is_refused(token: str) -> None:
    assert read_token(token, SECRET) is None
