"""Pure-Python unit tests (no DB required)."""

from __future__ import annotations

import asyncio

import pytest

from app.core.rate_limit import RateLimiter
from app.core.security import (
    PasswordPolicyError,
    create_access_token,
    create_refresh_token,
    decode_token,
    enforce_password_policy,
    hash_password,
    verify_password,
)


def test_password_hash_roundtrip():
    hashed = hash_password("Sup3r-Secret!")
    assert hashed != "Sup3r-Secret!"
    assert verify_password("Sup3r-Secret!", hashed)
    assert not verify_password("wrong", hashed)


def test_password_policy_min_length():
    with pytest.raises(PasswordPolicyError):
        enforce_password_policy("short1!")


def test_password_policy_requires_classes():
    with pytest.raises(PasswordPolicyError):
        enforce_password_policy("alllowercaseonly")
    enforce_password_policy("Goodpassword123!")


def test_jwt_roundtrip_and_typ_guard():
    access = create_access_token("user-1", {"email": "x@y.z"})
    refresh = create_refresh_token("user-1")

    payload = decode_token(access, expected_type="access")
    assert payload["sub"] == "user-1"
    assert payload["typ"] == "access"

    with pytest.raises(ValueError):
        decode_token(access, expected_type="refresh")

    refreshed = decode_token(refresh, expected_type="refresh")
    assert refreshed["typ"] == "refresh"


def test_rate_limiter_burst_then_throttle():
    async def run() -> tuple[int, bool]:
        rl = RateLimiter(rate_per_minute=60, burst=3)
        allowed = 0
        for _ in range(5):
            if await rl.hit("ip-1"):
                allowed += 1
        next_allowed = await rl.hit("ip-2")
        return allowed, next_allowed

    allowed, other_ip = asyncio.run(run())
    assert allowed == 3
    assert other_ip is True
