import hmac
from bisect import bisect_right
from collections import OrderedDict
from dataclasses import dataclass
from secrets import token_bytes
from threading import Lock
from time import monotonic
from typing import Annotated

from fastapi import Header, HTTPException, Request, status


@dataclass(frozen=True)
class CurrentUser:
    user_id: str
    username: str
    display_name: str


def require_internal_token(
    request: Request,
    token: Annotated[str | None, Header(alias="X-Threshold-Internal-Token")] = None,
) -> None:
    expected: str | None = getattr(request.app.state, "internal_token", None)
    if not expected:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="internal token is not configured",
        )
    if token is None or not hmac.compare_digest(token.encode(), expected.encode()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="unauthorized")


def current_user_from_headers(
    *, user_id: str | None, username: str | None, display_name: str | None
) -> CurrentUser:
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="user id required")
    safe_username = (username or "deleted-user").strip() or "deleted-user"
    safe_display_name = (display_name or safe_username).strip() or safe_username
    return CurrentUser(user_id=user_id, username=safe_username, display_name=safe_display_name)


class RateLimiter:
    """Atomic rolling windows for a single policy in this process."""

    def __init__(self) -> None:
        self._secret = token_bytes(32)
        self._lock = Lock()
        self._attempts: OrderedDict[bytes, list[float]] = OrderedDict()

    def check(self, *keys: str, count: int, window_seconds: int) -> None:
        # Inputs can include session cookies and reset tokens. Keep fixed-size digests only.
        ids = {hmac.digest(self._secret, key.encode(), "sha256") for key in keys}
        with self._lock:
            now = monotonic()
            cutoff = now - window_seconds
            # Ordered by last accepted hit. Discard only expired buckets, never
            # evict a live subject or block unrelated callers to meet a global cap.
            if self._attempts and next(reversed(self._attempts.values()))[-1] <= cutoff:
                self._attempts.clear()
            while self._attempts and next(iter(self._attempts.values()))[-1] <= cutoff:
                self._attempts.popitem(last=False)

            pending = []
            for key_id in ids:
                hits = self._attempts.get(key_id, [])
                if hits and hits[0] <= cutoff:
                    del hits[: bisect_right(hits, cutoff)]
                if len(hits) >= count:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail="rate limit exceeded",
                    )
                pending.append((key_id, hits))
            # Charge all keys only after every check succeeds.
            for key_id, hits in pending:
                hits.append(now)
                self._attempts[key_id] = hits
                self._attempts.move_to_end(key_id)

    def clear(self) -> None:
        with self._lock:
            self._attempts.clear()
