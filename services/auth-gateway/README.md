# Perlimen operator gateway

The optional gateway verifies Authentik bearer tokens for operators. The public
release omits it. The Users module handles public registration and login with
HttpOnly session cookies.

## Configuration

Install the optional package with `uv sync --frozen --no-dev --group operator`.
Keep `auth_gateway.main:app` on loopback and outside the product web backend.
For tests, use synthetic accounts and an isolated issuer.

| Setting | Value |
| --- | --- |
| `THRESHOLD_USERS_BASE_URL` | `http://127.0.0.1:<api-port>/users` |
| `THRESHOLD_INTERNAL_TOKEN` | Same server-side token as the private API |
| `THRESHOLD_AUTHENTIK_ISSUER` and `THRESHOLD_AUTHENTIK_JWKS_URL` | Issuer and signing keys of the operator-only application |
| `THRESHOLD_AUTHENTIK_AUDIENCE` | Dedicated operator application's required `aud` value |

Use a dedicated Authentik application and provider. Enforce operator membership
before issuing a token. Test both an allowed operator and a denied ordinary
account before enabling the gateway. The gateway checks signature, issuer,
expiry and audience. The audience identifies the application. Group membership
is checked at issuance and can change before the token expires.

`GET /me` confirms the verified subject, email and username through the private
`POST /users/internal/v1/operator-identity` route and returns those fields with
`status: authenticated`. The gateway never forwards the bearer, sets cookies,
writes product data or confers product permissions. Ordinary registration can
use the same email and username. Health endpoints are `/healthz` and `/readyz`.
