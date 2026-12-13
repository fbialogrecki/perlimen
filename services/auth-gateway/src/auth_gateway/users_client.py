import httpx


class UsersProfileClientError(RuntimeError):
    """Raised when the downstream Users request fails."""


class UsersProfileClient:
    def __init__(
        self,
        *,
        base_url: str,
        timeout_seconds: float,
        internal_token: str | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.internal_token = internal_token

    async def confirm_operator_identity(self, identity: dict[str, str | None]) -> None:
        if not self.internal_token:
            raise UsersProfileClientError("operator identity HTTP transport is not configured")
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds, trust_env=False) as client:
                response = await client.post(
                    f"{self.base_url}/internal/v1/operator-identity",
                    headers={"X-Threshold-Internal-Token": self.internal_token},
                    json=identity,
                )
                response.raise_for_status()
        except httpx.HTTPError:
            raise UsersProfileClientError("operator identity HTTP request failed") from None

        try:
            data = response.json()
        except ValueError:
            raise UsersProfileClientError("operator identity response is invalid") from None
        if data != identity:
            raise UsersProfileClientError("operator identity response is invalid")
