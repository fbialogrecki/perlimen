# Perlimen product contracts

Run this suite against a **disposable, loopback-only web/BFF instance** with a
fresh database, private test media storage, the official Warsaw group fixture
and the erasure worker running. Disable outgoing mail or use a local capture
sink. Do not point it at a tunnel, a port-forward or an instance backed by real
data. The test client neither starts services nor reads cluster or runtime
credentials. It creates up to five synthetic accounts, posts, events and media
through product routes and deletes one account. Discard the test instance and
its data afterwards; restart the web process before re-running (registration is
rate limited).

In a fresh checkout with the [local prerequisites](runbooks/development.md), run:

```sh
(cd apps/web && bun install --frozen-lockfile)
bash ops/dev.sh start --http-test-cookies
uv run --frozen python tests/product_contract.py \
  --origin http://127.0.0.1:3300 --disposable
bash ops/dev.sh stop
```

The explicit flag permits cookies over HTTP on this loopback development
instance for the test client. Normal startup uses secure cookies. To verify `Secure` cookies too, run against a
local HTTPS listener using `--origin https://127.0.0.1:<port> --ca-file <ca.pem>`;
the client never disables certificate verification. Add a unittest name such as
`ProductContract.test_session_rotation_origin_and_revocation` to run one case.
`--erasure-wait` changes the default 30-second convergence window if needed.
Set the web process's `NEXTAUTH_URL` to the same origin so the profile's Open
Graph image URL points to the disposable instance.

The suite checks raw anonymous SSR HTML and Open Graph tags; protected `/app`
and the posts API; login, Origin, cookie scope, rotation and revocation; followed
and group Feed items and the first API and full HTML reads after a block, with
an unblocked author as a control; event roles, one city announcement on publish
retry, private guestlists, assigned staff and single-use event-bound QR; upload
validation, ownership, private attachments and the
anonymous Open Graph WebP; and immediate session revocation followed by
asynchronous erasure of identity markers from the retained post payload and
thread HTML. It doesn't require browser hydration and doesn't prove DB lock
behavior, restart recovery, physical file deletion or runtime performance.
Use the owning modules' tests and the database integration checks for those checks.
