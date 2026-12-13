import json
from datetime import UTC, datetime, timedelta

import httpx
import jwt
import pytest
from auth_gateway import users_client
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm

with pytest.MonkeyPatch.context() as patch:
    patch.setenv("THRESHOLD_INTERNAL_TOKEN", "test-internal-token")
    patch.setenv("THRESHOLD_AUTHENTIK_AUDIENCE", "perlimen-admin-test")
    patch.delenv("THRESHOLD_AUTHENTIK_ISSUER", raising=False)
    import auth_gateway.main as main

app = main.app


def test_healthz() -> None:
    client = TestClient(app)
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "auth-gateway"}


def test_me_requires_bearer_token() -> None:
    client = TestClient(app)
    response = client.get("/me")
    assert response.status_code == 401


def test_me_fails_closed_when_auth_validation_is_not_configured() -> None:
    client = TestClient(app)
    response = client.get("/me", headers={"Authorization": "Bearer smoke"})
    assert response.status_code == 503
    assert response.json() == {"detail": "auth validation is not configured"}


def test_http_gateway_requires_admin_audience_not_product_cookie(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("THRESHOLD_INTERNAL_TOKEN", "test-internal-token")
    issuer = "http://127.0.0.1:3801/admin/"
    config = main.Settings(
        users_base_url="http://127.0.0.1:3800/users",
        authentik_issuer=issuer,
        authentik_jwks_url=f"{issuer}jwks/",
        authentik_audience="perlimen-admin-test",
    )
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    verifier = main._build_jwt_verifier(config)
    jwks = jwt.PyJWKClient(f"{issuer}jwks/")
    rsa_jwk = RSAAlgorithm.to_jwk(key.public_key(), as_dict=True)
    monkeypatch.setattr(jwks, "get_signing_key_from_jwt", lambda _: jwt.PyJWK(rsa_jwk))
    monkeypatch.setattr(verifier, "_jwks_client", jwks)
    monkeypatch.setattr(main, "jwt_verifier", verifier)
    monkeypatch.setattr(main, "users_profile_client", main._build_users_profile_client(config))

    requests: list[httpx.Request] = []
    identity = {"subject": "operator", "email": "ada@example.test", "username": "ada"}
    replies = iter(
        (
            httpx.Response(200, json=identity),
            httpx.Response(200, json={**identity, "subject": "other"}),
            httpx.Response(200, json={**identity, "profile": {"id": "product-profile"}}),
            httpx.Response(200, content=b"unavailable"),
            httpx.Response(307, headers={"location": "/users/internal/v1/current-profile"}),
        )
    )

    def users(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return next(replies)

    http_client = httpx.AsyncClient
    monkeypatch.setattr(
        users_client.httpx,
        "AsyncClient",
        lambda **kwargs: http_client(transport=httpx.MockTransport(users), **kwargs),
    )

    def bearer(signing_key: rsa.RSAPrivateKey = key, **overrides: object) -> dict[str, str]:
        claims: dict[str, object] = {
            "iss": issuer,
            "sub": identity["subject"],
            "aud": config.authentik_audience,
            "exp": datetime.now(UTC) + timedelta(minutes=1),
            "email": identity["email"],
            "preferred_username": identity["username"],
            "groups": ["operators"],
            "roles": ["moderator"],
        }
        claims.update(overrides)
        token = jwt.encode(
            {k: v for k, v in claims.items() if v is not None}, signing_key, algorithm="RS256"
        )
        return {"Authorization": f"Bearer {token}"}

    with TestClient(app) as client:
        client.cookies.set("threshold_session", "opaque-product-session")
        assert client.get("/me").status_code == 401
        for rejected in (
            bearer(aud=None),
            bearer(aud="other-application"),
            bearer(iss="http://127.0.0.1:3801/other/"),
            bearer(exp=None),
            bearer(exp=datetime.now(UTC) - timedelta(seconds=1)),
            bearer(rsa.generate_private_key(public_exponent=65537, key_size=2048)),
        ):
            assert client.get("/me", headers=rejected).status_code == 401
        assert client.get("/me", headers={"Authorization": "Bearer malformed"}).status_code == 401
        assert not requests
        response = client.get("/me", headers=bearer())
        assert response.status_code == 200
        assert response.json() == {"status": "authenticated", **identity}
        assert response.headers["cache-control"] == "no-store"
        assert "set-cookie" not in response.headers
        for _ in range(4):
            assert client.get("/me", headers=bearer()).status_code == 503
    assert len(requests) == 5
    request = requests[0]
    assert request.method == "POST"
    assert request.url == "http://127.0.0.1:3800/users/internal/v1/operator-identity"
    assert json.loads(request.content) == identity
    assert request.headers["X-Threshold-Internal-Token"] == "test-internal-token"
    assert "authorization" not in request.headers and "cookie" not in request.headers
