from typing import Annotated

from fastapi import Depends, Header
from social.main_dependencies import settings

from perlimen_common.api_security import (
    CurrentUser as CurrentUser,
)
from perlimen_common.api_security import (
    RateLimiter,
    current_user_from_headers,
    require_internal_token,
)

_write_quota = RateLimiter()


def require_current_user(
    _: Annotated[None, Depends(require_internal_token)],
    user_id: Annotated[str | None, Header(alias="X-Threshold-User-Id")] = None,
    username: Annotated[str | None, Header(alias="X-Threshold-Username")] = None,
    display_name: Annotated[str | None, Header(alias="X-Threshold-Display-Name")] = None,
) -> CurrentUser:
    return current_user_from_headers(user_id=user_id, username=username, display_name=display_name)


def require_write_quota(user: Annotated[CurrentUser, Depends(require_current_user)]) -> None:
    _write_quota.check(
        user.user_id,
        count=settings.write_rate_limit_count,
        window_seconds=settings.write_rate_limit_window_seconds,
    )


def reset_write_quota_for_tests() -> None:
    _write_quota.clear()
