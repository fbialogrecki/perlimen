from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from fastapi import HTTPException

from perlimen_common import api_security
from perlimen_common.api_security import RateLimiter


def test_churn_expires_idle_keys_without_evicting_a_recently_used_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    now = 0.0
    monkeypatch.setattr(api_security, "monotonic", lambda: now)
    quota = RateLimiter()
    quota.check("session-cookie", count=2, window_seconds=60)
    for i in range(1000):
        quota.check(f"user-{i}", count=2, window_seconds=60)
    assert len(quota._attempts) == 1001
    assert all(isinstance(key, bytes) and len(key) == 32 for key in quota._attempts)

    now = 59.0
    quota.check("session-cookie", count=2, window_seconds=60)
    with pytest.raises(HTTPException) as denied:
        quota.check("session-cookie", count=2, window_seconds=60)
    assert denied.value.status_code == 429

    now = 60.0
    quota.check("fresh", count=2, window_seconds=60)
    assert len(quota._attempts) == 2
    quota.check("session-cookie", count=2, window_seconds=60)
    with pytest.raises(HTTPException):
        quota.check("session-cookie", count=2, window_seconds=60)

    now = 120.0
    quota.check("new", count=2, window_seconds=60)
    assert len(quota._attempts) == 1


def test_concurrent_checks_charge_all_keys_or_none() -> None:
    quota = RateLimiter()
    ready = Barrier(16, timeout=5)

    def try_login(i: int) -> bool:
        ready.wait()
        try:
            quota.check("shared", f"subject-{i}", count=4, window_seconds=60)
        except HTTPException as error:
            assert error.status_code == 429
            return False
        return True

    with ThreadPoolExecutor(max_workers=16) as pool:
        assert sum(pool.map(try_login, range(16))) == 4
    assert len(quota._attempts) == 5
    assert sorted(map(len, quota._attempts.values())) == [1, 1, 1, 1, 4]
