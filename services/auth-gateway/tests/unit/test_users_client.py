import logging

import auth_gateway.users_client as users_client
import httpx
import pytest
from auth_gateway.users_client import UsersProfileClient, UsersProfileClientError


def client(*, internal_token: str | None = "test-internal-token"):
    return UsersProfileClient(
        base_url="http://users.test",
        timeout_seconds=1,
        internal_token=internal_token,
    )


@pytest.mark.asyncio
async def test_http_identity_request_fails_closed_without_internal_token(monkeypatch) -> None:
    class UnexpectedAsyncClient:
        def __init__(self, **_: object) -> None:
            raise AssertionError("HTTP request must not start without an internal token")

    monkeypatch.setattr(users_client.httpx, "AsyncClient", UnexpectedAsyncClient)

    with pytest.raises(
        UsersProfileClientError, match="operator identity HTTP transport is not configured"
    ):
        await client(internal_token=None).confirm_operator_identity(
            {"subject": "subject", "email": None, "username": None}
        )


@pytest.mark.asyncio
async def test_http_identity_errors_and_logs_do_not_expose_internal_token(
    monkeypatch, caplog
) -> None:
    token = "do-not-log-this-token"

    class FailingAsyncClient:
        def __init__(self, **_: object) -> None:
            return None

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args: object) -> None:
            return None

        async def post(self, *_: object, **__: object) -> None:
            raise httpx.ConnectError(f"connection failed: {token}")

    monkeypatch.setattr(users_client.httpx, "AsyncClient", FailingAsyncClient)
    caplog.set_level(logging.DEBUG)

    with pytest.raises(UsersProfileClientError) as exc_info:
        await client(internal_token=token).confirm_operator_identity(
            {"subject": "subject", "email": None, "username": None}
        )

    assert str(exc_info.value) == "operator identity HTTP request failed"
    assert token not in str(exc_info.value)
    assert token not in caplog.text
