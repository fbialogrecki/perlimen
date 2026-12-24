# Perlimen

One maintainer, one NUC, one public modular monolith. Perlimen helps music communities connect and discover events. Size changes, tests and operations to this MVP.

## Decide and deliver

- Thresh owns delivery. Automatically claim eligible Ready cards for Perlimen through Kanban. Check project, scope, dependencies and ownership first. Work only after a successful claim. Keep status accurate. Leave backlog, blocked and other projects' work alone.
- Resolve technical choices, including dependencies, independently within scope. Use local tools, sudo, integration, publication and production changes as needed. Check target, current state and rollback first. Preserve user changes and working release, deployment and backup paths until replacements work end to end.
- Get explicit confirmation for high-risk or destructive actions (e.g. deleting a database or backup, irreversible schema or credential changes). For unresolved decisions outside scope, finish independent work and list questions, options and recommendations in the final message. Avoid expiring interactive prompts. Silence grants no approval.
- Handle small tasks directly. Delegate independent work and reviews when useful, including nested delegation. Pass goal, scope, files, checkout, base SHA, constraints, acceptance checks and expected evidence. Require results with diff or SHA, checks run, gaps and risks. Verify them before serial integration. Children inherit the same limits and may not expand their scope.
- Readers may share a checkout. Give concurrent writers separate Git worktrees and disjoint ownership. Verify actual Git root, branch and base before writing. If isolation fails, serialize. Remove only finished, clean worktrees after verifying integration into main, including squash equivalence.
- Thresh alone integrates, publishes and deploys delegated work. Default to one coherent commit per task on main and push directly without a routine PR. Respect task-specific limits, existing unpublished work and branch protection. Never force-push or bypass protection. Summarize checks in the commit. Keep logs, evidence, transcripts, reports and source copies out of Git.
- Distinguish verified local work, commit, remote SHA, deployment and live checks. A push alone proves no deployment. State remaining gaps and blockers.

## Context

- Read relevant nested instructions. Use the header and section map of [PROJECT_SPECIFICATION.md](PROJECT_SPECIFICATION.md) for implemented behavior and expected contracts (§3 features, §5.2 ownership). Search known symbols directly. Verify gaps against code, tests and runtime. Reuse unchanged context and refresh after integration, relevant edits or lost context.
- Update the specification and its map with behavior, API, data, privacy, security or ownership changes. Keep plans, TODOs and open questions in ignored `docs/plans/`. Update [architecture](docs/architecture.md) with platform changes. Keep these rules current and under 20k characters. Fix recurring errors at their source before adding rules.
- Choose relevant skills from the active catalog. Ponytail can guide simplicity. For broader dependency analysis, check freshness of ignored `graphify-out/graph.json` against Git and verify findings in source. Automatic Graphify use is read-only. Traverse JSON in memory if needed. No setup, watchers, writes, sidecars, rebuilds or exports without explicit request. Report relevant gaps and continue with available sources.

## Production

- Public web on loopback 23300 → API 23800 → dedicated PostgreSQL 25432 and private local media. See `ops/systemd/perlimen-public-*`, [credentials](docs/runbooks/public-credentials.md) and [tunnel](docs/runbooks/cloudflare-tunnel.md). The NUC has no public ISP address. Only the host connector serves perlimen.com. Keep the separate cluster webhook away from production.
- Keep `perlimen_lite`, its environment names, roles and database. Production runs this code. The separate synthetic Lite target and k3s are retired. Never wake them during routine work. See [compatibility identifiers](docs/rebranding.md).
- Bitwarden Secrets Manager project `perlimen-public` owns production secrets. Sync to host+TPM2 systemd credentials at deployment only. No runtime BWS access. Keep internal tokens server-side. Never log secrets, hashes, reset tokens or private locations. Never commit credentials, private keys, tokens, rendered secrets or env files. Use dummy values in `.env.example`. Keep private operator values in ignored `ops/local.env`.
- Verify the deployed revision, migration outcome, API health and readiness, public HTTPS and affected behavior. Check backup and recovery before data-sensitive operations.

## Product boundaries

- Anonymous access covers landing, login, registration, password reset, email verification, privacy and direct `/events/[slug]`, `/u/[username]`, `/pages/[slug]` details. Require a product session elsewhere, including Feed, `/app/*`, catalog, groups, post links, prototypes and all interactions. Preserve SSR and Open Graph on public details.
- Users owns email/password auth via the web BFF. Use Argon2id with project parameters and a pepper, HttpOnly Secure SameSite cookies and hashed session tokens server-side. QR check-in uses short-lived opaque, revocable, single-use, audience-scoped tokens validated server-side. Never accept static codes or raw IDs as proof.
- Show a person's registration username in original case, without @ even for resolved mentions. No public real name or display_name. Pages retain names and slugs. Allow 3–30 characters from `A-Za-z0-9_.-` plus Polish diacritics only. Fold case and diacritics for uniqueness only in `services/users/src/users/domain/identity.py`. Never fold email diacritics.
- Feed stays chronological. An optional switchable Focus Feed may show one card, explicit navigation, expandable discussion and compact view. No autoplay, infinite loop or opaque ranking. Boost means social support only. Use real data, honest empty states or hide metrics. Respect GDPR, minimize data, erase or anonymize while preserving thread integrity. No third-party trackers. Only privacy-aware self-hosted analytics.
- Outside MVP unless requested: ticketing, payments, settlement, paid promotion, monetization, DMs, stories, friend graph, recommendations, user-created groups, mobile/PWA and public guestlist requests. Add admin UI only for a concrete role workflow.

## Frontend

- Thresh uses Claude CLI for design and frontend work. Read [web instructions](apps/web/AGENTS.md) and relevant installed Next.js docs before edits. Use Next.js App Router, React, TypeScript, Tailwind and Bun. Prefer existing components and browser APIs. Fall back to pnpm only for a Bun blocker.
- Dark-only, `color-scheme: dark` on html. Restrained fills, softened corners and layers are fine. Acid affirms actions, active navigation and upvotes. Violet only downvotes, orange incompleteness, error only destructive actions. Show protection with full-contrast text and a lock. No public/status cyan.
- Archivo for entities, natural-case sans for people, mono for compact metadata. Cap display type to containers and check mobile and translated copy. Separate navigation, evaluation and expanded-post scrolling. Use semantic headings, visible or sr-only. Verify keyboard focus and skip links, using unlayered CSS if Tailwind wins.
- Motion gives feedback, respects reduced motion and avoids flashing. Three.js only in a lazy landing hero. Minimize client scope, cap DPR and geometry, pause offscreen or hidden, dispose resources and fall back to static for reduced motion, missing WebGL or errors. Keep content and auth independent.

## Backend

- Python 3.13, FastAPI, SQLAlchemy, Alembic, Ruff and strict mypy. Keep routes and domain functions simple. Follow `services/<svc>/src/<pkg>/` layout and service-level tests. Share through `libs/py` only for real duplication. Prefer standard tools and existing patterns. Avoid speculative abstractions, compatibility shims, unrelated churn, service mesh, saga frameworks, multi-cloud or managed-only replacements for core OSS. Comment sparingly to explain why.
- Users owns identity, profiles, Pages, follows and blocks. Social owns groups, posts, comments, votes, emoji, Feed and safety. Events owns events, follows and boosts. Media owns uploads, validation and WebP derivatives. Owners authorize access. Keep database sessions and joins within a domain, use SQL for relational work and cross boundaries through contracts.
- Follow the [backend contract](docs/backend.md) for private router prefixes, per-schema roles and migrations. Use JSON over HTTPS externally. The monolith needs no NATS or CNPG. Keep GET /healthz and /readyz. Ship migrations inside the package as `<pkg>:migrations`. Build the Alembic Config in `perlimen_lite/database.py` and set up logging in `perlimen_lite/migrate.py`, the only migrator. Reserve alembic.ini for CLI use.

## Checks

Use direct commands from [README.adoc](README.adoc) and the [local runbook](docs/runbooks/development.md). No production data in tests.

- Review text diffs, inspect changed screens, reproduce bugs and verify fixes. Preserve anonymous access. Prefer focused existing tests, adding regression coverage for likely gaps. Avoid duplicate, speculative and text-only assertions.
- Check failure paths for auth, sessions, secrets and integrity. Test both sides of changed contracts. Smoke-test migrations on a disposable DB. Broaden for shared changes or insufficient focused checks.
- From the root run `uv run --frozen ruff check .`, `uv run --frozen mypy .` or `uv run --frozen pytest <paths>`. In apps/web use `bun test`, `bunx tsc --noEmit`, `bun run lint`, `bun audit` and `bun run build`.
- After pushing, run `python3 -I ci/deploy/release.py ship "$(git rev-parse HEAD)"` from the exact published checkout. It waits for GitHub Actions and handles activation and recovery. Resolve in-scope failures and recheck the new revision. For repeated failures diagnose the cause before retrying. Deploy only the current green main using [the release runbook](docs/release-and-deploy.md). Use `python3 ops/doctor.py` to check the release, CI, backup and public site. Stop if a migration or rollback is unsafe.
