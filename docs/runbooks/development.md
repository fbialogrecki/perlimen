# Local development

Use a regular Linux account with a systemd user manager, rootless Podman, pasta, Bash, curl, OpenSSL, ss, Bun and uv. Use a fresh checkout without dotenv files. The stack only listens on IPv4 loopback. Never connect it to the public database, real mail or the tunnel.

```bash
uv sync --frozen
(cd apps/web && bun install --frozen-lockfile)
bash ops/dev.sh start
curl -fsS http://127.0.0.1:3800/readyz
# Open http://127.0.0.1:3300
bash ops/dev.sh stop
```

The launcher creates a dedicated PostgreSQL 17 volume on port 55432, a private media directory and generated test credentials. Stopping preserves that checkout's data. Repeating start is idempotent. A separate checkout has its own unit and storage. Set distinct `PERLIMEN_LITE_WEB_PORT`, `PERLIMEN_LITE_API_PORT` and `PERLIMEN_LITE_PG_PORT` before starting parallel copies. Ports and arguments are validated before startup.

To inspect the unit from the checkout root:

```bash
instance=perlimen-dev-$(printf '%s' "$(pwd -P)" | sha256sum | cut -c1-16)
systemctl --user status "$instance.service"
journalctl --user -u "$instance.service" -n 40
```

State lives at `$XDG_STATE_HOME/$instance` (default `~/.local/state/$instance`), outside Git. The launcher scrubs inherited variables, starts migrations with separate credentials, disables Next development tracing and logs only restricted diagnostics. Mail is off unless a local capture sink is explicitly configured. The production SMTP configuration is never used here.

## Disposable checks

Use a separate fresh checkout for each smoke test. Install frozen dependencies without building Next first. The tests stop their own units and retain state for diagnosis. Inspect the exact unit, path and ownership before discarding synthetic state.

- `bash ops/tests/dev-smoke.sh --disposable` checks startup, readiness, diagnostic privacy, registration, login and persistence after restart.
- `uv run --with playwright python ops/tests/dev-reset-smoke.py --disposable` exercises the real reset form with a loopback SMTP sink. Use an installed Playwright Chromium or specify `--chromium-executable`.
- See [product contracts](../product-contracts.md) for the temporary HTTP client and [backend](../backend.md) for the PostgreSQL integration suite.
