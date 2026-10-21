from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest

from translaguard.domain.authentication import (
    InvalidPassword,
    InvalidUsername,
    RefreshSession,
    RefreshToken,
    Username,
    hash_refresh_token,
    validate_password,
)

NOW = datetime(2026, 10, 21, 12, 0, tzinfo=UTC)


def test_username_is_trimmed_lowercased_and_validated() -> None:
    username = Username.parse("  Test.User_1  ")

    assert username.value == "test.user_1"
    assert str(username) == "test.user_1"


@pytest.mark.parametrize(
    "value",
    ["ab", "a" * 33, "bad name", "üser", "-user", "user-", "user..name."],
)
def test_username_rejects_ambiguous_or_out_of_policy_values(value: str) -> None:
    with pytest.raises(InvalidUsername):
        Username.parse(value)


def test_password_policy_accepts_boundary_lengths() -> None:
    validate_password("a" * 12)
    validate_password("a" * 128)


@pytest.mark.parametrize("value", ["a" * 11, "a" * 129])
def test_password_policy_rejects_out_of_range_lengths(value: str) -> None:
    with pytest.raises(InvalidPassword):
        validate_password(value)


def test_refresh_token_digest_is_deterministic_and_not_the_token() -> None:
    raw = "opaque-refresh-token"

    digest = hash_refresh_token(raw)

    assert digest == hash_refresh_token(raw)
    assert digest != raw
    assert len(digest) == 64


def test_refresh_session_rejects_raw_token_storage() -> None:
    with pytest.raises(ValueError, match="SHA-256"):
        RefreshSession(
            id=uuid4(),
            user_id=uuid4(),
            family_id=uuid4(),
            token_hash="raw-refresh-token",
            created_at=NOW,
            expires_at=NOW + timedelta(days=30),
        )


def test_refresh_token_rejects_mismatched_digest() -> None:
    with pytest.raises(ValueError, match="does not match"):
        RefreshToken(
            raw_token="opaque-refresh-token",
            token_hash=hash_refresh_token("different-token"),
        )
