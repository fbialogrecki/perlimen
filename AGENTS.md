# Perlimen

One maintainer, one NUC, one public modular monolith. Perlimen helps music communities connect and discover events. Size changes, tests and operations to this MVP.

## Decide and deliver

- Thresh owns delivery. For Kanban work automatically claim only eligible Perlimen Ready cards. Check scope, dependencies and ownership first. Start only after a successful claim and keep status accurate. Leave backlog, blocked and unrelated cards alone.
- Resolve technical choices and dependencies independently within scope. Check the target, state and rollback before using sudo, integrating or publishing. Preserve user changes and working release, deployment and backup paths until replacements work end to end.
- Confirm high-risk or destructive actions explicitly, including database or backup deletion and irreversible schema or credential changes. Silence grants no approval. For decisions outside scope, finish independent work and report open questions with options and recommendations. Avoid expiring prompts.
- Handle small tasks directly. Delegate independent work or reviews when useful, including nested work. Pass the goal, files, checkout, base SHA, limits and acceptance checks. Children inherit scope and limits. Verify each diff or SHA, checks, gaps and risks before serial integration.
- Share reads only. Give writers separate worktrees and disjoint files. Verify root, branch and base before writing. Serialize if isolation fails. Remove finished, clean worktrees only after verifying integration into main, including squash equivalence.
- Only Thresh integrates, publishes or deploys delegated work. Prefer one coherent commit with checks summarized. Push to main when allowed, honoring branch protection, task scope and unpublished changes. Never force-push or bypass protection. Keep logs, evidence, transcripts, reports and source copies out of Git.
- Report checks, commit, remote SHA, deployment, live verification and gaps separately.

## Context

- Follow nested instructions and choose relevant installed skills. Start with the map in [PROJECT_SPECIFICATION.md](PROJECT_SPECIFICATION.md) (lines 1–76), then only the relevant contracts (§3 features, §5.2 ownership). Reuse unchanged context.
- Keep the specification and map in sync with behavior, API, data, privacy, security or ownership. Put plans and open questions in ignored `docs/plans/`. Update [architecture](docs/architecture.md) with platform changes. Fix recurring errors at their source. Keep these rules current and under 20k characters.
- Unknown location or symbol? Try `semble search "guestlist QR check-in" . --top-k 3` (3–5 hits, add `--content docs` for runbooks). The local index updates automatically. No startup or refresh step.
- For known names, paths and errors, or without Semble, use `rg`, Git or direct reads. Avoid paired searches and repeat only to resolve a gap. Read targeted lines, expanding as needed to verify callers, contracts and tests.

## Production

- Public web on loopback 23300 → API 23800 → dedicated PostgreSQL 25432 and private local media. See `ops/systemd/perlimen-public-*`, [credentials](docs/runbooks/public-credentials.md) and [tunnel](docs/runbooks/cloudflare-tunnel.md). The NUC has no public ISP address. Only the host connector serves perlimen.com. Keep the separate cluster webhook away from production.
- Keep `perlimen_lite`, its environment names, roles and database. Production runs this code. The separate synthetic Lite target and k3s are retired. Never wake them during routine work. See [compatibility identifiers](docs/rebranding.md).
- Bitwarden Secrets Manager project `perlimen-public` owns production secrets. Sync to host+TPM2 systemd credentials at deployment only. No runtime BWS access. Keep internal tokens server-side. Never log secrets, hashes, reset tokens or private locations. Never commit credentials, private keys, tokens, rendered secrets or env files. Use dummy values in `.env.example`. Keep private operator values in ignored `ops/local.env`.
- Never deploy without explicit production approval. A main push or PR runs [CI](.github/workflows/ci.yml) and grants no deployment authority. For an approved release follow the [runbook](docs/release-and-deploy.md) on the current green main. Stop on unsafe migration or recovery. Check backup and recovery before data-sensitive operations, then verify revision, migrations, API health, readiness, HTTPS and affected behavior with `python3 ops/doctor.py` and focused checks.

## Product boundaries

- Anonymous access covers landing, login, registration, password reset, email verification, privacy and direct `/events/[slug]`, `/u/[username]`, `/pages/[slug]` details. Require a product session elsewhere, including Feed, `/app/*`, catalog, groups, post links, prototypes and all interactions. Preserve SSR and Open Graph on public details.
- Users owns email/password auth via the web BFF. Use Argon2id with project parameters and a pepper, HttpOnly Secure SameSite cookies and hashed session tokens server-side. QR check-in uses short-lived opaque, revocable, single-use, audience-scoped tokens validated server-side. Never accept static codes or raw IDs as proof.
- Show a person's registration username in original case, without @ even for resolved mentions. No public real name or display_name. Pages retain names and slugs. Allow 3–30 characters from `A-Za-z0-9_.-` plus Polish diacritics only. Fold case and diacritics for uniqueness only in `services/users/src/users/domain/identity.py`. Never fold email diacritics.
- Feed stays chronological. An optional switchable Focus Feed may show one card, explicit navigation, expandable discussion and compact view. No autoplay, infinite loop or opaque ranking. Boost means social support only. Use real data, honest empty states or hide metrics. Respect GDPR, minimize data, erase or anonymize while preserving thread integrity. No third-party trackers. Only privacy-aware self-hosted analytics.
- Outside MVP unless requested: ticketing, payments, settlement, paid promotion, monetization, DMs, stories, friend graph, recommendations, user-created groups, mobile/PWA and public guestlist requests. Add admin UI only for a concrete role workflow.

## Frontend

- Thresh uses Claude CLI for design and frontend work. Read [web instructions](apps/web/AGENTS.md) and relevant installed Next.js docs before edits. Use Next.js 16 App Router and BFF in `apps/web/src/app/`, React 19, TypeScript, Tailwind 4 and Bun. Prefer existing components and browser APIs. Fall back to pnpm only for a Bun blocker.
- Dark-only, `color-scheme: dark` on html. Restrained fills, softened corners and layers are fine. Acid affirms actions, active navigation and upvotes. Violet only downvotes, orange incompleteness, error only destructive actions. Show protection with full-contrast text and a lock. No public/status cyan.
- Archivo for entities, natural-case sans for people, mono for compact metadata. Cap display type to containers and check mobile and translated copy. Separate navigation, evaluation and expanded-post scrolling. Use semantic headings, visible or sr-only. Verify keyboard focus and skip links, using unlayered CSS if Tailwind wins.
- Motion gives feedback, respects reduced motion and avoids flashing. Three.js only in a lazy landing hero. Minimize client scope, cap DPR and geometry, pause offscreen or hidden, dispose resources and fall back to static for reduced motion, missing WebGL or errors. Keep content and auth independent.

## Backend

- Python 3.13, FastAPI, SQLAlchemy, Alembic, Ruff and strict mypy. Keep routes and domain functions simple. Follow `services/<svc>/src/<pkg>/` layout and service-level tests. Share through `libs/py` only for real duplication. Prefer standard tools and existing patterns. Avoid speculative abstractions, compatibility shims, unrelated churn, service mesh, saga frameworks, multi-cloud or managed-only replacements for core OSS. Comment sparingly to explain why.
- `perlimen_lite/main.py` composes the routers. Users owns identity, profiles, Pages, follows, blocks and notifications. Social owns groups, posts, comments, votes, emoji, Feed and safety. Events owns events, follows, boosts, guestlists and check-in. Media owns uploads, validation and WebP derivatives. The optional auth-gateway is for operators. Owners authorize access. Keep database sessions and joins within a domain, use SQL for relational work and cross boundaries through contracts.
- Follow the [backend contract](docs/backend.md) for private router prefixes, per-schema roles and migrations. Use JSON over HTTPS externally. The monolith needs no NATS or CNPG. Keep GET /healthz and /readyz. Ship migrations inside the package as `<pkg>:migrations`. Build the Alembic Config in `perlimen_lite/database.py` and set up logging in `perlimen_lite/migrate.py`, the only migrator. Reserve alembic.ini for CLI use.

## Checks

Use synthetic data per the [local runbook](docs/runbooks/development.md). Start with the nearest test, then broaden for shared changes.

- From root run `uv sync --frozen` and e.g. `uv run --frozen pytest services/users/tests/unit/test_identity.py`. Broaden with `uv lock --check`, `uv run --frozen ruff check .`, `uv run --frozen mypy .` and `uv run --frozen pytest`.
- In `apps/web` use Bun 1.4.4. Run `bun install --frozen-lockfile` and e.g. `bun test ./src/i18n/locale.test.ts`. Broaden with `bun test`, `bunx tsc --noEmit`, `bun run lint`, `bun audit` and `bun run build`.
- Exercise both sides of changed contracts, anonymous access and auth, session, secret and integrity failures. Test migrations on [disposable PostgreSQL](docs/backend.md#verify).
- Reproduce bugs and check fixes. Add regression tests for gaps, avoiding duplicate or text-only assertions. Inspect changed screens. Review the entire diff for minimal scope, unintended files and secrets.
